from django.contrib import admin
from accounts.admin import ReadOnlyAdmin
from .forms import AnnouncementAdminForm
from .models import Announcement, InclusionRecord, AnnouncementRead
from .services import sync_inclusion_records


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    form = AnnouncementAdminForm
    list_display = ["title", "benefit", "post_type", "publish_date", "payout_date", "is_published"]
    list_filter = ["benefit", "post_type", "is_published"]
    search_fields = ["title", "body"]
    readonly_fields = ["created_by", "updated_at"]
    fieldsets = [
        ("Announcement", {"fields": ["benefit", "post_type", "title", "body", "photo", "publish_date", "is_published"]}),
        ("Payout details", {"fields": ["payout_date", "payout_start_time", "payout_end_time", "amount", "venue", "deadline"]}),
        ("Requirements", {"fields": ["required_documents", "proxy_requirements", "help_desk_note"]}),
        ("Qualified list", {"fields": ["list_file", "pdf_file", "show_list_to_seniors"], "description": "Upload a private UTF-8 CSV with a senior_id column. The optional PDF must be redacted before it is shown to seniors."}),
        ("Audit", {"fields": ["created_by", "updated_at"]}),
    ]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if "list_file" in form.changed_data:
            sync_inclusion_records(obj, getattr(form, "senior_ids", []), request.user)


@admin.register(InclusionRecord)
class InclusionAdmin(ReadOnlyAdmin):
    list_display = ["senior", "announcement", "updated_by", "updated_at"]
    list_filter = ["announcement__benefit"]
    search_fields = ["senior__senior_id", "senior__full_name", "announcement__title"]


@admin.register(AnnouncementRead)
class AnnouncementReadAdmin(ReadOnlyAdmin):
    list_display = ["senior", "announcement", "read_at"]
    search_fields = ["senior__senior_id", "announcement__title"]
