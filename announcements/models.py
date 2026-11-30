from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone


def requirement_reference_upload_to(instance, filename):
    return f"requirement_references/{instance.announcement_id}/{filename}"


class AnnouncementQuerySet(models.QuerySet):
    def published(self, on_date=None):
        """Public senior-facing posts that have reached their publication date."""
        on_date = on_date or timezone.localdate()
        return self.filter(
            workflow_state=Announcement.WorkflowState.PUBLISHED,
            is_published=True,
            removed_at__isnull=True,
            publish_date__lte=on_date,
        )

    def active_main(self, on_date=None):
        """Display window only; never determines eligibility."""
        on_date = on_date or timezone.localdate()
        return self.published(on_date).filter(post_type="main", payout_date__gte=on_date)

    def not_in_list(self, senior, on_date=None):
        return self.active_main(on_date).exclude(inclusion_records__senior=senior)

    def no_active_benefit(self, on_date=None):
        return not self.active_main(on_date).exists()


class Announcement(models.Model):
    class WorkflowState(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    benefit = models.ForeignKey("benefits.Benefit", on_delete=models.PROTECT, related_name="announcements", null=True, blank=True)  # Empty means a general advisory.
    post_type = models.CharField(max_length=8, choices=[("main", "Main"), ("reminder", "Reminder")], default="main")  # Reminders cannot carry inclusion records.
    title = models.CharField(max_length=200)  # Post heading.
    body = models.TextField()  # Official announcement content.
    photo = models.FileField(upload_to="announcement_photos/%Y/%m/", blank=True)  # Public post artwork, served only through an authenticated view.
    list_file = models.FileField(upload_to="beneficiary_lists/%Y/%m/", blank=True)  # Private CSV with a senior_id column; never served to seniors.
    pdf_file = models.FileField(upload_to="beneficiary_pdfs/%Y/%m/", blank=True)  # Protected attachment; exposed only by the gated senior view when permitted.
    publish_date = models.DateField()  # Scheduled date; future-dated posts are excluded from active queries.
    payout_date = models.DateField(null=True, blank=True)  # Display activity ends after this date; null is unscheduled.
    payout_start_time = models.TimeField(null=True, blank=True)  # Local claiming start time.
    payout_end_time = models.TimeField(null=True, blank=True)  # Local claiming end time.
    amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)  # Published amount, never a float.
    venue = models.CharField(max_length=250, blank=True)  # Payout venue.
    deadline = models.DateField(null=True, blank=True)  # Optional response or verification deadline.
    required_documents = models.TextField(blank=True)  # One requirement per line.
    proxy_requirements = models.TextField(blank=True)  # Separate proxy instructions.
    help_desk_note = models.TextField(blank=True)  # Senior-safe help guidance shown with the post.
    show_list_to_seniors = models.BooleanField(default=False)  # The protected PDF route also enforces this flag.
    is_published = models.BooleanField(default=False)  # Explicit staff publishing gate.
    workflow_state = models.CharField(
        max_length=10, choices=WorkflowState.choices, default=WorkflowState.DRAFT,
        db_index=True,
    )
    revision_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT,
        related_name="revisions",
    )
    revision_number = models.PositiveIntegerField(default=1)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="published_announcements",
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="archived_announcements",
    )
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="removed_announcements",
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_announcements")  # Authorship survives staff deletion without retaining the account.
    updated_at = models.DateTimeField(auto_now=True)  # Post changes, not inclusion status changes.
    objects = AnnouncementQuerySet.as_manager()

    class Meta:
        ordering = ["-publish_date", "-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__isnull=True) | models.Q(amount__gte=0), name="announcement_nonnegative_amount"),
            models.CheckConstraint(condition=(models.Q(payout_start_time__isnull=True, payout_end_time__isnull=True) | models.Q(payout_start_time__isnull=False, payout_end_time__isnull=False, payout_end_time__gt=models.F("payout_start_time"))), name="announcement_valid_payout_times"),
        ]
        permissions = [
            ("publish_announcement", "Can publish announcements"),
            ("archive_announcement", "Can archive announcements"),
            ("create_announcement_revision", "Can create announcement revisions"),
            ("send_announcement_sms", "Can record an SMS notification dispatch"),
            ("remove_announcement", "Can remove announcements"),
        ]

    def clean(self):
        super().clean()
        payout_errors = self.payout_validation_errors(
            require_complete=self.workflow_state != self.WorkflowState.DRAFT,
        )
        if payout_errors:
            raise ValidationError(payout_errors)
        if self.created_by_id and not self.created_by.is_staff:
            raise ValidationError("Only staff may author announcements.")
        if self.revision_of_id and self.revision_of_id == self.pk:
            raise ValidationError({"revision_of": "An announcement cannot revise itself."})
        if self.pk and self.post_type != "main" and self.inclusion_records.exists():
            raise ValidationError("A post with inclusion records cannot become a reminder.")

    def payout_validation_errors(self, *, require_complete=False):
        """Return field-addressable payout errors before database constraints run."""
        errors = {}
        values = {
            "payout_date": self.payout_date,
            "payout_start_time": self.payout_start_time,
            "payout_end_time": self.payout_end_time,
            "venue": (self.venue or "").strip(),
            "amount": self.amount,
        }
        has_payout = any(value not in (None, "") for value in values.values())
        if values["amount"] is not None and values["amount"] < 0:
            errors["amount"] = "Enter a valid non-negative amount."
        start, end = values["payout_start_time"], values["payout_end_time"]
        if start and not end:
            errors["payout_end_time"] = "Please enter the payout end time."
        elif end and not start:
            errors["payout_start_time"] = "Please enter the payout start time."
        elif start and end and end <= start:
            errors["payout_end_time"] = "Payout end time must be later than the start time."
        if require_complete and has_payout:
            required = {
                "payout_date": "Please select the payout date.",
                "payout_start_time": "Please enter the payout start time.",
                "payout_end_time": "Please enter the payout end time.",
                "venue": "Please enter the payout venue.",
            }
            for field, message in required.items():
                if values[field] in (None, ""):
                    errors.setdefault(field, message)
        return errors

    def clean_fields(self, exclude=None):
        # Incomplete drafts may omit content; publication rechecks it explicitly.
        excluded = set(exclude or ())
        if self.workflow_state == self.WorkflowState.DRAFT:
            excluded.add("body")
        super().clean_fields(exclude=excluded)

    def save(self, *args, **kwargs):
        if self._state.adding and self.is_published and self.workflow_state == self.WorkflowState.DRAFT:
            self.workflow_state = self.WorkflowState.PUBLISHED
        self.is_published = (
            self.workflow_state == self.WorkflowState.PUBLISHED
            and self.removed_at is None
        )
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"is_published"}
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class InclusionRecord(models.Model):
    senior = models.ForeignKey("accounts.Senior", null=True, blank=True, on_delete=models.SET_NULL, related_name="inclusion_records")  # Null after anonymization; the historical row still counts.
    announcement = models.ForeignKey(Announcement, on_delete=models.PROTECT, related_name="inclusion_records", limit_choices_to={"post_type": "main"})  # Main post only.
    updated_at = models.DateTimeField(auto_now=True)  # Source of 'Updated by OSCA on [date]' for this imported list match.
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="updated_inclusion_records")  # Staff link may be anonymized while the record remains.
    is_anonymized = models.BooleanField(default=False, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["senior", "announcement"], name="unique_senior_announcement"),
            models.CheckConstraint(
                condition=models.Q(senior__isnull=False) | models.Q(is_anonymized=True),
                name="inclusion_current_or_anonymized",
            ),
        ]

    def clean(self):
        super().clean()
        if self.announcement_id and self.announcement.post_type != "main":
            raise ValidationError({"announcement": "Reminder posts cannot have inclusion records."})
        if self.updated_by_id and not self.updated_by.is_staff:
            raise ValidationError({"updated_by": "An authorized staff account must confirm this record."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        label = self.senior.senior_id if self.senior_id else "Deleted senior"
        return f"{label}: {self.announcement.title}"


class AnnouncementRead(models.Model):
    senior = models.ForeignKey("accounts.Senior", null=True, blank=True, on_delete=models.SET_NULL, related_name="announcement_reads")  # Reader link is removed when the account is anonymized.
    announcement = models.ForeignKey(Announcement, on_delete=models.PROTECT, related_name="read_receipts")  # Read post.
    read_at = models.DateTimeField(default=timezone.now)  # First read time.
    is_anonymized = models.BooleanField(default=False, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["senior", "announcement"], name="unique_announcement_read"),
            models.CheckConstraint(
                condition=models.Q(senior__isnull=False) | models.Q(is_anonymized=True),
                name="read_current_or_anonymized",
            ),
        ]


class AnnouncementRequirementImage(models.Model):
    AUDIENCE_CHOICES = [("senior", "For Senior"), ("proxy", "For Proxy")]

    announcement = models.ForeignKey(
        Announcement, on_delete=models.CASCADE, related_name="requirement_images"
    )
    audience = models.CharField(max_length=10, choices=AUDIENCE_CHOICES)
    requirement_text = models.CharField(
        max_length=300,
        help_text="Enter the requirement exactly as it appears in the announcement.",
    )
    image = models.FileField(
        upload_to=requirement_reference_upload_to,
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "webp"])],
        help_text="Upload a PNG, JPG, or WebP reference image without personal information.",
    )

    class Meta:
        ordering = ["audience", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["announcement", "audience", "requirement_text"],
                name="unique_announcement_requirement_image",
            )
        ]

    def clean(self):
        super().clean()
        if not self.announcement_id or not self.requirement_text:
            return
        source = (
            self.announcement.required_documents
            if self.audience == "senior"
            else self.announcement.proxy_requirements
        )
        requirements = {line.strip() for line in source.splitlines() if line.strip()}
        if self.requirement_text.strip() not in requirements:
            raise ValidationError({
                "requirement_text":
                    "This text must exactly match one requirement in the selected announcement."
            })

    def save(self, *args, **kwargs):
        self.requirement_text = self.requirement_text.strip()
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.announcement}: {self.get_audience_display()} — {self.requirement_text}"


class AnnouncementAuditLog(models.Model):
    announcement = models.ForeignKey(
        Announcement, on_delete=models.PROTECT, related_name="audit_logs"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="announcement_audit_events",
    )
    actor_label = models.CharField(max_length=100, blank=True)
    action = models.CharField(max_length=40)
    revision_number = models.PositiveIntegerField(default=1)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.announcement} — {self.action}"


class AnnouncementNotificationDispatch(models.Model):
    CHANNEL_SMS = "sms"
    MODE_SIMULATION = "simulation"
    MODE_LIVE = "live"

    class Status(models.TextChoices):
        SIMULATED = "simulated", "Simulated"
        QUEUED = "queued", "Queued"
        SUBMITTING = "submitting", "Submitting"
        SUBMITTED = "submitted", "Submitted to provider"
        COMPLETED = "completed", "Completed"
        PARTIAL_SUCCESS = "partial_success", "Partially successful"
        FAILED = "failed", "Failed"
        UNKNOWN = "unknown", "Unknown"
        CANCELLED = "cancelled", "Cancelled"

    announcement = models.ForeignKey(
        Announcement, on_delete=models.PROTECT, related_name="notification_dispatches"
    )
    channel = models.CharField(max_length=12, choices=[(CHANNEL_SMS, "SMS")])
    mode = models.CharField(
        max_length=12,
        choices=[(MODE_SIMULATION, "Simulation Mode"), (MODE_LIVE, "Live Mode")],
        default=MODE_SIMULATION,
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.SIMULATED,
        db_index=True,
    )
    provider = models.CharField(max_length=30, default="textbee")
    provider_batch_id = models.CharField(max_length=100, blank=True)
    message = models.TextField(blank=True, max_length=1000)
    recipient_count = models.PositiveIntegerField(default=0)
    invalid_recipient_count = models.PositiveIntegerField(default=0)
    segment_count = models.PositiveIntegerField(default=0)
    status_counts = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    error_message = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="recorded_announcement_dispatches",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["announcement", "channel"],
                name="unique_announcement_notification_channel",
            )
        ]

    def __str__(self):
        return f"{self.announcement} — {self.get_channel_display()}"


class AnnouncementSMSBatch(models.Model):
    """Saved SMS preparation; dispatch outcomes live in the dispatch model."""

    MODE_SIMULATION = "simulation"
    MODE_LIVE = "live"
    announcement = models.OneToOneField(
        Announcement, on_delete=models.CASCADE, related_name="sms_batch"
    )
    enabled = models.BooleanField(default=False)
    message = models.TextField(blank=True, max_length=1000)
    mode = models.CharField(
        max_length=12,
        choices=[(MODE_SIMULATION, "Simulation Mode"), (MODE_LIVE, "Live Mode")],
        default=MODE_SIMULATION,
        editable=False,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="created_sms_simulation_batches",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="updated_sms_simulation_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()
        self.message = self.message.strip()
        if self.enabled and not self.message:
            raise ValidationError({"message": "Enter an SMS message or disable notifications."})

    def save(self, *args, **kwargs):
        self.message = self.message.strip()
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.announcement} — {self.get_mode_display()}"


class AnnouncementSMSRecipient(models.Model):
    """Private recipient snapshot sourced only from the validated beneficiary CSV."""

    class Status(models.TextChoices):
        READY = "ready", "Ready"
        MISSING = "missing", "Missing"
        INVALID = "invalid", "Invalid"
        DUPLICATE = "duplicate", "Duplicate"

    batch = models.ForeignKey(
        AnnouncementSMSBatch, on_delete=models.CASCADE, related_name="recipients"
    )
    senior = models.ForeignKey(
        "accounts.Senior", null=True, blank=True, on_delete=models.SET_NULL,
        db_column="senior_record_id",
        related_name="sms_simulation_recipients",
    )
    senior_id_snapshot = models.CharField(max_length=5)
    full_name = models.CharField(max_length=200)
    contact_number = models.CharField(max_length=30, blank=True)
    normalized_number = models.CharField(max_length=13, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    is_suppressed = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["senior_id_snapshot"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "senior"], name="unique_sms_simulation_recipient"
            ),
            models.CheckConstraint(
                condition=models.Q(senior__isnull=False) | models.Q(is_suppressed=True),
                name="sms_recipient_current_or_suppressed",
            ),
        ]
        indexes = [models.Index(fields=["batch", "status"], name="sms_batch_status_idx")]

    def __str__(self):
        return f"{self.batch.announcement} — {self.senior_id_snapshot or 'Deleted senior'} ({self.status})"
