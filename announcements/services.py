import csv
import io
import re
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Senior
from .models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementNotificationDispatch,
    AnnouncementRequirementImage,
    InclusionRecord,
)
from .sms import copy_sms_batch, refresh_sms_recipients


SENIOR_ID_RE = re.compile(r"^\d{5}$")
MAX_LIST_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class CSVValidationIssue:
    row: int
    senior_id: str
    issue: str


class BeneficiaryCSVValidationError(ValidationError):
    def __init__(self, issues):
        self.issues = list(issues)
        count = len(self.issues)
        super().__init__(
            f"The beneficiary CSV was rejected with {count} validation error(s). "
            "Download the error report, correct every row, and upload the complete file again."
        )

    def as_csv(self):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["row", "senior_id", "validation_error"])
        for issue in self.issues:
            # Validation reports may contain rejected, untrusted spreadsheet formulas.
            senior_id = issue.senior_id
            if senior_id.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
                senior_id = "'" + senior_id
            writer.writerow([issue.row, senior_id, issue.issue])
        return output.getvalue()


def _read_csv_text(file_object):
    if getattr(file_object, "size", 0) > MAX_LIST_BYTES:
        raise BeneficiaryCSVValidationError([
            CSVValidationIssue(1, "", "The file exceeds the 2 MB size limit.")
        ])
    file_object.seek(0)
    raw = file_object.read()
    file_object.seek(0)
    if isinstance(raw, str):
        return raw
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise BeneficiaryCSVValidationError([
            CSVValidationIssue(1, "", "The file must use UTF-8 encoding.")
        ]) from error


def validate_beneficiary_csv(file_object):
    """Return registered IDs only when every CSV row is valid and unique."""
    text = _read_csv_text(file_object)
    rows = list(csv.reader(io.StringIO(text)))
    header_row = rows[0] if rows else []
    headers = {str(header).strip().lower(): index for index, header in enumerate(header_row)}
    source_index = headers.get("senior_id")
    if source_index is None:
        raise BeneficiaryCSVValidationError([
            CSVValidationIssue(1, "", "A senior_id column is required.")
        ])

    issues = []
    senior_ids = []
    rows_by_id = {}
    for row_number, row in enumerate(rows[1:], start=2):
        senior_id = (
            row[source_index].strip() if source_index < len(row) else ""
        )
        if not senior_id:
            issues.append(CSVValidationIssue(row_number, "", "Senior ID is missing."))
            continue
        if not SENIOR_ID_RE.fullmatch(senior_id):
            issues.append(CSVValidationIssue(
                row_number, senior_id, "Senior ID must contain exactly five digits."
            ))
            continue
        if senior_id in rows_by_id:
            issues.append(CSVValidationIssue(
                row_number, senior_id,
                f"Duplicate Senior ID; first listed on row {rows_by_id[senior_id]}.",
            ))
            continue
        rows_by_id[senior_id] = row_number
        senior_ids.append(senior_id)

    if not senior_ids and not issues:
        issues.append(CSVValidationIssue(2, "", "The CSV does not contain any beneficiary rows."))

    registered = set(Senior.objects.filter(
        senior_id__in=senior_ids
    ).values_list("senior_id", flat=True))
    for senior_id in senior_ids:
        if senior_id not in registered:
            issues.append(CSVValidationIssue(
                rows_by_id[senior_id], senior_id,
                "Senior ID is not registered in PADASIG.",
            ))

    if issues:
        raise BeneficiaryCSVValidationError(issues)
    return senior_ids


def parse_senior_ids(file_object):
    """Backward-compatible strict parser used by imports and tests."""
    return validate_beneficiary_csv(file_object)


def validate_registered_seniors(senior_ids):
    registered = set(Senior.objects.filter(
        senior_id__in=senior_ids
    ).values_list("senior_id", flat=True))
    missing = sorted(set(senior_ids) - registered)
    if missing:
        raise ValidationError(
            f"{len(missing)} Senior ID(s) in the CSV are not registered in PADASIG."
        )


@transaction.atomic
def sync_inclusion_records(announcement, senior_ids, updated_by):
    """Make record existence exactly match a fully validated private list."""
    senior_ids = list(senior_ids)
    if len(senior_ids) != len(set(senior_ids)):
        raise ValidationError("Duplicate Senior IDs are not allowed.")
    validate_registered_seniors(senior_ids)
    seniors = list(Senior.objects.filter(senior_id__in=senior_ids))
    InclusionRecord.objects.filter(announcement=announcement).exclude(
        senior__in=seniors
    ).delete()
    existing_senior_pks = set(InclusionRecord.objects.filter(
        announcement=announcement, senior__in=seniors
    ).values_list("senior_id", flat=True))
    InclusionRecord.objects.bulk_create([
        InclusionRecord(senior=senior, announcement=announcement, updated_by=updated_by)
        for senior in seniors if senior.pk not in existing_senior_pks
    ])
    InclusionRecord.objects.filter(
        announcement=announcement, senior__in=seniors
    ).update(updated_by=updated_by, updated_at=timezone.now())


def _require_permission(actor, codename):
    if not actor.is_authenticated or not actor.is_active or not actor.is_staff:
        raise PermissionDenied
    if not actor.is_superuser and not actor.has_perm(f"announcements.{codename}"):
        raise PermissionDenied


def _copy_revision_fields(source, actor):
    return {
        "benefit": source.benefit,
        "post_type": source.post_type,
        "title": source.title,
        "body": source.body,
        "photo": source.photo.name,
        "list_file": source.list_file.name,
        "pdf_file": source.pdf_file.name,
        "publish_date": source.publish_date,
        "payout_date": source.payout_date,
        "payout_start_time": source.payout_start_time,
        "payout_end_time": source.payout_end_time,
        "amount": source.amount,
        "venue": source.venue,
        "deadline": source.deadline,
        "required_documents": source.required_documents,
        "proxy_requirements": source.proxy_requirements,
        "help_desk_note": source.help_desk_note,
        "show_list_to_seniors": source.show_list_to_seniors,
        "workflow_state": Announcement.WorkflowState.DRAFT,
        "revision_of": source,
        "revision_number": source.revision_number + 1,
        "created_by": actor,
    }


@transaction.atomic
def create_announcement_revision(source, actor):
    _require_permission(actor, "create_announcement_revision")
    source = Announcement.objects.select_for_update().get(pk=source.pk)
    if source.removed_at:
        raise ValidationError("A removed announcement cannot be revised.")
    if source.workflow_state != Announcement.WorkflowState.PUBLISHED:
        raise ValidationError("Only a published announcement can start a revision.")
    existing = source.revisions.filter(
        workflow_state=Announcement.WorkflowState.DRAFT
    ).first()
    if existing:
        raise ValidationError(
            f"Draft revision {existing.revision_number} already exists for this announcement."
        )
    revision = Announcement.objects.create(**_copy_revision_fields(source, actor))
    for reference in source.requirement_images.all():
        AnnouncementRequirementImage.objects.create(
            announcement=revision,
            audience=reference.audience,
            requirement_text=reference.requirement_text,
            image=reference.image.name,
        )
    copy_sms_batch(source, revision, actor, publication_summary(revision)["senior_ids"])
    AnnouncementAuditLog.objects.create(
        announcement=revision, actor=actor, action="revision_created",
        revision_number=revision.revision_number,
        metadata={"source_announcement_id": source.pk},
    )
    return revision


def publication_summary(announcement):
    senior_ids = []
    validation_error = None
    validation_errors = []
    if announcement.list_file:
        try:
            with announcement.list_file.open("rb") as source:
                senior_ids = validate_beneficiary_csv(source)
        except BeneficiaryCSVValidationError as error:
            validation_error = error
        except OSError:
            validation_errors.append("The saved beneficiary file is unavailable. Upload it again before publication.")
    if not announcement.title.strip():
        validation_errors.append("An announcement title is required.")
    if not announcement.body.strip():
        validation_errors.append("Announcement content is required before publication.")
    payout_errors = announcement.payout_validation_errors(require_complete=True)
    validation_errors.extend(payout_errors.values())
    try:
        announcement.full_clean()
    except ValidationError as error:
        validation_errors.extend(error.messages)
    return {
        "validation_errors": validation_errors,
        "beneficiary_count": len(senior_ids),
        "senior_ids": senior_ids,
        "validation_error": validation_error,
        "senior_requirements": [
            value.strip() for value in announcement.required_documents.splitlines()
            if value.strip()
        ],
        "proxy_requirements": [
            value.strip() for value in announcement.proxy_requirements.splitlines()
            if value.strip()
        ],
    }


@transaction.atomic
def publish_announcement(announcement, actor):
    _require_permission(actor, "publish_announcement")
    announcement = Announcement.objects.select_for_update().get(pk=announcement.pk)
    if announcement.workflow_state != Announcement.WorkflowState.DRAFT:
        raise ValidationError("Only a draft can be published.")
    summary = publication_summary(announcement)
    if summary["validation_error"]:
        raise summary["validation_error"]
    if summary["validation_errors"]:
        raise ValidationError(summary["validation_errors"])
    if announcement.list_file and (
        announcement.post_type != "main" or not announcement.benefit_id
    ):
        raise ValidationError(
            "A beneficiary CSV requires a main announcement with a benefit program."
        )
    if announcement.show_list_to_seniors and not announcement.pdf_file:
        raise ValidationError("A redacted PDF is required before it can be shown to seniors.")
    # Refresh the simulation snapshot from current approved contact records.
    # This never creates a dispatch row and never contacts an external provider.
    refresh_sms_recipients(announcement, summary["senior_ids"])

    previous = None
    if announcement.revision_of_id:
        previous = Announcement.objects.select_for_update().get(
            pk=announcement.revision_of_id
        )
        if (
            previous.workflow_state != Announcement.WorkflowState.PUBLISHED
            or previous.removed_at
        ):
            raise ValidationError(
                "This revision is stale because its previous version is no longer published."
            )

    now = timezone.now()
    announcement.workflow_state = Announcement.WorkflowState.PUBLISHED
    announcement.published_at = now
    announcement.published_by = actor
    announcement.archived_at = None
    announcement.archived_by = None
    announcement.save()
    sync_inclusion_records(announcement, summary["senior_ids"], actor)

    if previous:
        previous.workflow_state = Announcement.WorkflowState.ARCHIVED
        previous.archived_at = now
        previous.archived_by = actor
        previous.save(update_fields=[
            "workflow_state", "archived_at", "archived_by", "updated_at",
        ])
        AnnouncementAuditLog.objects.create(
            announcement=previous, actor=actor, action="superseded",
            revision_number=previous.revision_number,
            metadata={"replacement_announcement_id": announcement.pk},
        )

    AnnouncementAuditLog.objects.create(
        announcement=announcement, actor=actor, action="published",
        revision_number=announcement.revision_number,
        metadata={
            "beneficiary_count": summary["beneficiary_count"],
            "replaced_announcement_id": previous.pk if previous else None,
        },
    )
    return announcement


@transaction.atomic
def archive_announcement(announcement, actor):
    _require_permission(actor, "archive_announcement")
    announcement = Announcement.objects.select_for_update().get(pk=announcement.pk)
    if announcement.removed_at:
        raise ValidationError("A removed announcement cannot be archived.")
    if announcement.workflow_state != Announcement.WorkflowState.PUBLISHED:
        raise ValidationError("Only a published announcement can be archived.")
    announcement.workflow_state = Announcement.WorkflowState.ARCHIVED
    announcement.archived_at = timezone.now()
    announcement.archived_by = actor
    announcement.save(update_fields=[
        "workflow_state", "archived_at", "archived_by", "updated_at",
    ])
    AnnouncementAuditLog.objects.create(
        announcement=announcement, actor=actor, action="archived",
        revision_number=announcement.revision_number,
    )
    return announcement


@transaction.atomic
def remove_announcement(announcement, actor):
    """Soft-remove one announcement version while preserving all related history."""
    _require_permission(actor, "remove_announcement")
    announcement = Announcement.objects.select_for_update().get(pk=announcement.pk)
    if announcement.removed_at:
        raise ValidationError("This announcement has already been removed.")

    removed_at = timezone.now()
    announcement.removed_at = removed_at
    announcement.removed_by = actor
    announcement.save(update_fields=["removed_at", "removed_by", "updated_at"])
    # A queued provider request is safe to cancel. Submitted requests are kept
    # as historical evidence because the provider may already be processing them.
    announcement.notification_dispatches.filter(
        channel=AnnouncementNotificationDispatch.CHANNEL_SMS,
        status=AnnouncementNotificationDispatch.Status.QUEUED,
    ).update(
        status=AnnouncementNotificationDispatch.Status.CANCELLED,
        error_code="announcement_removed",
        error_message="The announcement was removed before dispatch.",
        completed_at=removed_at,
        updated_at=removed_at,
    )
    AnnouncementAuditLog.objects.create(
        announcement=announcement,
        actor=actor,
        action="removed",
        revision_number=announcement.revision_number,
        metadata={
            "workflow_state": announcement.workflow_state,
            "removed_at": removed_at.isoformat(),
        },
    )
    return announcement


@transaction.atomic
def record_sms_dispatch(announcement, actor):
    """Legacy manual dispatch marker retained for existing administrative flows."""
    _require_permission(actor, "send_announcement_sms")
    announcement = Announcement.objects.select_for_update().get(pk=announcement.pk)
    if announcement.removed_at:
        raise ValidationError("SMS dispatch cannot be recorded for a removed announcement.")
    if announcement.workflow_state != Announcement.WorkflowState.PUBLISHED:
        raise ValidationError("SMS dispatch can only be recorded for a published announcement.")
    try:
        return AnnouncementNotificationDispatch.objects.create(
            announcement=announcement,
            channel=AnnouncementNotificationDispatch.CHANNEL_SMS,
            recorded_by=actor,
            mode=AnnouncementNotificationDispatch.MODE_LIVE,
            status=AnnouncementNotificationDispatch.Status.SUBMITTED,
            provider="legacy",
        )
    except IntegrityError as error:
        raise ValidationError(
            "An SMS dispatch has already been recorded for this announcement."
        ) from error
