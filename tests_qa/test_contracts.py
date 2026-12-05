"""Additional QA assertions for session boundaries, storage and query counts."""

import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import Senior
from announcements.services import validate_beneficiary_csv


class PortalContracts(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("qa_senior", password="Fictional-QA-45!")
        cls.senior = Senior.objects.create(
            user=cls.user, senior_id="90001", full_name="Fictional QA Senior",
            must_change_password=False, onboarding_completed_at=timezone.now(),
            consent_accepted_at=timezone.now(),
        )
        cls.staff = get_user_model().objects.create_superuser("qa_admin")

    def authenticated(self, user=None):
        client = Client()
        client.force_login(user or self.user)
        session = client.session
        session["senior_activity"] = timezone.now().timestamp()
        session.save()
        return client

    def test_authenticated_senior_cannot_open_staff_surfaces(self):
        client = self.authenticated()
        self.assertEqual(client.get("/osca/").status_code, 403)
        self.assertEqual(client.get("/admin/").status_code, 302)

    def test_staff_cannot_open_senior_portal(self):
        self.assertEqual(self.authenticated(self.staff).get("/portal/").url, "/login/")

    def test_no_direct_private_media_mapping(self):
        for url in ("/media/qa.csv", "/private_media/qa.csv"):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_password_hashed(self):
        self.assertNotEqual(self.user.password, "Fictional-QA-45!")
        self.assertTrue(self.user.check_password("Fictional-QA-45!"))

    def test_csrf_on_senior_logout(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/logout/").status_code, 403)

    def test_sms_disabled_without_override(self):
        self.assertFalse(settings.SMS_ENABLED)

    def test_dashboard_query_sample(self):
        self.record_queries("/portal/")

    def test_announcements_query_sample(self):
        self.record_queries("/portal/announcements/")

    def record_queries(self, path):
        client = self.authenticated()
        start = time.perf_counter()
        with CaptureQueriesContext(connection) as queries:
            response = client.get(path)
        elapsed = (time.perf_counter() - start) * 1000
        self.assertEqual(response.status_code, 200)
        print(f"QA_METRIC {path} queries={len(queries)} elapsed_ms={elapsed:.2f} dataset=no_posts")

    def test_large_csv_rejects_unregistered_fictional_ids(self):
        data = ("senior_id\n" + "\n".join(str(i) for i in range(20000, 25000))).encode()
        start = time.perf_counter()
        with self.assertRaises(ValidationError) as error:
            validate_beneficiary_csv(SimpleUploadedFile("synthetic.csv", data))
        self.assertEqual(len(error.exception.issues), 5000)
        print(f"QA_METRIC csv_rows=5000 elapsed_ms={(time.perf_counter()-start)*1000:.2f}")

    def test_postgresql_inclusion_trigger(self):
        from django.db import IntegrityError, transaction
        from announcements.models import Announcement, InclusionRecord

        self.assertEqual(connection.vendor, "postgresql")
        reminder = Announcement.objects.create(
            title="Fictional QA reminder", body="Fictional details",
            post_type="reminder", publish_date=timezone.localdate(), created_by=self.staff,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            InclusionRecord.objects.bulk_create([
                InclusionRecord(senior=self.senior, announcement=reminder, updated_by=self.staff)
            ])
