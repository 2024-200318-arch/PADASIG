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
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="published_announcements",
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="archived_announcements",
    )
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="removed_announcements",
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_announcements")  # Authoring staff account.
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
        if self.created_by_id and not self.created_by.is_staff:
            raise ValidationError("Only staff may author announcements.")
        if self.revision_of_id and self.revision_of_id == self.pk:
            raise ValidationError({"revision_of": "An announcement cannot revise itself."})
        if self.pk and self.post_type != "main" and self.inclusion_records.exists():
            raise ValidationError("A post with inclusion records cannot become a reminder.")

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
    senior = models.ForeignKey("accounts.Senior", on_delete=models.PROTECT, related_name="inclusion_records")  # Exact registered senior match.
    announcement = models.ForeignKey(Announcement, on_delete=models.PROTECT, related_name="inclusion_records", limit_choices_to={"post_type": "main"})  # Main post only.
    updated_at = models.DateTimeField(auto_now=True)  # Source of 'Updated by OSCA on [date]' for this imported list match.
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="updated_inclusion_records")  # Staff member who uploaded the source list.

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["senior", "announcement"], name="unique_senior_announcement"),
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
        return f"{self.senior.senior_id}: {self.announcement.title}"


class AnnouncementRead(models.Model):
    senior = models.ForeignKey("accounts.Senior", on_delete=models.PROTECT, related_name="announcement_reads")  # Reader; no row means unread.
    announcement = models.ForeignKey(Announcement, on_delete=models.PROTECT, related_name="read_receipts")  # Read post.
    read_at = models.DateTimeField(default=timezone.now)  # First read time.

    class Meta:
        constraints = [models.UniqueConstraint(fields=["senior", "announcement"], name="unique_announcement_read")]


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
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="announcement_audit_events",
    )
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
    announcement = models.ForeignKey(
        Announcement, on_delete=models.PROTECT, related_name="notification_dispatches"
    )
    channel = models.CharField(max_length=12, choices=[(CHANNEL_SMS, "SMS")])
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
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
    """Saved SMS preparation only; never represents an attempted or sent message."""

    MODE_SIMULATION = "simulation"
    announcement = models.OneToOneField(
        Announcement, on_delete=models.CASCADE, related_name="sms_batch"
    )
    enabled = models.BooleanField(default=False)
    message = models.TextField(blank=True, max_length=1000)
    mode = models.CharField(
        max_length=12,
        choices=[(MODE_SIMULATION, "Simulation Mode")],
        default=MODE_SIMULATION,
        editable=False,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_sms_simulation_batches",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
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
        return f"{self.announcement} — SMS simulation"


class AnnouncementSMSRecipient(models.Model):
    """Private recipient snapshot for a simulated batch, separate from dispatch data."""

    class Status(models.TextChoices):
        READY = "ready", "Ready"
        MISSING = "missing", "Missing"
        INVALID = "invalid", "Invalid"
        DUPLICATE = "duplicate", "Duplicate"

    batch = models.ForeignKey(
        AnnouncementSMSBatch, on_delete=models.CASCADE, related_name="recipients"
    )
    senior = models.ForeignKey(
        "accounts.Senior", on_delete=models.PROTECT,
        db_column="senior_record_id",
        related_name="sms_simulation_recipients",
    )
    senior_id_snapshot = models.CharField(max_length=5)
    full_name = models.CharField(max_length=200)
    contact_number = models.CharField(max_length=30, blank=True)
    normalized_number = models.CharField(max_length=13, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)

    class Meta:
        ordering = ["senior_id_snapshot"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "senior"], name="unique_sms_simulation_recipient"
            ),
        ]
        indexes = [models.Index(fields=["batch", "status"], name="sms_batch_status_idx")]

    def __str__(self):
        return f"{self.batch.announcement} — {self.senior_id_snapshot} ({self.status})"
