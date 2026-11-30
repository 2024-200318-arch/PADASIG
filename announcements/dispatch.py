"""Reliable SMS outbox and TextBee delivery-state synchronization."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementNotificationDispatch,
    AnnouncementSMSBatch,
    AnnouncementSMSRecipient,
)
from .providers.textbee import (
    TextBeeClient,
    TextBeeConfigurationError,
    TextBeeRejectedError,
    TextBeeUncertainError,
)
from .sms import batch_summary, sms_metrics


def _require_sms_permission(actor):
    if not actor.has_perm("announcements.send_announcement_sms"):
        raise ValidationError("You do not have permission to dispatch announcement SMS.")


@transaction.atomic
def queue_sms_dispatch(announcement, actor, *, confirmed=False):
    """Create one immutable dispatch intent after publication.

    Simulation creates a clearly separate record and never constructs a
    provider client. Live mode creates an outbox row for the management command.
    """
    announcement = Announcement.objects.select_for_update().get(pk=announcement.pk)
    if announcement.removed_at or announcement.workflow_state != Announcement.WorkflowState.PUBLISHED:
        raise ValidationError("SMS can only be prepared for a published announcement.")
    try:
        batch = AnnouncementSMSBatch.objects.select_for_update().get(
            announcement=announcement
        )
    except AnnouncementSMSBatch.DoesNotExist:
        return None
    if not batch.enabled:
        return None
    _require_sms_permission(actor)

    mode = (
        AnnouncementNotificationDispatch.MODE_LIVE
        if settings.SMS_ENABLED
        else AnnouncementNotificationDispatch.MODE_SIMULATION
    )
    if mode == AnnouncementNotificationDispatch.MODE_LIVE and not confirmed:
        raise ValidationError(
            "Confirm the live SMS dispatch before publishing this announcement."
        )

    summary = batch_summary(batch)
    status = (
        AnnouncementNotificationDispatch.Status.SIMULATED
        if mode == AnnouncementNotificationDispatch.MODE_SIMULATION
        else AnnouncementNotificationDispatch.Status.QUEUED
    )
    error_code = "" if summary["valid"] else "no_valid_recipients"
    error_message = "" if summary["valid"] else "No valid unique mobile numbers were available."
    if mode == AnnouncementNotificationDispatch.MODE_LIVE and not summary["valid"]:
        status = AnnouncementNotificationDispatch.Status.CANCELLED

    dispatch, created = AnnouncementNotificationDispatch.objects.get_or_create(
        announcement=announcement,
        channel=AnnouncementNotificationDispatch.CHANNEL_SMS,
        defaults={
            "recorded_by": actor,
            "mode": mode,
            "status": status,
            "provider": settings.SMS_PROVIDER,
            "message": batch.message,
            "recipient_count": summary["valid"],
            "invalid_recipient_count": summary["invalid"],
            "segment_count": sms_metrics(batch.message)["segments"],
            "status_counts": (
                {"simulated": summary["valid"]}
                if mode == AnnouncementNotificationDispatch.MODE_SIMULATION
                else ({"queued": summary["valid"]} if summary["valid"] else {})
            ),
            "error_code": error_code,
            "error_message": error_message,
        },
    )
    if created:
        AnnouncementAuditLog.objects.create(
            announcement=announcement,
            actor=actor,
            action="sms_simulated" if mode == "simulation" else "sms_queued",
            revision_number=announcement.revision_number,
            metadata={
                "mode": mode,
                "valid_recipients": summary["valid"],
                "excluded_recipients": summary["invalid"],
            },
        )
    return dispatch


def _ready_numbers(dispatch):
    return list(
        dispatch.announcement.sms_batch.recipients.filter(
            status=AnnouncementSMSRecipient.Status.READY,
            is_suppressed=False,
        ).order_by("senior_id_snapshot").values_list("normalized_number", flat=True)
    )


def process_dispatch(dispatch_id, *, client_factory=TextBeeClient):
    """Submit one queued outbox row. Uncertain outcomes are never auto-retried."""
    if not settings.SMS_ENABLED:
        return None
    with transaction.atomic():
        dispatch = (
            AnnouncementNotificationDispatch.objects.select_for_update()
            .select_related("announcement")
            .get(pk=dispatch_id)
        )
        if dispatch.mode != dispatch.MODE_LIVE or dispatch.status != dispatch.Status.QUEUED:
            return dispatch
        if (
            dispatch.announcement.removed_at
            or dispatch.announcement.workflow_state != Announcement.WorkflowState.PUBLISHED
            or dispatch.announcement.publish_date > timezone.localdate()
        ):
            if dispatch.announcement.removed_at:
                dispatch.status = dispatch.Status.CANCELLED
                dispatch.error_code = "announcement_removed"
                dispatch.error_message = "The announcement was removed before dispatch."
                dispatch.completed_at = timezone.now()
                dispatch.save(update_fields=[
                    "status", "error_code", "error_message", "completed_at", "updated_at"
                ])
            return dispatch
        dispatch.status = dispatch.Status.SUBMITTING
        dispatch.status_counts = {"submitting": dispatch.recipient_count}
        dispatch.save(update_fields=["status", "status_counts", "updated_at"])

    numbers = _ready_numbers(dispatch)
    if not numbers:
        with transaction.atomic():
            dispatch = AnnouncementNotificationDispatch.objects.select_for_update().get(pk=dispatch_id)
            dispatch.status = dispatch.Status.CANCELLED
            dispatch.error_code = 'no_current_recipients'
            dispatch.error_message = 'No current recipients remain eligible for SMS delivery.'
            dispatch.completed_at = timezone.now()
            dispatch.status_counts = {'cancelled': dispatch.recipient_count}
            dispatch.save(update_fields=[
                'status', 'error_code', 'error_message', 'completed_at',
                'status_counts', 'updated_at',
            ])
        return dispatch
    try:
        result = client_factory().send_sms(numbers, dispatch.message)
    except TextBeeUncertainError as error:
        final_status, error_code = dispatch.Status.UNKNOWN, error.code
        error_message = str(error)
    except (TextBeeConfigurationError, TextBeeRejectedError) as error:
        final_status, error_code = dispatch.Status.FAILED, error.code
        error_message = str(error)
    else:
        with transaction.atomic():
            dispatch = AnnouncementNotificationDispatch.objects.select_for_update().get(pk=dispatch_id)
            dispatch.status = dispatch.Status.SUBMITTED
            dispatch.provider_batch_id = result["batch_id"]
            dispatch.submitted_at = timezone.now()
            dispatch.status_counts = {"pending": result["recipient_count"]}
            dispatch.error_code = ""
            dispatch.error_message = ""
            dispatch.save(update_fields=[
                "status", "provider_batch_id", "submitted_at", "status_counts",
                "error_code", "error_message", "updated_at",
            ])
        return dispatch

    with transaction.atomic():
        dispatch = AnnouncementNotificationDispatch.objects.select_for_update().get(pk=dispatch_id)
        dispatch.status = final_status
        dispatch.error_code = error_code
        dispatch.error_message = error_message
        dispatch.completed_at = timezone.now()
        dispatch.status_counts = {final_status: dispatch.recipient_count}
        dispatch.save(update_fields=[
            "status", "error_code", "error_message", "completed_at",
            "status_counts", "updated_at",
        ])
    return dispatch


def _batch_data(payload):
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    return data if isinstance(data, dict) else {}


def sync_dispatch(dispatch_id, *, client_factory=TextBeeClient):
    """Refresh a provider batch without changing simulation records."""
    if not settings.SMS_ENABLED:
        return None
    dispatch = AnnouncementNotificationDispatch.objects.get(pk=dispatch_id)
    if dispatch.mode != dispatch.MODE_LIVE or not dispatch.provider_batch_id:
        return dispatch
    try:
        data = _batch_data(client_factory().get_batch(dispatch.provider_batch_id))
    except TextBeeUncertainError:
        return dispatch
    except (TextBeeConfigurationError, TextBeeRejectedError) as error:
        dispatch.error_code = error.code
        dispatch.error_message = str(error)
        dispatch.save(update_fields=["error_code", "error_message", "updated_at"])
        return dispatch

    counts = {
        key: int(data.get(source) or 0)
        for key, source in {
            "pending": "pendingCount", "dispatched": "dispatchedCount",
            "sent": "sentCount", "delivered": "deliveredCount",
            "failed": "failureCount", "unknown": "unknownCount",
        }.items()
    }
    provider_status = str(data.get("status") or "unknown").lower()
    status_map = {
        "completed": dispatch.Status.COMPLETED,
        "partial_success": dispatch.Status.PARTIAL_SUCCESS,
        "failed": dispatch.Status.FAILED,
        "unknown": dispatch.Status.UNKNOWN,
        "pending": dispatch.Status.SUBMITTED,
        "processing": dispatch.Status.SUBMITTED,
    }
    dispatch.status = status_map.get(provider_status, dispatch.Status.UNKNOWN)
    dispatch.status_counts = counts
    dispatch.error_code = ""
    dispatch.error_message = ""
    if dispatch.status in {
        dispatch.Status.COMPLETED, dispatch.Status.PARTIAL_SUCCESS, dispatch.Status.FAILED
    }:
        dispatch.completed_at = timezone.now()
    dispatch.save(update_fields=[
        "status", "status_counts", "error_code", "error_message",
        "completed_at", "updated_at",
    ])
    return dispatch
