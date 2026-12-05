from accounts.administration import ensure_administrator
from datetime import time
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Senior
from benefits.models import Benefit
from .models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementRead,
    AnnouncementNotificationDispatch,
    InclusionRecord,
)
from .roles import ensure_osca_groups
from .services import (
    BeneficiaryCSVValidationError,
    archive_announcement,
    create_announcement_revision,
    publish_announcement,
    record_sms_dispatch,
    validate_beneficiary_csv,
)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AdministrativeWorkflowTests(TestCase):
    def setUp(self):
        self.media = TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.media.name)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)
        self.addCleanup(self.media.cleanup)

        self.editor = get_user_model().objects.create_user(
            username="osca_editor", password="EditorPass123!", is_staff=True
        )
        self.publisher = get_user_model().objects.create_user(
            username="osca_publisher", password="PublisherPass123!", is_staff=True
        )
        for user in (self.editor, self.publisher):
            user.user_permissions.add(*Permission.objects.filter(
                content_type__app_label="announcements",
                codename__in={
                    "add_announcement", "change_announcement", "view_announcement",
                    "create_announcement_revision",
                },
            ))
        self.publisher.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="announcements",
            codename__in={
                "publish_announcement", "archive_announcement",
                "send_announcement_sms",
            },
        ))

        self.benefit = Benefit.objects.create(name="Administrative Demo Benefit")
        for index in range(1, 3):
            user = get_user_model().objects.create_user(username=f"senior_{index}")
            Senior.objects.create(
                user=user, senior_id=f"1000{index}", full_name=f"Demo Senior {index}"
            )

    def csv(self, content=b"senior_id\n10001\n10002\n"):
        return SimpleUploadedFile("beneficiaries.csv", content, content_type="text/csv")

    def draft(self, title="Payout announcement"):
        return Announcement.objects.create(
            benefit=self.benefit,
            title=title,
            body="Official OSCA announcement details.",
            publish_date=timezone.localdate(),
            payout_date=timezone.localdate(),
            payout_start_time=time(9),
            payout_end_time=time(12),
            venue="OSCA Service Center",
            required_documents="Senior Citizen ID",
            proxy_requirements="Authorization letter",
            list_file=self.csv(),
            created_by=self.editor,
        )

    def test_csv_rejects_duplicate_missing_invalid_and_unregistered_rows(self):
        upload = self.csv(
            b"senior_id\n10001\n10001\n\n12A45\n99999\n"
        )
        with self.assertRaises(BeneficiaryCSVValidationError) as raised:
            validate_beneficiary_csv(upload)
        report = raised.exception.as_csv()
        self.assertIn("Duplicate Senior ID", report)
        self.assertIn("Senior ID is missing", report)
        self.assertIn("exactly five digits", report)
        self.assertIn("not registered", report)

    def test_editor_cannot_publish_but_publisher_can_publish_atomically(self):
        draft = self.draft()
        with self.assertRaises(PermissionDenied):
            publish_announcement(draft, self.editor)
        published = publish_announcement(draft, self.publisher)
        self.assertEqual(published.workflow_state, Announcement.WorkflowState.PUBLISHED)
        self.assertTrue(published.is_published)
        self.assertEqual(
            InclusionRecord.objects.filter(announcement=published).count(), 2
        )
        self.assertTrue(AnnouncementAuditLog.objects.filter(
            announcement=published, action="published"
        ).exists())
        with self.assertRaisesMessage(ValidationError, "Only a draft"):
            publish_announcement(published, self.publisher)

    def test_revision_keeps_published_version_visible_until_replacement(self):
        original = publish_announcement(self.draft("Original title"), self.publisher)
        revision = create_announcement_revision(original, self.editor)
        revision.title = "Reviewed replacement title"
        revision.save()
        original.refresh_from_db()
        self.assertEqual(original.workflow_state, Announcement.WorkflowState.PUBLISHED)
        self.assertEqual(revision.workflow_state, Announcement.WorkflowState.DRAFT)
        self.assertQuerySetEqual(
            Announcement.objects.published().values_list("title", flat=True),
            ["Original title"],
        )
        replacement = publish_announcement(revision, self.publisher)
        original.refresh_from_db()
        self.assertEqual(original.workflow_state, Announcement.WorkflowState.ARCHIVED)
        self.assertEqual(replacement.workflow_state, Announcement.WorkflowState.PUBLISHED)
        self.assertQuerySetEqual(
            Announcement.objects.published().values_list("title", flat=True),
            ["Reviewed replacement title"],
        )

    def test_archive_preserves_history_but_removes_current_visibility(self):
        published = publish_announcement(self.draft(), self.publisher)
        archive_announcement(published, self.publisher)
        published.refresh_from_db()
        self.assertEqual(published.workflow_state, Announcement.WorkflowState.ARCHIVED)
        self.assertFalse(Announcement.objects.published().filter(pk=published.pk).exists())
        self.assertTrue(Announcement.objects.filter(pk=published.pk).exists())

    def test_sms_dispatch_can_only_be_recorded_once(self):
        published = publish_announcement(self.draft(), self.publisher)
        record_sms_dispatch(published, self.publisher)
        with self.assertRaisesMessage(ValidationError, "already been recorded"):
            record_sms_dispatch(published, self.publisher)
        self.assertEqual(
            AnnouncementNotificationDispatch.objects.filter(
                announcement=published, channel="sms"
            ).count(), 1
        )

    def test_preview_page_summarizes_publishable_record(self):
        self.publisher.groups.add(ensure_administrator())
        draft = self.draft()
        self.client.force_login(self.publisher)
        response = self.client.get(reverse(
            "admin:announcements_announcement_preview", args=[draft.pk]
        ))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Review before publishing")
        self.assertContains(response, "2 registered seniors matched")
        self.assertContains(response, "Senior Citizen ID")
        self.assertContains(response, "Publish announcement")
        self.assertNotContains(response, "10001")
        self.assertTrue(AnnouncementAuditLog.objects.filter(
            announcement=draft, action="previewed"
        ).exists())

    def test_invalid_admin_upload_offers_private_downloadable_report(self):
        self.publisher.groups.add(ensure_administrator())
        self.client.force_login(self.publisher)
        response = self.client.post(
            reverse("admin:announcements_announcement_add"),
            {
                "benefit": self.benefit.pk,
                "post_type": "main",
                "title": "Invalid list draft",
                "body": "Review required.",
                "publish_date": timezone.localdate().isoformat(),
                "list_file": self.csv(b"senior_id\n10001\n10001\n99999\n"),
                "_save": "Save",
            },
        )
        self.assertEqual(response.status_code, 200)
        form = response.context["adminform"].form
        self.assertTrue(form.validation_report_token)
        self.assertContains(response, "Download validation error report")
        report = self.client.get(reverse(
            "admin:announcements_announcement_validation_report",
            args=[form.validation_report_token],
        ))
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(b"Duplicate Senior ID", report.content)
        self.assertFalse(Announcement.objects.filter(title="Invalid list draft").exists())

    def test_approved_groups_are_idempotent_and_server_permissions_differ(self):
        editor, publisher, administrator = ensure_osca_groups()
        ensure_osca_groups()
        self.assertTrue(editor.permissions.filter(codename="change_announcement").exists())
        self.assertFalse(editor.permissions.filter(codename="publish_announcement").exists())
        self.assertTrue(publisher.permissions.filter(codename="publish_announcement").exists())
        self.assertGreater(administrator.permissions.count(), publisher.permissions.count())

    def test_admin_navigation_has_only_approved_pages_in_exact_order(self):
        administrator = get_user_model().objects.create_superuser(
            username="system_admin", password="AdministratorPass123!"
        )
        self.client.force_login(administrator)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "admin/padasig_index.html")
        self.assertEqual(
            [app["app_label"] for app in response.context["app_list"]],
            ["announcements", "accounts"],
        )
        self.assertEqual(
            [model["object_name"] for model in response.context["app_list"][0]["models"]],
            ["Announcement", "InclusionRecord", "AnnouncementRead"],
        )
        self.assertEqual(
            [model["object_name"] for model in response.context["app_list"][1]["models"]],
            ["Senior", "ChangeLog"],
        )
        self.assertEqual(response.context["available_apps"], response.context["app_list"])

    def test_hidden_admin_models_keep_authorized_direct_access(self):
        administrator = get_user_model().objects.create_superuser(
            username="direct_access_admin", password="AdministratorPass123!"
        )
        self.client.force_login(administrator)
        response = self.client.get(reverse(
            "admin:announcements_announcementauditlog_changelist"
        ))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("admin:auth_group_changelist"))
        self.assertEqual(response.status_code, 200)


    def test_workspace_analytics_selection_and_search(self):
        self.editor.groups.add(ensure_administrator())
        post = publish_announcement(self.draft(), self.publisher)
        AnnouncementRead.objects.create(announcement=post, senior=Senior.objects.first())
        draft = self.draft("Unpublished revision")
        self.client.force_login(self.editor)
        url = reverse("admin:announcements_announcement_changelist")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_post"], post)
        self.assertEqual(response.context["total_posts"], 2)
        self.assertEqual(response.context["registered_seniors"], 2)
        metrics = response.context["insight_metrics"]
        self.assertEqual(metrics[0]["percent"], 50)
        self.assertEqual(metrics[1]["percent"], 100)
        self.assertIsNone(metrics[2]["value"])
        response = self.client.get(url, {"insight": draft.pk, "q": "Unpublished", "o": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_post"], draft)
        self.assertEqual(response.context["cl"].result_count, 1)
        self.assertEqual(response.context["insight_metrics"][1]["value"], 0)

    def test_workspace_empty_database_and_permissions(self):
        self.editor.groups.add(ensure_administrator())
        Senior.objects.all().delete()
        self.client.force_login(self.editor)
        url = reverse("admin:announcements_announcement_changelist")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["selected_post"])
        self.assertEqual(response.context["insight_metrics"][0]["percent"], 0)
        staff = get_user_model().objects.create_user(username="no_permissions", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 302)
