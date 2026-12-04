from datetime import timedelta
from django.contrib.auth import authenticate, get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from .models import ChangeLog, LoginThrottle, Senior


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PortalTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="senior_internal", password="TemporaryPass123!")
        self.senior = Senior.objects.create(user=self.user, senior_id="00001", full_name="Lourdes M. Santos", onboarding_completed_at=None)

    def sign_in(self, client=None, **kwargs):
        return (client or self.client).post("/login/", {"senior_id": "00001", "password": "TemporaryPass123!"}, **kwargs)

    def complete_setup(self):
        self.sign_in()
        self.client.post("/setup/password/", {"new_password1": "DifferentSecure456!", "new_password2": "DifferentSecure456!"})
        self.client.post("/setup/profile/", {"address_details": "Demo address", "skip_photo": "1"})
        return self.client.post("/setup/privacy/", {"consent_agreed": "1"})

    def test_public_login_and_help(self):
        response = self.client.get("/login/")
        self.assertContains(response, 'inputmode="numeric"')
        self.assertContains(response, 'maxlength="5"')
        self.assertNotContains(response, "OSCA Help Desk")
        self.assertEqual(response["Cache-Control"], "no-store, private")
        help_page = self.client.get("/help/password/")
        self.assertContains(help_page, "OSCA Help Desk")
        self.assertContains(help_page, "8-6431-1111 loc. 1152")
        self.assertContains(help_page, 'href="tel:+6386431111,1152"')

    def test_login_ui_defaults_to_english_with_empty_inputs(self):
        response = self.client.get("/login/")
        self.assertNotContains(response, "MALIGAYANG PAGDATING")
        self.assertContains(response, "Senior sign in")
        self.assertContains(response, "Log in")
        self.assertNotContains(response, 'value="10001"')
        self.assertNotContains(response, 'value="ChangeMe123!"')
        self.assertNotContains(response, 'class="language-picker"')
        self.assertNotContains(response, 'data-login-size')
        self.assertContains(response, 'osca/images/padasig-logo-light.png')
        self.assertContains(response, 'osca/images/padasig-logo-dark.png')
        self.assertContains(response, 'class="senior-auth-logo"', count=1)
        self.assertContains(response, 'accounts/senior-auth.css')
        self.assertNotContains(response, ">DEMO<")
        self.assertNotContains(response, "temporary development notice")
        self.assertNotContains(response, "Use fictional data only")
        self.assertNotContains(response, "First time? Use the account provided by OSCA.")
        self.assertContains(response, 'id="login-privacy"')

    def test_error_ui_marks_both_fields_without_revealing_account(self):
        response = self.client.post("/login/", {"senior_id": "99999", "password": "wrong"})
        self.assertContains(response, "Incorrect Senior ID or password. Please try again.")
        self.assertNotContains(response, "login-loading")
        self.assertNotIn("login_loading_pending", self.client.session)
        self.assertNotContains(response, "Mali ang Senior ID o password. Subukan muli.")
        self.assertContains(response, 'aria-invalid="true"', count=2)
        self.assertNotContains(response, 'value="99999"')

    def test_unknown_wrong_inactive_and_internal_username_get_same_error(self):
        for senior_id, password in [("99999", "wrong"), ("00001", "wrong"), ("senior_internal", "TemporaryPass123!")]:
            response = self.client.post("/login/", {"senior_id": senior_id, "password": password})
            self.assertContains(response, "Incorrect Senior ID or password. Please try again.")
        self.user.is_active = False
        self.user.save()
        self.assertContains(self.sign_in(), "Incorrect Senior ID or password. Please try again.")

    def test_password_then_profile_then_privacy_then_portal_gates(self):
        for path in ["/portal/", "/setup/password/", "/setup/profile/", "/setup/privacy/"]:
            self.assertRedirects(self.client.get(path), "/login/")
        self.assertRedirects(self.sign_in(), "/setup/password/")
        password_page = self.client.get("/setup/password/")
        self.assertContains(password_page, 'class="onboarding-stepper"')
        self.assertContains(password_page, 'aria-current="step"')
        self.assertContains(password_page, "Change Password")
        self.assertRedirects(self.client.get("/portal/"), "/setup/password/")
        self.assertRedirects(self.client.post("/setup/privacy/"), "/setup/password/")
        response = self.client.post("/setup/password/", {"new_password1": "DifferentSecure456!", "new_password2": "DifferentSecure456!"})
        self.assertRedirects(response, "/setup/profile/")
        profile_setup = self.client.get("/setup/profile/")
        self.assertContains(profile_setup, 'class="is-complete"')
        self.assertContains(profile_setup, "Complete Profile")
        self.assertContains(profile_setup, "Pending")
        self.assertIsNone(authenticate(senior_id="00001", password="TemporaryPass123!"))
        self.assertIsNotNone(authenticate(senior_id="00001", password="DifferentSecure456!"))
        self.assertRedirects(self.client.get("/portal/"), "/setup/profile/")
        self.senior.refresh_from_db()
        self.assertFalse(self.senior.must_change_password)
        self.assertIsNone(self.senior.onboarding_completed_at)
        self.assertIsNone(self.senior.consent_accepted_at)
        self.assertEqual(self.client.post("/setup/profile/", {"address_details": "", "skip_photo": "1"}).status_code, 200)
        self.assertRedirects(self.client.post("/setup/profile/", {"address_details": "Demo address", "skip_photo": "1"}), "/setup/privacy/")
        self.senior.refresh_from_db()
        self.assertIsNotNone(self.senior.onboarding_completed_at)
        self.assertEqual(self.senior.address_details, "Demo address")
        self.client.get("/setup/privacy/")
        self.senior.refresh_from_db()
        self.assertIsNone(self.senior.consent_accepted_at)
        privacy_page = self.client.get("/setup/privacy/")
        self.assertContains(privacy_page, 'name="consent_agreed"')
        self.assertContains(privacy_page, 'data-privacy-submit disabled')
        self.assertNotContains(privacy_page, 'class="onboarding-stepper"')
        rejected = self.client.post("/setup/privacy/")
        self.assertContains(rejected, "Select the agreement checkbox before continuing.")
        self.senior.refresh_from_db()
        self.assertIsNone(self.senior.consent_accepted_at)
        self.assertEqual(ChangeLog.objects.filter(action="privacy_notice_accepted").count(), 0)
        self.assertRedirects(self.client.post("/setup/privacy/", {"consent_agreed": "1"}), "/login/loading/", fetch_redirect_response=False)
        self.assertContains(self.client.get("/login/loading/"), 'aria-label="Binubuksan ang PADASIG Portal"')
        self.assertRedirects(self.client.get("/login/loading/"), "/portal/")
        self.senior.refresh_from_db()
        accepted = self.senior.consent_accepted_at
        self.client.post("/setup/privacy/", {"consent_agreed": "1"})
        self.senior.refresh_from_db()
        self.assertEqual(accepted, self.senior.consent_accepted_at)
        self.assertEqual(ChangeLog.objects.filter(action="privacy_notice_accepted").count(), 1)
        self.assertNotIn("DifferentSecure456!", str(list(ChangeLog.objects.values())))

    def test_password_validation_and_same_password(self):
        self.sign_in()
        for first, second in [("short", "short"), ("DifferentSecure456!", "Mismatch456!"), ("TemporaryPass123!", "TemporaryPass123!"), ("12345678", "12345678")]:
            response = self.client.post("/setup/password/", {"new_password1": first, "new_password2": second})
            self.assertEqual(response.status_code, 200)
            self.senior.refresh_from_db()
            self.assertTrue(self.senior.must_change_password)

    def test_csrf_on_login_password_consent_logout_language_and_touch(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.sign_in(client).status_code, 403)
        client.get("/login/")
        token = client.cookies["csrftoken"].value
        self.assertEqual(self.sign_in(client, HTTP_X_CSRFTOKEN=token).status_code, 302)
        for path in ["/setup/password/", "/setup/profile/", "/setup/privacy/", "/portal/profile/photo/", "/logout/", "/language/", "/portal/text-size/", "/session/touch/"]:
            self.assertEqual(client.post(path).status_code, 403, path)

    def test_lockout_after_five_failures_even_with_correct_password(self):
        for unused in range(5):
            self.client.post("/login/", {"senior_id": "00001", "password": "wrong"})
        self.assertContains(self.sign_in(), "Incorrect Senior ID or password. Please try again.")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(LoginThrottle.objects.filter(failures=5).count(), 2)
        LoginThrottle.objects.update(window_started_at=timezone.now() - timedelta(minutes=16), locked_until=timezone.now() - timedelta(seconds=1))
        self.assertRedirects(self.sign_in(), "/setup/password/")

    def test_ip_limit_also_blocks_rotating_ids(self):
        for senior_id in ["99991", "99992", "99993", "99994", "99995"]:
            self.client.post("/login/", {"senior_id": senior_id, "password": "wrong"})
        self.assertContains(self.sign_in(), "Incorrect Senior ID or password. Please try again.")
        self.assertRedirects(self.sign_in(REMOTE_ADDR="192.0.2.20"), "/setup/password/")

    def test_language_toggle_and_safe_destination(self):
        self.client.post("/language/", {"language": "fil", "destination": "login"})
        response = self.client.get("/login/")
        self.assertContains(response, "Mag-log in")
        self.assertContains(response, "Pag-log in ng senior")
        self.assertNotContains(response, 'class="language-picker"')
        self.assertRedirects(self.client.post("/language/", {"language": "bad", "destination": "https://example.com"}), "/login/")
        self.assertEqual(self.client.session["portal_language"], "fil")
        self.sign_in()
        self.assertContains(self.client.get("/setup/password/"), "Gumawa ng bagong password")
        self.client.post("/language/", {"language": "fil", "destination": "password"})
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.preferred_language, "fil")

    def test_logout_post_only_and_no_open_redirect(self):
        self.sign_in()
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.assertRedirects(self.client.post("/logout/"), "/login/")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post("/login/?next=https://example.com", {"senior_id": "00001", "password": "TemporaryPass123!"}), "/setup/password/")

    def test_server_idle_timeout_and_poll_does_not_renew(self):
        self.sign_in()
        session = self.client.session
        activity = timezone.now().timestamp() - 550
        session["senior_activity"] = activity
        session.save()
        response = self.client.get("/session/status/")
        self.assertLessEqual(response.json()["remaining"], 50)
        self.assertEqual(self.client.session["senior_activity"], activity)
        self.assertEqual(self.client.post("/session/touch/").status_code, 200)
        self.assertGreater(self.client.session["senior_activity"], activity)
        session = self.client.session
        session["senior_activity"] = timezone.now().timestamp() - 601
        session.save()
        self.assertEqual(self.client.post("/session/touch/").status_code, 401)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_expired_page_returns_login(self):
        self.sign_in()
        session = self.client.session
        session["senior_activity"] = 0
        session.save()
        self.assertRedirects(self.client.get("/portal/"), "/login/?expired=1")

    def test_staff_cannot_use_senior_pages(self):
        staff = get_user_model().objects.create_superuser(username="staff", password="StaffPassword123!")
        self.client.force_login(staff)
        self.assertRedirects(self.client.get("/portal/"), "/login/")
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_returning_senior_skips_setup_and_text_preference_applies(self):
        self.complete_setup()
        self.client.post("/logout/")
        Senior.objects.filter(pk=self.senior.pk).update(text_size=130)
        response = self.client.post("/login/", {"senior_id": "00001", "password": "DifferentSecure456!"})
        self.assertRedirects(response, "/login/loading/", fetch_redirect_response=False)
        loading = self.client.get("/login/loading/")
        self.assertContains(loading, 'data-destination="/portal/"')
        self.assertContains(loading, 'class="loading-full-logo"')
        self.assertContains(loading, 'role="status"')
        self.assertNotContains(loading, "Sandali lang po...")
        self.assertContains(self.client.get("/portal/"), 'class="text-130.00 portal-page"')

    def test_authenticated_portal_uses_shared_padasig_assistant(self):
        self.complete_setup()
        response = self.client.get("/portal/")
        self.assertContains(response, "PADASIG Assistant")
        self.assertContains(response, 'data-chatbox-panel')
        self.assertContains(response, 'data-chatbox-prompt')
        self.assertContains(response, '>Have a question? Ask the PADASIG chatbox.</span>')
        self.assertContains(response, 'accounts/images/padasig-chatbox-256.png')
        self.assertContains(response, 'data-endpoint="/portal/chatbot/"')
        self.assertNotContains(response, "Help &amp; Support")
        self.assertNotContains(response, "Coming later")
        self.assertNotContains(response, "No chat API is connected in this version.")
        self.assertNotContains(response, 'class="portal-demo"')
        self.assertNotContains(response, "Fictional data only")
        self.client.post("/language/", {"language": "fil", "destination": "portal"})
        self.assertContains(
            self.client.get("/portal/"),
            '>May tanong? Magtanong sa PADASIG chatbox.</span>',
        )
        self.client.post("/logout/")
        self.assertNotContains(self.client.get("/login/"), 'data-chatbox-panel')

    def test_loading_screen_requires_a_successful_login_and_is_one_time(self):
        self.assertRedirects(self.client.get("/login/loading/"), "/login/")
        self.complete_setup()
        self.client.get("/login/loading/")
        self.client.post("/logout/")
        self.assertRedirects(
            self.client.post("/login/", {"senior_id": "00001", "password": "DifferentSecure456!"}),
            "/login/loading/",
            fetch_redirect_response=False,
        )
        self.assertContains(self.client.get("/login/loading/"), 'class="loading-full-logo"')
        self.assertRedirects(self.client.get("/login/loading/"), "/portal/")
        self.assertNotIn("login_loading_pending", self.client.session)

    def test_admin_password_reset_forces_setup_and_invalidates_old_session(self):
        self.complete_setup()
        staff = get_user_model().objects.create_superuser(username="admin", password="StaffPassword123!")
        admin_client = Client()
        admin_client.force_login(staff)
        response = admin_client.post(f"/admin/accounts/user/{self.user.pk}/password/", {"password1": "ResetTemporary789!", "password2": "ResetTemporary789!", "usable_password": "true"})
        self.assertEqual(response.status_code, 302)
        self.senior.refresh_from_db()
        self.assertTrue(self.senior.must_change_password)
        self.assertEqual(ChangeLog.objects.filter(action="staff_password_reset").count(), 1)
        self.assertRedirects(self.client.get("/portal/"), "/login/")
        response = self.client.post("/login/", {"senior_id": "00001", "password": "ResetTemporary789!"})
        self.assertRedirects(response, "/setup/password/")
