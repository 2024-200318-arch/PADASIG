from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.administration import ensure_administrator
from osca.templatetags.account_ui import sidebar_section


class SidebarNavigationTests(SimpleTestCase):
    def match(self, name, **kwargs):
        return SimpleNamespace(url_name=name, kwargs=kwargs)

    def test_every_sidebar_route_maps_to_exactly_one_section(self):
        cases = {
            "announcements": [
                ("announcements", {}),
                ("announcement_create", {}),
                ("announcement_edit", {"pk": 1}),
                ("announcement_detail", {"pk": 1}),
                ("announcement_publish", {"pk": 1}),
                ("announcement_revision", {"pk": 1}),
                ("announcement_archive", {"pk": 1}),
                ("announcement_remove", {"pk": 1}),
                ("announcement_remove_bulk", {}),
            ],
            "inclusions": [
                ("records", {"kind": "inclusions"}),
                ("record_detail", {"kind": "inclusions", "announcement_id": 1}),
            ],
            "reads": [
                ("records", {"kind": "reads"}),
                ("record_detail", {"kind": "reads", "announcement_id": 1}),
            ],
            "seniors": [
                ("seniors", {}),
                ("senior_create", {}),
                ("senior_detail", {"pk": 1}),
                ("senior_edit", {"pk": 1}),
                ("account_action", {"kind": "senior", "pk": 1, "action": "reset"}),
            ],
            "administrators": [
                ("staff", {}),
                ("staff_create", {}),
                ("account_action", {"kind": "staff", "pk": 1, "action": "reset"}),
            ],
            "activity": [("activity", {})],
            "settings": [("password", {}), ("password_done", {})],
        }

        for expected, routes in cases.items():
            for name, kwargs in routes:
                with self.subTest(name=name, kwargs=kwargs):
                    self.assertEqual(sidebar_section(self.match(name, **kwargs)), expected)

    def test_unknown_and_invalid_record_routes_have_no_active_item(self):
        self.assertIsNone(sidebar_section(None))
        self.assertIsNone(sidebar_section(self.match("login")))
        self.assertIsNone(sidebar_section(self.match("records", kind="unknown")))
        self.assertIsNone(
            sidebar_section(
                self.match("account_action", kind="unknown", pk=1, action="reset")
            )
        )


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SidebarNavigationRenderingTests(TestCase):
    def setUp(self):
        administrator = get_user_model().objects.create_user(
            "navigation_admin", password="NavigationTest123!", is_staff=True
        )
        administrator.groups.add(ensure_administrator())
        self.client.force_login(administrator)

    def test_each_sidebar_destination_renders_one_active_item(self):
        routes = [
            ("osca:announcements", [], "announcements"),
            ("osca:records", ["inclusions"], "inclusions"),
            ("osca:records", ["reads"], "reads"),
            ("osca:seniors", [], "seniors"),
            ("osca:staff", [], "administrators"),
            ("osca:activity", [], "activity"),
            ("osca:password", [], "settings"),
        ]

        for route, args, section in routes:
            with self.subTest(section=section):
                url = reverse(route, args=args)
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                self.assertEqual(html.count('aria-current="page"'), 1)
                self.assertIn(
                    f'class="nav-current" aria-current="page" href="{url}"', html
                )

    def test_legacy_dashboard_url_redirects_to_announcements(self):
        self.assertRedirects(
            self.client.get(reverse("osca:dashboard")),
            reverse("osca:announcements"),
        )

    def test_legacy_administrative_audit_url_redirects_to_activity_logs(self):
        self.assertRedirects(
            self.client.get(reverse("osca:administrative_history")),
            reverse("osca:activity"),
        )

    def test_authenticated_shell_loads_shared_foundation_and_theme_controls(self):
        response = self.client.get(reverse("osca:announcements"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("osca/design-system.css", html)
        self.assertIn("osca/theme-init.js", html)
        self.assertIn("osca/theme.js", html)
        self.assertEqual(html.count("data-theme-toggle"), 1)
        self.assertEqual(html.count("data-language-picker"), 0)
        self.assertNotIn("portal-language-menu", html)
        self.assertIn('class="workspace-topbar"', html)
        self.assertNotIn('class="sidebar-theme-toggle"', html)
        self.assertNotIn("Django Admin", html)
        self.assertNotIn("Management remains available here during the transition.", html)
        self.assertIn('class="sidebar-bottom"', html)
        self.assertEqual(html.count("data-theme-logo"), 1)
        self.assertEqual(html.count('class="sidebar-logo"'), 1)
        self.assertNotIn("sidebar-logo-light", html)
        self.assertNotIn("sidebar-logo-dark", html)
        self.assertIn("osca/images/padasig-logo-light-sidebar.png", html)
        self.assertIn("osca/images/padasig-logo-dark.png", html)
        self.assertNotIn("--poster-top", html)
        self.assertNotIn("--poster-bottom", html)
        self.assertIn(reverse("osca:password"), html)
        self.assertIn(reverse("osca:logout"), html)
        self.assertIn('data-logout-dialog', html)

    def test_administrator_sidebar_label_can_wrap_inside_navigation_item(self):
        response = self.client.get(reverse("osca:staff"))
        self.assertContains(
            response,
            '<span class="nav-label">Administrator Accounts</span>',
            html=True,
        )

    def test_legacy_admin_remains_restricted_recovery_access(self):
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        unauthorized = get_user_model().objects.create_user(
            "ordinary_staff", password="NavigationTest123!", is_staff=True
        )
        self.client.force_login(unauthorized)
        response = self.client.get(reverse("admin:index"))
        self.assertNotEqual(response.status_code, 200)

    def test_login_reuses_shared_foundation_and_theme_control(self):
        self.client.logout()
        response = self.client.get(reverse("osca:login"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("osca/design-system.css", html)
        self.assertIn("osca/theme-init.js", html)
        self.assertIn("osca/theme.js", html)
        self.assertEqual(html.count("data-theme-toggle"), 1)
