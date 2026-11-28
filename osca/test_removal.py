import importlib

from django.apps import apps
from django.contrib.messages import get_messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.administration import ensure_administrator
from accounts.models import Senior
from announcements.models import (
    Announcement,
    AnnouncementAuditLog,
    AnnouncementNotificationDispatch,
    AnnouncementRead,
    AnnouncementSMSBatch,
    InclusionRecord,
)
from announcements.services import (
    archive_announcement,
    create_announcement_revision,
    record_sms_dispatch,
)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AnnouncementRemovalTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            "removal-admin", password="TestPassword123!", is_staff=True
        )
        self.admin.groups.add(ensure_administrator())
        self.senior = Senior.objects.create(
            user=User.objects.create_user("removal-senior"),
            senior_id="10001",
            full_name="Fictional Senior",
        )
        self.client.force_login(self.admin)

    def post(self, title="Announcement", state=Announcement.WorkflowState.PUBLISHED):
        return Announcement.objects.create(
            title=title,
            body="Official information.",
            publish_date=timezone.localdate(),
            workflow_state=state,
            created_by=self.admin,
        )

    def remove(self, post):
        post.refresh_from_db()
        return self.client.post(
            reverse("osca:announcement_remove", args=[post.pk]),
            {"confirm": "yes", "version": post.updated_at.isoformat()},
        )

    def bulk_remove(self, posts, versions=None):
        for post in posts:
            post.refresh_from_db()
        return self.client.post(
            reverse("osca:announcement_remove_bulk"),
            {
                "confirm": "yes",
                "announcement_id": [str(post.pk) for post in posts],
                "announcement_version": versions or [
                    post.updated_at.isoformat() for post in posts
                ],
            },
        )

    def add_dependencies(self, post):
        InclusionRecord.objects.create(
            announcement=post,
            senior=self.senior,
            updated_by=self.admin,
        )
        AnnouncementRead.objects.create(
            announcement=post,
            senior=self.senior,
        )
        AnnouncementNotificationDispatch.objects.create(
            announcement=post,
            channel=AnnouncementNotificationDispatch.CHANNEL_SMS,
            recorded_by=self.admin,
        )
        AnnouncementSMSBatch.objects.create(
            announcement=post,
            enabled=False,
            created_by=self.admin,
            updated_by=self.admin,
        )
        AnnouncementAuditLog.objects.create(
            announcement=post,
            actor=self.admin,
            action="draft_created",
        )

    def test_all_workflow_states_are_soft_removed_with_dependent_history(self):
        for state in (
            Announcement.WorkflowState.DRAFT,
            Announcement.WorkflowState.PUBLISHED,
            Announcement.WorkflowState.ARCHIVED,
        ):
            with self.subTest(state=state):
                post = self.post(f"{state} post", state)
                self.add_dependencies(post)
                original_audit_ids = set(post.audit_logs.values_list("pk", flat=True))
                batch_id = post.sms_batch.pk

                response = self.remove(post)

                self.assertEqual(
                    [str(message) for message in get_messages(response.wsgi_request)],
                    ["Announcement successfully removed."],
                )
                self.assertRedirects(response, reverse("osca:announcements"))
                post.refresh_from_db()
                self.assertIsNotNone(post.removed_at)
                self.assertEqual(post.removed_by, self.admin)
                self.assertFalse(post.is_published)
                self.assertTrue(post.inclusion_records.exists())
                self.assertTrue(post.read_receipts.exists())
                self.assertTrue(post.notification_dispatches.exists())
                self.assertEqual(post.sms_batch.pk, batch_id)
                self.assertTrue(original_audit_ids.issubset(
                    set(post.audit_logs.values_list("pk", flat=True))
                ))
                self.assertTrue(post.audit_logs.filter(action="removed").exists())
                removal = post.audit_logs.get(action="removed")
                self.assertEqual(removal.actor, self.admin)
                self.assertEqual(removal.metadata["workflow_state"], state)
                self.assertIn("removed_at", removal.metadata)
                self.assertFalse(Announcement.objects.published().filter(pk=post.pk).exists())

    def test_removing_draft_revision_does_not_remove_published_version(self):
        published = self.post("Current public version")
        draft = Announcement.objects.create(
            title="Pending revision",
            body="Draft revision.",
            publish_date=timezone.localdate(),
            workflow_state=Announcement.WorkflowState.DRAFT,
            revision_of=published,
            revision_number=2,
            created_by=self.admin,
        )

        response = self.remove(draft)

        self.assertRedirects(response, reverse("osca:announcements"))
        draft.refresh_from_db()
        published.refresh_from_db()
        self.assertIsNotNone(draft.removed_at)
        self.assertIsNone(published.removed_at)
        self.assertTrue(Announcement.objects.published().filter(pk=published.pk).exists())

    def test_bulk_removal_supports_single_and_multiple_announcements(self):
        single = self.post("Single draft", Announcement.WorkflowState.DRAFT)
        response = self.bulk_remove([single])
        self.assertRedirects(response, reverse("osca:announcements"))
        single.refresh_from_db()
        self.assertIsNotNone(single.removed_at)

        posts = [
            self.post("Published selection", Announcement.WorkflowState.PUBLISHED),
            self.post("Archived selection", Announcement.WorkflowState.ARCHIVED),
        ]
        self.add_dependencies(posts[0])
        response = self.bulk_remove(posts)
        self.assertEqual(
            [str(message) for message in get_messages(response.wsgi_request)],
            ["2 announcements successfully removed."],
        )
        self.assertRedirects(response, reverse("osca:announcements"))
        self.assertEqual(
            Announcement.objects.filter(
                pk__in=[post.pk for post in posts], removed_at__isnull=False
            ).count(),
            2,
        )
        self.assertTrue(posts[0].inclusion_records.exists())

    def test_bulk_removal_rolls_back_every_post_on_version_conflict(self):
        first = self.post("First selection")
        second = self.post("Changed selection")
        first.refresh_from_db()
        second.refresh_from_db()
        stale_versions = [first.updated_at.isoformat(), second.updated_at.isoformat()]
        second.body = "Updated by another administrator."
        second.save()

        response = self.bulk_remove([first, second], versions=stale_versions)

        self.assertRedirects(response, reverse("osca:announcements"))
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNone(first.removed_at)
        self.assertIsNone(second.removed_at)
        self.assertFalse(AnnouncementAuditLog.objects.filter(
            announcement__in=[first, second], action="removed"
        ).exists())

    def test_bulk_removal_rejects_duplicate_or_repeated_submission(self):
        post = self.post("Only once")
        post.refresh_from_db()
        duplicate_response = self.client.post(
            reverse("osca:announcement_remove_bulk"),
            {
                "confirm": "yes",
                "announcement_id": [str(post.pk), str(post.pk)],
                "announcement_version": [
                    post.updated_at.isoformat(), post.updated_at.isoformat()
                ],
            },
        )
        self.assertRedirects(duplicate_response, reverse("osca:announcements"))
        post.refresh_from_db()
        self.assertIsNone(post.removed_at)

        self.bulk_remove([post])
        repeated_response = self.bulk_remove([post])
        self.assertRedirects(repeated_response, reverse("osca:announcements"))
        self.assertEqual(post.audit_logs.filter(action="removed").count(), 1)

    def test_bulk_removal_requires_permission_and_post(self):
        post = self.post("Restricted selection")
        self.assertEqual(
            self.client.get(reverse("osca:announcement_remove_bulk")).status_code,
            405,
        )
        group = ensure_administrator()
        group.permissions.remove(
            *group.permissions.filter(codename="remove_announcement")
        )
        self.admin = get_user_model().objects.get(pk=self.admin.pk)
        self.client.force_login(self.admin)
        self.assertEqual(self.bulk_remove([post]).status_code, 403)
        post.refresh_from_db()
        self.assertIsNone(post.removed_at)

    def test_announcement_list_renders_contextual_bulk_controls(self):
        self.post("Selectable post")

        response = self.client.get(reverse("osca:announcements"))

        self.assertContains(response, "data-bulk-removal")
        self.assertContains(response, "Select announcements to remove")
        self.assertContains(response, "data-select-all")
        self.assertContains(response, "data-announcement-select")
        self.assertContains(response, 'class="bulk-removal-toolbar" aria-hidden="true"')
        self.assertContains(response, "Remove Selected")
        self.assertContains(response, "Actions")

    def test_removal_requires_permission_and_latest_confirmation(self):
        post = self.post()
        self.assertEqual(
            self.client.post(reverse("osca:announcement_remove", args=[post.pk])).status_code,
            409,
        )
        group = ensure_administrator()
        group.permissions.remove(
            *group.permissions.filter(codename="remove_announcement")
        )
        self.admin = get_user_model().objects.get(pk=self.admin.pk)
        self.client.force_login(self.admin)
        self.assertEqual(self.remove(post).status_code, 403)

    def test_removed_posts_leave_list_counts_and_actions(self):
        removed = self.post("Remove me")
        retained = self.post("Keep me")
        self.remove(removed)

        response = self.client.get(reverse("osca:announcements"))

        self.assertContains(response, "Announcement successfully removed.")
        self.assertContains(response, retained.title)
        self.assertNotContains(response, removed.title)
        self.assertEqual(response.context["total_posts"], 1)
        self.assertContains(response, "Actions")
        self.assertContains(response, "View Post")
        self.assertContains(response, "Remove Post")

    def test_removed_post_is_inaccessible_to_seniors_and_documents(self):
        post = self.post("Senior-hidden post")
        post.required_documents = "Senior ID"
        post.photo = "announcement_photos/hidden.jpg"
        post.pdf_file = "beneficiary_pdfs/hidden.pdf"
        post.show_list_to_seniors = True
        post.save()
        self.remove(post)
        self.senior.must_change_password = False
        self.senior.onboarding_completed_at = timezone.now()
        self.senior.consent_accepted_at = timezone.now()
        self.senior.save(update_fields=[
            "must_change_password", "onboarding_completed_at", "consent_accepted_at",
        ])
        self.client.force_login(self.senior.user)
        session = self.client.session
        session["senior_activity"] = timezone.now().timestamp()
        session.save()

        for url in (
            reverse("accounts:portal"),
            reverse("accounts:announcements"),
            reverse("accounts:documents"),
        ):
            self.assertNotContains(self.client.get(url), post.title)
        self.assertEqual(
            self.client.post(
                reverse("accounts:announcement_viewed", args=[post.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("accounts:announcement_photo", args=[post.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("accounts:announcement_list", args=[post.pk])
            ).status_code,
            404,
        )

    def test_remove_endpoint_is_post_only(self):
        post = self.post()
        self.assertEqual(
            self.client.get(reverse("osca:announcement_remove", args=[post.pk])).status_code,
            405,
        )

    def test_removed_post_cannot_be_revised_archived_or_dispatched(self):
        post = self.post()
        self.remove(post)
        post.refresh_from_db()
        for action in (
            create_announcement_revision,
            archive_announcement,
            record_sms_dispatch,
        ):
            with self.subTest(action=action.__name__):
                with self.assertRaises(ValidationError):
                    action(post, self.admin)

    def test_permission_data_migration_updates_existing_administrator_group(self):
        group = ensure_administrator()
        permission = group.permissions.get(
            codename="remove_announcement",
            content_type__app_label="announcements",
        )
        group.permissions.remove(permission)
        migration = importlib.import_module(
            "announcements.migrations.0009_grant_remove_announcement"
        )

        migration.grant_remove_announcement(apps, None)

        self.assertTrue(group.permissions.filter(pk=permission.pk).exists())
