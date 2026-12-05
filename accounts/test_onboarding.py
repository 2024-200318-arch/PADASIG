import struct
import tempfile
import zlib

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import ChangeLog, Senior


def png_file(name="avatar.png", width=64, height=64):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)

    raw = b"".join(b"\x00" + (b"\x24\x72\xb9\xff" * width) for _ in range(height))
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(raw))
    data += chunk(b"IEND", b"")
    return SimpleUploadedFile(name, data, content_type="image/png")


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class OnboardingTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.media.name)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)
        self.addCleanup(self.media.cleanup)
        self.user = get_user_model().objects.create_user(username="onboarding_senior", password="TemporaryPass123!")
        self.senior = Senior.objects.create(
            user=self.user, senior_id="00011", full_name="Demo Senior",
            mobile_number="09XX-XXX-XXXX", onboarding_completed_at=None,
        )
        self.client.post("/language/", {"language": "en", "destination": "login"})

    def sign_in_and_change_password(self):
        self.client.post("/login/", {"senior_id": "00011", "password": "TemporaryPass123!"})
        return self.client.post("/setup/password/", {
            "new_password1": "DifferentSecure456!", "new_password2": "DifferentSecure456!",
        })

    def finish_with_skip(self):
        self.sign_in_and_change_password()
        return self.client.post("/setup/profile/", {"address_details": "11 Demo Street", "skip_photo": "1"})

    def test_setup_is_mandatory_and_skip_photo_is_explicit(self):
        self.assertRedirects(self.sign_in_and_change_password(), "/setup/profile/")
        response = self.client.get("/setup/profile/")
        self.assertContains(response, 'class="onboarding-stepper"')
        self.assertContains(response, 'class="is-complete"')
        self.assertContains(response, 'aria-current="step"')
        self.assertContains(response, "Complete your profile")
        self.assertContains(response, "Upload Photo")
        self.assertContains(response, "Take a Picture")
        self.assertContains(response, "Skip photo")
        self.assertRedirects(self.client.get("/portal/"), "/setup/profile/")
        response = self.client.post("/setup/profile/", {"address_details": "11 Demo Street", "skip_photo": "0"})
        self.assertContains(response, "Add a photo or choose Skip photo")
        self.assertRedirects(
            self.client.post("/setup/profile/", {"address_details": "11 Demo Street", "skip_photo": "1"}),
            "/setup/privacy/",
        )
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.address_details, "11 Demo Street")
        self.assertIsNotNone(self.senior.onboarding_completed_at)
        self.assertEqual(ChangeLog.objects.filter(action="profile_setup_completed").count(), 1)

    def test_new_senior_defaults_to_english(self):
        self.assertEqual(self.senior.preferred_language, "en")

    def test_photo_upload_persists_and_is_private(self):
        self.sign_in_and_change_password()
        response = self.client.post("/setup/profile/", {
            "address_details": "11 Demo Street", "skip_photo": "0", "profile_picture": png_file(),
        })
        self.assertRedirects(response, "/setup/privacy/")
        self.senior.refresh_from_db()
        self.assertTrue(self.senior.profile_picture.name.endswith(".png"))
        picture = self.client.get("/portal/profile/photo/")
        self.assertEqual(picture.status_code, 302)  # Privacy gate remains mandatory.
        self.client.post("/setup/privacy/", {"consent_agreed": "1"})
        picture = self.client.get("/portal/profile/photo/")
        self.assertEqual(picture.status_code, 200)
        self.assertEqual(picture["Content-Type"], "image/png")
        self.assertTrue(b"".join(picture.streaming_content).startswith(b"\x89PNG\r\n\x1a\n"))
        self.client.post("/logout/")
        self.assertRedirects(self.client.get("/portal/profile/photo/"), "/login/")

    def test_profile_photo_update_uses_shared_avatar_and_rejects_invalid_content(self):
        self.finish_with_skip()
        self.client.post("/setup/privacy/", {"consent_agreed": "1"})
        for path in ["/portal/", "/portal/profile/"]:
            response = self.client.get(path)
            self.assertContains(response, "data-avatar-manager")
            self.assertContains(response, "Upload Photo")
            self.assertContains(response, "Take a Picture")
        response = self.client.post("/portal/profile/photo/", {
            "destination": "profile",
            "profile_picture": SimpleUploadedFile("fake.png", b"not an image", content_type="image/png"),
        })
        self.assertRedirects(response, "/portal/profile/")
        self.senior.refresh_from_db()
        self.assertFalse(bool(self.senior.profile_picture))
        response = self.client.post("/portal/profile/photo/", {
            "destination": "profile", "profile_picture": png_file(),
        })
        self.assertRedirects(response, "/portal/profile/")
        self.senior.refresh_from_db()
        self.assertTrue(bool(self.senior.profile_picture))
        self.assertEqual(ChangeLog.objects.filter(action="profile_picture_updated").count(), 1)
