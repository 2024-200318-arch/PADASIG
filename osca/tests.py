from accounts.administration import ensure_administrator
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.staticfiles import finders
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pathlib import Path
from accounts.models import Senior
from announcements.models import Announcement, AnnouncementRead, InclusionRecord
from announcements.roles import ensure_osca_groups


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class OSCAFoundationTests(TestCase):
    def setUp(self):
        self.roles = ensure_osca_groups()
        self.editor = self.staff("editor", self.roles[0])
        self.publisher = self.staff("publisher", self.roles[1])
        self.administrator = self.staff("administrator", self.roles[2])
        self.superuser = get_user_model().objects.create_superuser("root", password="TestSecret123!")
        self.senior_user = get_user_model().objects.create_user("senior", password="TestSecret123!")
        self.senior = Senior.objects.create(user=self.senior_user, senior_id="12345", full_name="Test Senior")
        self.administrator_group = ensure_administrator()
        self.publisher.groups.set([self.administrator_group])
        self.administrator.groups.set([self.administrator_group])
        self.login_url = reverse("osca:login")
        self.dashboard_url = reverse("osca:announcements")

    def staff(self, username, group=None):
        user = get_user_model().objects.create_user(username, password="TestSecret123!", is_staff=True)
        if group:
            user.groups.add(group)
        return user

    def post(self, title="Published information", **kwargs):
        values = {"title": title, "body": "Test public content", "publish_date": timezone.localdate(), "created_by": self.editor, "is_published": True}
        values.update(kwargs)
        return Announcement.objects.create(**values)

    def test_all_approved_roles_and_superuser_can_log_in(self):
        for user in (self.publisher, self.administrator, self.superuser):
            with self.subTest(user=user.username):
                client = Client()
                response = client.post(self.login_url, {"username": user.username, "password": "TestSecret123!"})
                self.assertRedirects(response, self.dashboard_url)
                self.assertEqual(client.session["_auth_user_id"], str(user.pk))

    def test_successful_login_loader_is_consumed_by_first_admin_page_only(self):
        response = self.client.post(
            self.login_url,
            {"username": self.publisher.username, "password": "TestSecret123!"},
        )
        self.assertRedirects(response, self.dashboard_url, fetch_redirect_response=False)
        self.assertTrue(self.client.session["osca_login_loading_pending"])

        first_page = self.client.get(self.dashboard_url)
        self.assertContains(first_page, 'data-admin-login-loader')
        self.assertContains(first_page, 'aria-label="Opening the PADASIG OSCA Admin Portal"')
        self.assertNotIn("osca_login_loading_pending", self.client.session)

        self.assertNotContains(self.client.get(self.dashboard_url), 'data-admin-login-loader')
        self.assertNotContains(self.client.get(reverse("osca:staff")), 'data-admin-login-loader')

    def test_failed_login_never_schedules_admin_loader(self):
        response = self.client.post(
            self.login_url,
            {"username": self.publisher.username, "password": "wrong"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("osca_login_loading_pending", self.client.session)
        self.assertNotContains(response, 'data-admin-login-loader')

    def test_login_loader_waits_for_fill_hold_and_destination_readiness(self):
        script = Path(finders.find("osca/portal.js")).read_text(encoding="utf-8")
        styles = Path(finders.find("osca/portal.css")).read_text(encoding="utf-8")

        self.assertIn("!destinationReady || !holdComplete", script)
        self.assertIn("logoFill.addEventListener('animationend'", script)
        self.assertIn("}, 150);", script)
        self.assertNotIn("setTimeout(dismiss, 2000)", script)
        self.assertIn("animation:admin-logo-fill 1000ms linear both", styles)
        self.assertIn("transition:opacity 200ms", styles)

    def test_wrong_credentials_and_unapproved_staff_are_denied(self):
        unassigned = self.staff("unassigned")
        for username, password in (("editor", "wrong"), ("unknown", "wrong"), (unassigned.username, "TestSecret123!"), ("senior", "TestSecret123!"), ("editor", "TestSecret123!")):
            client = Client()
            response = client.post(self.login_url, {"username": username, "password": password})
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Unable to sign in")
            self.assertNotIn("_auth_user_id", client.session)

    def test_inactive_and_nonstaff_role_members_are_denied(self):
        self.editor.is_active = False
        self.editor.save()
        self.publisher.is_staff = False
        self.publisher.save()
        for user in (self.editor, self.publisher):
            response = self.client.post(self.login_url, {"username": user.username, "password": "TestSecret123!"})
            self.assertContains(response, "Unable to sign in")
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_anonymous_redirect_and_authenticated_senior_forbidden(self):
        response = self.client.get(self.dashboard_url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(self.login_url))
        self.client.force_login(self.senior_user)
        self.assertEqual(self.client.get(self.dashboard_url).status_code, 403)
        self.assertEqual(self.client.get(reverse("osca:password")).status_code, 403)

    def test_role_removal_takes_effect_on_next_request(self):
        self.client.force_login(self.publisher)
        self.assertEqual(self.client.get(self.dashboard_url).status_code, 200)
        self.publisher.groups.clear()
        self.assertEqual(self.client.get(self.dashboard_url).status_code, 403)

    def test_csrf_and_post_only_logout_and_read_only_dashboard(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(self.login_url, {"username": "publisher", "password": "TestSecret123!"}).status_code, 403)
        client.force_login(self.publisher)
        self.assertEqual(client.post(reverse("osca:logout")).status_code, 403)
        self.assertEqual(client.get(reverse("osca:logout")).status_code, 405)
        self.client.force_login(self.publisher)
        self.assertEqual(self.client.post(self.dashboard_url).status_code, 405)
        self.assertRedirects(self.client.post(reverse("osca:logout")), self.login_url)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_shared_sidebar_logout_requires_modal_confirmation(self):
        self.client.force_login(self.publisher)
        response = self.client.get(self.dashboard_url)
        self.assertContains(response, 'id="sidebar-logout-form"')
        self.assertContains(response, 'type="button" data-logout-open')
        self.assertContains(response, 'id="logout-confirmation"')
        self.assertContains(response, 'data-logout-cancel')
        self.assertContains(
            response,
            'type="submit" form="sidebar-logout-form">Log out</button>',
        )
        self.assertContains(response, 'Are you sure you want to log out of the PADASIG admin portal?')

    def test_login_throttle_blocks_correct_password_after_repeated_failures(self):
        for _ in range(5):
            self.client.post(self.login_url, {"username": "publisher", "password": "wrong"})
        response = self.client.post(self.login_url, {"username": "publisher", "password": "TestSecret123!"})
        self.assertContains(response, "Unable to sign in")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_next_url_cannot_redirect_staff_outside_portal(self):
        response = self.client.post(self.login_url + "?next=https://example.org/", {"username": "publisher", "password": "TestSecret123!"})
        self.assertRedirects(response, self.dashboard_url)

    def test_admin_is_accessible_to_consolidated_administrators(self):
        for user in (self.publisher, self.administrator):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("admin:announcements_announcement_changelist")).status_code, 200)
        self.client.force_login(self.publisher)
        self.assertFalse(self.editor.has_perm("announcements.publish_announcement"))
        self.assertTrue(self.publisher.has_perm("announcements.publish_announcement"))

    def test_actual_dashboard_values_selection_search_and_sort(self):
        older = self.post("Older post", publish_date=timezone.localdate() - timedelta(days=1))
        latest = self.post("Newest post")
        self.post("Draft post", is_published=False)
        AnnouncementRead.objects.create(announcement=latest, senior=self.senior)
        InclusionRecord.objects.create(announcement=latest, senior=self.senior, updated_by=self.administrator)
        self.client.force_login(self.administrator)
        response = self.client.get(self.dashboard_url)
        self.assertEqual(response.context["selected_post"], latest)
        self.assertEqual(response.context["total_posts"], 3)
        self.assertEqual(response.context["registered_seniors"], 1)
        self.assertEqual(response.context["insight_metrics"][0]["percent"], 100)
        self.assertEqual(response.context["insight_metrics"][1]["percent"], 100)
        self.assertIsNone(response.context["insight_metrics"][2]["value"])
        response = self.client.get(self.dashboard_url, {"q": "Older", "sort": "oldest", "insight": older.pk})
        self.assertEqual(response.context["selected_post"], older)
        self.assertEqual(list(response.context["page_obj"]), [older])
        self.assertEqual(response.context["insight_metrics"][0]["value"], 0)
        self.assertIn("no-store", response["Cache-Control"])

    def test_dashboard_status_filters_and_redesigned_controls(self):
        published = self.post("Published dashboard post")
        draft = self.post("Draft dashboard post", is_published=False)
        archived = self.post(
            "Archived dashboard post",
            is_published=False,
            workflow_state=Announcement.WorkflowState.ARCHIVED,
        )
        self.client.force_login(self.administrator)

        response = self.client.get(self.dashboard_url, {"status": "draft"})

        self.assertEqual(list(response.context["page_obj"]), [draft])
        self.assertEqual(response.context["published_count"], 1)
        self.assertEqual(response.context["draft_count"], 1)
        self.assertEqual(response.context["archived_count"], 1)
        self.assertContains(response, "New announcement")
        self.assertContains(response, 'data-auto-submit')
        self.assertContains(response, "Not tracked yet")
        self.assertContains(response, 'class="dashboard-layout"')
        self.assertContains(response, 'class="panel dashboard-kpi"', count=2)
        self.assertNotContains(response, "Read by seniors")
        self.assertNotContains(response, "Update insights")
        self.assertNotContains(response, ">Benefits</th>")

        response = self.client.get(self.dashboard_url, {"status": "unsupported"})
        self.assertEqual(response.context["status_filter"], "all")
        self.assertCountEqual(list(response.context["page_obj"]), [published, draft, archived])

    def test_insights_card_reuses_selected_poster_and_renders_static_activity_rings(self):
        post = self.post("Poster-backed insight", photo="announcement_photos/2026/11/poster.png")
        AnnouncementRead.objects.create(announcement=post, senior=self.senior)
        InclusionRecord.objects.create(announcement=post, senior=self.senior, updated_by=self.administrator)
        self.client.force_login(self.administrator)

        response = self.client.get(self.dashboard_url, {"insight": post.pk})

        self.assertContains(response, reverse("osca:announcement_file", args=[post.pk, "photo"]))
        self.assertContains(response, 'class="insight-rings"')
        self.assertContains(response, 'pathLength="100"', count=6)
        self.assertContains(response, 'activity-ring-progress--reads')
        self.assertContains(response, 'activity-ring-progress--inclusion')
        self.assertContains(response, 'class="activity-ring-no-data"')
        self.assertContains(response, 'data-insight-endpoint="{}"'.format(
            reverse("osca:announcement_insights")
        ))
        self.assertContains(response, 'data-insight-ring="reads"')
        self.assertContains(response, 'data-insight-percent="reads"')
        self.assertContains(response, 'Poster for Poster-backed insight')
        self.assertContains(response, 'viewBox="0 0 144 144"')
        self.assertContains(response, 'class="insight-picker-control"')
        self.assertContains(response, 'class="insight-meta"')
        self.assertContains(response, "Announcement reads")
        self.assertContains(response, "Inclusion status")
        self.assertContains(response, "SMS dispatch")
        self.assertNotContains(response, '<progress')

    def test_zero_percent_insight_has_no_round_capped_progress_dot(self):
        post = self.post("Zero progress")
        self.client.force_login(self.administrator)

        response = self.client.get(self.dashboard_url, {"insight": post.pk})

        self.assertNotContains(response, 'activity-ring-progress--reads')
        self.assertNotContains(response, 'activity-ring-progress--inclusion')
        self.assertContains(response, 'class="activity-ring-no-data"')

    def test_insights_fragment_returns_selected_live_data_and_enforces_permission(self):
        selected = self.post("Async insights selection")
        AnnouncementRead.objects.create(announcement=selected, senior=self.senior)
        InclusionRecord.objects.create(
            announcement=selected,
            senior=self.senior,
            updated_by=self.administrator,
        )
        endpoint = reverse("osca:announcement_insights")
        self.client.force_login(self.administrator)

        response = self.client.get(
            endpoint,
            {"insight": selected.pk},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["selected_id"], selected.pk)
        self.assertEqual(payload["selected_label"], "Async insights selection · Published")
        self.assertIn('data-selected-id="{}"'.format(selected.pk), payload["html"])
        self.assertIn('data-percent="100.0"', payload["html"])
        self.assertIn("no-store", response["Cache-Control"])

        view_permission = Permission.objects.get(
            content_type__app_label="announcements",
            codename="view_announcement",
        )
        self.administrator_group.permissions.remove(view_permission)
        self.client.force_login(self.publisher)
        denied = self.client.get(endpoint, {"insight": selected.pk})
        self.assertEqual(denied.status_code, 403)

    def test_empty_results_and_zero_denominators(self):
        self.senior.delete()
        self.client.force_login(self.administrator)
        response = self.client.get(self.dashboard_url, {"insight": "9" * 100, "sort": "bad", "page": "bad"})
        self.assertContains(response, "No announcements yet")
        self.assertEqual(response.context["insight_metrics"][0]["percent"], 0)
        self.assertIsNone(response.context["selected_post"])
        self.post()
        self.assertContains(self.client.get(self.dashboard_url, {"q": "missing"}), "No announcements match")

    def test_model_permissions_control_data_and_actions(self):
        self.post("Restricted title")
        self.client.force_login(self.publisher)
        response = self.client.get(self.dashboard_url)
        self.administrator_group.permissions.clear()
        response = self.client.get(self.dashboard_url)
        self.assertNotContains(response, "Restricted title")
        self.assertNotContains(response, "Create Post")
        self.assertIsNone(response.context["registered_seniors"])

    def test_password_change_preserves_staff_session_and_uses_existing_account(self):
        self.client.force_login(self.publisher)
        response = self.client.post(reverse("osca:password"), {"old_password": "TestSecret123!", "new_password1": "ChangedSecret456!", "new_password2": "ChangedSecret456!"})
        self.assertRedirects(response, reverse("osca:password_done"))
        self.publisher.refresh_from_db()
        self.assertTrue(self.publisher.check_password("ChangedSecret456!"))
        self.assertEqual(self.client.get(self.dashboard_url).status_code, 200)

    def test_separate_login_pages_still_render(self):
        response = self.client.get(self.login_url)
        self.assertContains(response, 'name="username"')
        self.assertNotContains(response, 'name="senior_id"')
        self.assertContains(response, 'class="staff-auth-card"')
        self.assertContains(response, 'data-theme-toggle')
        self.assertNotContains(response, 'data-language-trigger')
        self.assertNotContains(response, 'data-language-option="fil"')
        self.assertContains(response, 'osca/login.css')
        self.assertContains(response, 'osca/login.js')
        self.assertNotContains(response, 'value="PADASIG"')
        self.assertNotContains(response, 'Make announcements')
        self.assertNotContains(response, 'riverfront.png')
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, 'name="senior_id"')

    def test_announcement_list_keeps_labeled_card_fields_and_named_actions(self):
        post = self.post("A long announcement title that must wrap without hiding its row actions")
        self.client.force_login(self.publisher)
        response = self.client.get(self.dashboard_url)
        self.assertContains(response, 'class="dashboard-table-region"')
        self.assertNotContains(response, 'scroll horizontally on small screens')
        self.assertContains(response, 'data-label="Date"')
        self.assertContains(response, 'data-label="Beneficiaries"')
        self.assertContains(response, 'data-label="Status"')
        self.assertContains(response, f'aria-label="Actions for {post.title}"')
