from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import PendingContactChange, Senior


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ProfileTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="senior-profile", password="ExamplePass123!", email="senior@example.test",
        )
        self.senior = Senior.objects.create(
            user=self.user, senior_id="00003", full_name="Sample Senior",
            mobile_number="09170000000", must_change_password=False,
            onboarding_completed_at=timezone.now(), consent_accepted_at=timezone.now(),
        )
        self.client.force_login(self.user)
        session = self.client.session
        session["senior_activity"] = timezone.now().timestamp()
        session.save()

    def test_profile_uses_authenticated_senior(self):
        response = self.client.get("/portal/profile/")
        self.assertContains(response, "Sample Senior")
        self.assertContains(response, "00003")
        self.assertContains(response, "09170000000")

    def test_address_is_directly_editable_but_identity_is_not(self):
        self.client.post("/portal/profile/", {
            "action": "address", "address_details": "Sample address",
            "full_name": "Changed", "senior_id": "99999",
            "email": "changed@example.test", "mobile_number": "09179999999",
        })
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.address_details, "Sample address")
        self.assertEqual(self.senior.full_name, "Sample Senior")
        self.assertEqual(self.senior.senior_id, "00003")
        self.assertEqual(self.senior.mobile_number, "09170000000")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "senior@example.test")

    def test_profile_rejects_every_update_except_address(self):
        response = self.client.post("/portal/profile/", {
            "action": "mobile", "mobile_number": "09179999999", "current_password": "ExamplePass123!",
        })
        self.assertContains(response, "Address lamang ang maaaring baguhin dito")
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.mobile_number, "09170000000")
        self.assertFalse(PendingContactChange.objects.exists())

    def test_profile_has_one_address_only_edit_entry_point(self):
        response = self.client.get("/portal/profile/")
        self.assertContains(response, 'data-open="edit-dialog"', count=1)
        self.assertContains(response, 'data-profile-address-form')
        self.assertNotContains(response, 'name="mobile_number"')
        self.assertNotContains(response, 'name="current_password"')
        self.assertNotContains(response, "Request a change")

    def test_settings_return_to_profile(self):
        self.assertRedirects(self.client.post("/portal/text-size/", {
            "text_size": "large", "destination": "profile",
        }), "/portal/profile/")
        self.assertRedirects(self.client.post("/language/", {
            "language": "en", "destination": "profile",
        }), "/portal/profile/")
