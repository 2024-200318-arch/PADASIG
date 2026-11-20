from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import PendingContactChange, Senior


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ProfileTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="senior-profile", password="ExamplePass123!")
        self.senior = Senior.objects.create(
            user=self.user, senior_id="00003", full_name="Sample Senior",
            mobile_number="09170000000", must_change_password=False,
            consent_accepted_at=timezone.now(),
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
        })
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.address_details, "Sample address")
        self.assertEqual(self.senior.full_name, "Sample Senior")
        self.assertEqual(self.senior.senior_id, "00003")

    def test_contact_change_requires_password_and_stays_pending(self):
        self.client.post("/portal/profile/", {"action": "mobile", "mobile_number": "09179999999", "current_password": "wrong"})
        self.assertFalse(PendingContactChange.objects.exists())
        response = self.client.post("/portal/profile/", {
            "action": "mobile", "mobile_number": "09179999999", "current_password": "ExamplePass123!",
        })
        self.assertContains(response, "Naghihintay ng pag-verify ng OSCA")
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.mobile_number, "09170000000")
        self.assertEqual(PendingContactChange.objects.get().new_value, "09179999999")
        self.client.post("/portal/profile/", {
            "action": "mobile", "mobile_number": "09178888888", "current_password": "ExamplePass123!",
        })
        self.assertEqual(PendingContactChange.objects.count(), 1)

    def test_settings_return_to_profile(self):
        self.assertRedirects(self.client.post("/portal/text-size/", {
            "text_size": "large", "destination": "profile",
        }), "/portal/profile/")
        self.assertRedirects(self.client.post("/language/", {
            "language": "en", "destination": "profile",
        }), "/portal/profile/")
