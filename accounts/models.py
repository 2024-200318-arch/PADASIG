from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from decimal import Decimal
from django.db import models
from pathlib import Path
from uuid import uuid4
from .validators import normalize_senior_id, validate_senior_id


def profile_picture_upload_to(instance, filename):
    suffix = Path(filename).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png"}:
        suffix = ".jpg"
    return f"profile_pictures/{instance.pk}/{uuid4().hex}{suffix}"


class User(AbstractUser):
    must_change_staff_password = models.BooleanField(default=False)

    """Django credentials and permissions; staff do not need a Senior ID.

    Inherits username, hashed password, is_active, is_staff, is_superuser,
    groups, user_permissions, date_joined, and last_login from AbstractUser.
    Seniors use an internal username; public senior login uses Senior.senior_id.
    """


class LoginThrottle(models.Model):
    """Short-lived counters; keys conceal IDs and network addresses."""
    key = models.CharField(max_length=64, unique=True)
    failures = models.PositiveIntegerField(default=0)
    window_started_at = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)


class Senior(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="senior")  # Login credentials.
    senior_id = models.CharField(max_length=5, unique=True, validators=[validate_senior_id])  # Text preserves leading zeros; unique adds an index.
    full_name = models.CharField(max_length=200)  # Registered display name; never a matching key.
    date_of_birth = models.DateField(null=True, blank=True)  # Staff-reviewed date; nullable for incomplete records.
    barangay = models.CharField(max_length=100, blank=True)  # Staff-maintained barangay.
    benefit_category = models.CharField(max_length=100, blank=True)  # Descriptive category, not an eligibility rule.
    address_details = models.TextField(blank=True)  # Senior-editable address details in a later phase.
    mobile_number = models.CharField(max_length=30, blank=True)  # Current approved contact.
    preferred_language = models.CharField(max_length=3, choices=[("fil", "Filipino"), ("en", "English")], default="en")  # Interface language.
    text_size = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("100.00"), validators=[MinValueValidator(90), MaxValueValidator(130)])  # Portal font scale, percent.
    must_change_password = models.BooleanField(default=True)  # Future first-login/password-reset gate.
    onboarding_completed_at = models.DateTimeField(null=True, blank=True)  # Null only while first-login profile setup is required.
    profile_picture = models.FileField(upload_to=profile_picture_upload_to, blank=True)  # Private senior-owned photo; served only by an authenticated view.
    consent_accepted_at = models.DateTimeField(null=True, blank=True)  # Future privacy-notice acceptance time.
    date_created = models.DateTimeField(auto_now_add=True)  # Profile creation time.

    class Meta:
        ordering = ["senior_id"]
        constraints = [models.CheckConstraint(condition=models.Q(senior_id__regex=r"^[0-9]{5}$"), name="senior_five_ascii_digits")]

    @property
    def initials(self):
        return "".join(part[0].upper() for part in self.full_name.split() if part)[:3]

    def clean(self):
        super().clean()
        self.senior_id = normalize_senior_id(self.senior_id)
        validate_senior_id(self.senior_id)
        if self.user_id and self.user.is_staff:
            raise ValidationError("Staff accounts must not be linked to a senior profile.")

    def save(self, *args, **kwargs):
        self.senior_id = normalize_senior_id(self.senior_id)
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.senior_id} - {self.full_name}"


class Proxy(models.Model):
    senior = models.OneToOneField(Senior, on_delete=models.PROTECT, related_name="proxy")  # One proxy per senior, no login.
    name = models.CharField(max_length=200)  # Authorized proxy's name.
    mobile_number = models.CharField(max_length=30, blank=True)  # Approved proxy contact.
    consent_on_file = models.BooleanField(default=False)  # Written proxy consent recorded by staff.

    def __str__(self):
        return f"Proxy for {self.senior.senior_id}"


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class PendingContactChange(models.Model):
    senior = models.ForeignKey(Senior, on_delete=models.PROTECT, related_name="contact_changes")  # Request owner.
    field_name = models.CharField(max_length=12, choices=[("mobile", "Mobile"), ("proxy_name", "Proxy name"), ("proxy_mobile", "Proxy mobile")])  # Contact field to review.
    old_value = models.CharField(max_length=200, blank=True)  # Snapshot; remains active until approval.
    new_value = models.CharField(max_length=200)  # Proposed replacement.
    status = models.CharField(max_length=8, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)  # Staff review result.
    requested_at = models.DateTimeField(auto_now_add=True)  # Request time.
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="contact_reviews")  # Reviewing staff account; retained requests survive staff deletion.
    reviewed_at = models.DateTimeField(null=True, blank=True)  # Review time.

    class Meta:
        constraints = [models.UniqueConstraint(fields=["senior", "field_name"], condition=models.Q(status="pending"), name="one_pending_contact_per_field")]


class CorrectionRequest(models.Model):
    senior = models.ForeignKey(Senior, on_delete=models.PROTECT, related_name="correction_requests")  # Request owner.
    field_name = models.CharField(max_length=16, choices=[("date_of_birth", "Date of birth"), ("barangay", "Barangay"), ("benefit_category", "Benefit category")])  # Staff-maintained field.
    requested_value = models.CharField(max_length=200)  # Proposed correction; no automatic changes.
    reason = models.TextField()  # Senior's explanation.
    status = models.CharField(max_length=8, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)  # Staff review result.
    requested_at = models.DateTimeField(auto_now_add=True)  # Creation timestamp.
    updated_at = models.DateTimeField(auto_now=True)  # Most recent request edit.


class ChangeLog(models.Model):
    senior = models.ForeignKey(Senior, null=True, blank=True, on_delete=models.SET_NULL, related_name="change_logs")  # Null after privacy-preserving account deletion.
    subject_reference = models.UUIDField(null=True, blank=True, db_index=True)  # Opaque grouping key for anonymized history.
    action = models.CharField(max_length=100)  # Short audit event name.
    details = models.JSONField(default=dict)  # Structured audit metadata; never passwords.
    created_at = models.DateTimeField(auto_now_add=True)  # Event time.

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(senior__isnull=False) | models.Q(subject_reference__isnull=False),
                name="changelog_current_or_anonymized",
            ),
        ]


class AdministrativeAudit(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="administrative_actions")
    target = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="administrative_history")
    actor_label = models.CharField(max_length=100, blank=True)
    target_label = models.CharField(max_length=100, blank=True)
    action = models.CharField(max_length=100)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class BulkSeniorImport(models.Model):
    class Status(models.TextChoices):
        INVALID = "invalid", "Invalid"
        VALIDATED = "validated", "Validated"
        CREATED = "created", "Created"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bulk_senior_imports",
    )
    status = models.CharField(max_length=12, choices=Status.choices)
    source_filename = models.CharField(max_length=255, blank=True)
    total_records = models.PositiveIntegerField(default=0)
    valid_records = models.PositiveIntegerField(default=0)
    invalid_records = models.PositiveIntegerField(default=0)
    duplicate_records = models.PositiveIntegerField(default=0)
    validated_payload = models.JSONField(default=list, blank=True)
    validation_errors = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class SeniorInvitation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    batch = models.ForeignKey(
        BulkSeniorImport,
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    senior = models.OneToOneField(
        Senior,
        on_delete=models.PROTECT,
        related_name="registration_invitation",
    )
    email = models.EmailField()
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    next_attempt_at = models.DateTimeField(db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    lock_token = models.UUIDField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["status", "next_attempt_at"],
                name="invite_status_due_idx",
            ),
        ]
