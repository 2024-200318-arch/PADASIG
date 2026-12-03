"""Persistent invitation delivery that can later be wrapped by another worker."""

from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import SeniorInvitation


def activation_url(invitation):
    user = invitation.senior.user
    path = reverse(
        "accounts:activate",
        args=[urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)],
    )
    return f"{settings.PADASIG_PUBLIC_BASE_URL.rstrip('/')}{path}"


def claim_next_invitation():
    now = timezone.now()
    stale_before = now - timedelta(seconds=settings.INVITATION_LOCK_TIMEOUT_SECONDS)
    with transaction.atomic():
        SeniorInvitation.objects.filter(
            status=SeniorInvitation.Status.PROCESSING,
            locked_at__lt=stale_before,
        ).update(
            status=SeniorInvitation.Status.FAILED,
            locked_at=None,
            lock_token=None,
            next_attempt_at=now,
            last_error="Previous delivery worker stopped before completion.",
        )
        invitation = (
            SeniorInvitation.objects.select_for_update(skip_locked=True)
            .select_related("senior__user")
            .filter(
                status__in=[SeniorInvitation.Status.PENDING, SeniorInvitation.Status.FAILED],
                next_attempt_at__lte=now,
                attempts__lt=F("max_attempts"),
            )
            .order_by("next_attempt_at", "created_at")
            .first()
        )
        if not invitation:
            return None
        invitation.status = SeniorInvitation.Status.PROCESSING
        invitation.attempts += 1
        invitation.locked_at = now
        invitation.lock_token = uuid4()
        invitation.save(update_fields=["status", "attempts", "locked_at", "lock_token", "updated_at"])
        return invitation


def deliver_invitation(invitation):
    lock_token = invitation.lock_token
    try:
        context = {
            "senior": invitation.senior,
            "activation_url": activation_url(invitation),
            "expiry_hours": settings.PASSWORD_RESET_TIMEOUT // 3600,
        }
        body = render_to_string("accounts/email/senior_invitation.txt", context)
        send_mail(
            subject="Activate your PADASIG senior account",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[invitation.email],
            fail_silently=False,
        )
    except Exception as error:
        with transaction.atomic():
            current = SeniorInvitation.objects.select_for_update().get(pk=invitation.pk)
            if current.lock_token != lock_token or current.status != SeniorInvitation.Status.PROCESSING:
                return False
            delay = min(
                settings.INVITATION_RETRY_BASE_SECONDS * (2 ** max(current.attempts - 1, 0)),
                settings.INVITATION_RETRY_MAX_SECONDS,
            )
            current.status = SeniorInvitation.Status.FAILED
            current.next_attempt_at = timezone.now() + timedelta(seconds=delay)
            current.locked_at = None
            current.lock_token = None
            current.last_error = str(error)[:500]
            current.save(update_fields=[
                "status", "next_attempt_at", "locked_at", "lock_token", "last_error", "updated_at",
            ])
        return False

    with transaction.atomic():
        current = SeniorInvitation.objects.select_for_update().get(pk=invitation.pk)
        if current.lock_token != lock_token or current.status != SeniorInvitation.Status.PROCESSING:
            return False
        current.status = SeniorInvitation.Status.SENT
        current.sent_at = timezone.now()
        current.locked_at = None
        current.lock_token = None
        current.last_error = ""
        current.save(update_fields=[
            "status", "sent_at", "locked_at", "lock_token", "last_error", "updated_at",
        ])
    return True
