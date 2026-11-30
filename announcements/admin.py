from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from accounts.admin import ReadOnlyAdmin
from .reporting import announcement_insights
from .forms import AnnouncementAdminForm, REPORT_SESSION_KEY, store_validation_report
from .models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementNotificationDispatch,
    AnnouncementRead,
    AnnouncementRequirementImage,
    InclusionRecord,
)
from .services import (
    archive_announcement,
    create_announcement_revision,
    publication_summary,
    publish_announcement,
)


class AnnouncementRequirementImageInline(admin.TabularInline):
    model = AnnouncementRequirementImage
    extra = 0
    fields = ["audience", "requirement_text", "image"]
    verbose_name = "Requirement reference image"
    verbose_name_plural = "Optional requirement reference images"

    def has_add_permission(self, request, obj=None):
        return bool(
            obj and obj.workflow_state == Announcement.WorkflowState.DRAFT
            and super().has_add_permission(request, obj)
        )

    def has_change_permission(self, request, obj=None):
        return bool(
            obj and obj.workflow_state == Announcement.WorkflowState.DRAFT
            and super().has_change_permission(request, obj)
        )

    def has_delete_permission(self, request, obj=None):
        return self.has_change_permission(request, obj)


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    change_list_template = "admin/announcements/announcement/change_list.html"
    ordering = ["-publish_date", "-pk"]
    form = AnnouncementAdminForm
    change_form_template = "admin/announcements/announcement/change_form.html"
    list_display = [
        "title", "post_date", "program_name", "beneficiary_total", "workflow_badge",
    ]
    list_filter = []
    search_fields = ["title", "body", "benefit__name"]
    readonly_fields = [
        "created_by", "updated_at", "workflow_state", "revision_of",
        "revision_number", "published_at", "published_by", "archived_at",
        "archived_by",
    ]
    inlines = [AnnouncementRequirementImageInline]
    fieldsets = [
        ("Announcement", {"fields": [
            "benefit", "post_type", "title", "body", "photo", "publish_date",
        ]}),
        ("Payout details", {"fields": [
            "payout_date", "payout_start_time", "payout_end_time", "amount",
            "venue", "deadline",
        ]}),
        ("Requirements", {"fields": [
            "required_documents", "proxy_requirements", "help_desk_note",
        ]}),
        ("Beneficiary files", {
            "fields": ["list_file", "pdf_file", "show_list_to_seniors"],
            "description": (
                "Upload one private UTF-8 CSV containing a senior_id column. "
                "Every row must be valid, unique, and registered. The optional PDF "
                "must be redacted before it is shown to seniors."
            ),
        }),
        ("Workflow and audit", {"fields": [
            "workflow_state", "revision_number", "revision_of", "created_by",
            "published_at", "published_by", "archived_at", "archived_by",
            "updated_at",
        ]}),
    ]

    class Media:
        css = {"all": ("announcements/admin.css",)}

    @admin.display(description="Date", ordering="publish_date")
    def post_date(self, obj):
        return obj.publish_date

    @admin.display(description="Benefits", ordering="benefit__name")
    def program_name(self, obj):
        return obj.benefit or "General announcement"

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        selected_id = request.GET.get("insight")
        request.GET = request.GET.copy()
        request.GET.pop("insight", None)
        context = {
            **(extra_context or {}),
            **announcement_insights(self.get_queryset(request), selected_id),
        }
        return super().changelist_view(request, extra_context=context)

    def get_urls(self):
        custom = [
            path(
                "validation-report/<str:token>/",
                self.admin_site.admin_view(self.validation_report_view),
                name="announcements_announcement_validation_report",
            ),
            path(
                "<path:object_id>/preview/",
                self.admin_site.admin_view(self.preview_view),
                name="announcements_announcement_preview",
            ),
            path(
                "<path:object_id>/revision/",
                self.admin_site.admin_view(self.revision_view),
                name="announcements_announcement_revision",
            ),
            path(
                "<path:object_id>/archive/",
                self.admin_site.admin_view(self.archive_view),
                name="announcements_announcement_archive",
            ),
        ]
        return custom + super().get_urls()

    def get_form(self, request, obj=None, **kwargs):
        base_form = super().get_form(request, obj, **kwargs)

        class RequestAnnouncementForm(base_form):
            def __init__(self, *args, **form_kwargs):
                form_kwargs["request"] = request
                super().__init__(*args, **form_kwargs)

        return RequestAnnouncementForm

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if obj and obj.workflow_state != Announcement.WorkflowState.DRAFT:
            readonly.extend(
                field.name for field in obj._meta.fields
                if field.name not in {"id"}
            )
        return list(dict.fromkeys(readonly))

    def has_delete_permission(self, request, obj=None):
        return bool(obj and obj.workflow_state == Announcement.WorkflowState.DRAFT
                    and super().has_delete_permission(request, obj))

    @admin.display(description="Revision")
    def revision_label(self, obj):
        return f"v{obj.revision_number}"

    @admin.display(description="Status", ordering="workflow_state")
    def workflow_badge(self, obj):
        return format_html(
            '<span class="padasig-status padasig-status--{}">{}</span>',
            obj.workflow_state,
            obj.get_workflow_state_display(),
        )

    @admin.display(description="Beneficiaries")
    def beneficiary_total(self, obj):
        if obj.workflow_state != Announcement.WorkflowState.PUBLISHED:
            return "—"
        return obj.inclusion_records.count()

    def save_model(self, request, obj, form, change):
        if change:
            current = Announcement.objects.get(pk=obj.pk)
            if current.workflow_state != Announcement.WorkflowState.DRAFT:
                raise PermissionDenied("Published and archived announcements are read-only.")
        else:
            obj.created_by = request.user
            obj.workflow_state = Announcement.WorkflowState.DRAFT
            obj.is_published = False
        super().save_model(request, obj, form, change)
        AnnouncementAuditLog.objects.create(
            announcement=obj,
            actor=request.user,
            action="draft_updated" if change else "draft_created",
            revision_number=obj.revision_number,
            metadata={"changed_fields": sorted(form.changed_data)},
        )

    def response_add(self, request, obj, post_url_continue=None):
        if "_preview" in request.POST:
            return redirect("admin:announcements_announcement_preview", obj.pk)
        return super().response_add(request, obj, post_url_continue)

    def response_change(self, request, obj):
        if "_preview" in request.POST:
            return redirect("admin:announcements_announcement_preview", obj.pk)
        return super().response_change(request, obj)

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        extra_context = dict(extra_context or {})
        obj = self.get_object(request, object_id) if object_id else None
        extra_context.update({
            "workflow_object": obj,
            "preview_url": reverse(
                "admin:announcements_announcement_preview", args=[obj.pk]
            ) if obj else "",
            "revision_url": reverse(
                "admin:announcements_announcement_revision", args=[obj.pk]
            ) if obj else "",
            "archive_url": reverse(
                "admin:announcements_announcement_archive", args=[obj.pk]
            ) if obj else "",
        })
        return super().changeform_view(request, object_id, form_url, extra_context)

    def _ensure_view(self, request, obj):
        if not self.has_view_permission(request, obj):
            raise PermissionDenied

    def preview_view(self, request, object_id):
        announcement = get_object_or_404(Announcement, pk=object_id)
        self._ensure_view(request, announcement)
        summary = publication_summary(announcement)
        report_token = ""
        if summary["validation_error"]:
            report_token = store_validation_report(request, summary["validation_error"])

        if request.method == "POST":
            if request.POST.get("action") != "publish":
                raise Http404
            try:
                announcement = publish_announcement(announcement, request.user)
            except ValidationError as error:
                self.message_user(request, error.messages[0], level=messages.ERROR)
            else:
                self.message_user(
                    request,
                    f'“{announcement.title}” is now published.',
                    level=messages.SUCCESS,
                )
                return redirect("admin:announcements_announcement_change", announcement.pk)
        else:
            AnnouncementAuditLog.objects.create(
                announcement=announcement,
                actor=request.user,
                action="previewed",
                revision_number=announcement.revision_number,
                metadata={
                    "beneficiary_count": summary["beneficiary_count"],
                    "validation_passed": summary["validation_error"] is None,
                },
            )

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Review announcement before publishing",
            "announcement": announcement,
            "summary": summary,
            "report_token": report_token,
            "can_publish": request.user.has_perm("announcements.publish_announcement"),
            "change_url": reverse(
                "admin:announcements_announcement_change", args=[announcement.pk]
            ),
        }
        return TemplateResponse(
            request,
            "admin/announcements/announcement/preview.html",
            context,
        )

    def revision_view(self, request, object_id):
        if request.method != "POST":
            raise Http404
        source = get_object_or_404(Announcement, pk=object_id)
        try:
            revision = create_announcement_revision(source, request.user)
        except ValidationError as error:
            self.message_user(request, error.messages[0], level=messages.ERROR)
            return redirect("admin:announcements_announcement_change", source.pk)
        self.message_user(
            request,
            f"Draft revision v{revision.revision_number} created. The published version remains visible.",
            level=messages.SUCCESS,
        )
        return redirect("admin:announcements_announcement_change", revision.pk)

    def archive_view(self, request, object_id):
        if request.method != "POST":
            raise Http404
        announcement = get_object_or_404(Announcement, pk=object_id)
        try:
            archive_announcement(announcement, request.user)
        except ValidationError as error:
            self.message_user(request, error.messages[0], level=messages.ERROR)
        else:
            self.message_user(request, "Announcement archived.", level=messages.SUCCESS)
        return redirect("admin:announcements_announcement_change", announcement.pk)

    def validation_report_view(self, request, token):
        if not request.user.has_perm("announcements.change_announcement"):
            raise PermissionDenied
        report = request.session.get(REPORT_SESSION_KEY, {}).get(token)
        if report is None:
            raise Http404
        response = HttpResponse(report, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            'attachment; filename="beneficiary-csv-validation-errors.csv"'
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


@admin.register(InclusionRecord)
class InclusionAdmin(ReadOnlyAdmin):
    list_display = ["senior", "announcement", "updated_by", "updated_at"]
    list_filter = ["announcement__benefit"]
    search_fields = ["senior__senior_id", "senior__full_name", "announcement__title"]


@admin.register(AnnouncementRead)
class AnnouncementReadAdmin(ReadOnlyAdmin):
    list_display = ["senior", "announcement", "read_at"]
    search_fields = ["senior__senior_id", "announcement__title"]


@admin.register(AnnouncementAuditLog)
class AnnouncementAuditLogAdmin(ReadOnlyAdmin):
    list_display = ["announcement", "action", "revision_number", "actor", "created_at"]
    list_filter = ["action", "created_at"]
    search_fields = ["announcement__title", "actor__username"]


@admin.register(AnnouncementNotificationDispatch)
class AnnouncementNotificationDispatchAdmin(ReadOnlyAdmin):
    list_display = [
        "announcement", "mode", "status", "recipient_count",
        "provider_batch_id", "recorded_by", "created_at",
    ]
    list_filter = ["mode", "status", "channel", "created_at"]
    search_fields = [
        "announcement__title", "provider_batch_id", "recorded_by__username"
    ]
