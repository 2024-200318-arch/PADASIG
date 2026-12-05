from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.administration import ensure_administrator
from accounts.invitations import claim_next_invitation
from accounts.models import BulkSeniorImport, Senior, SeniorInvitation
from osca.bulk_registration import create_accounts_from_batch


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PADASIG_PUBLIC_BASE_URL="https://padasig.example.test",
)
class BulkSeniorRegistrationTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            "bulk_admin", password="AdminPass123!", is_staff=True
        )
        self.admin.groups.add(ensure_administrator())
        self.client.force_login(self.admin)

    def csv_upload(self, rows, name="seniors.csv"):
        header = "senior_id,full_name,date_of_birth,barangay,address,email,mobile_number\n"
        body = "\n".join(",".join(row) for row in rows)
        return SimpleUploadedFile(name, (header + body + "\n").encode("utf-8"), content_type="text/csv")

    def valid_rows(self):
        return [
            ("01001", "Maria Santos", "1950-01-02", "San Antonio", "One Main Street", "maria@example.test", "09171234567"),
            ("01002", "Jose Reyes", "1948-03-04", "Kapitolyo", "Two Main Street", "jose@example.test", "+639181234567"),
        ]

    def upload_valid_batch(self):
        response = self.client.post(reverse("osca:senior_bulk"), {"csv_file": self.csv_upload(self.valid_rows())})
        batch = BulkSeniorImport.objects.get()
        self.assertRedirects(response, reverse("osca:senior_bulk_review", args=[batch.pk]))
        return batch

    def test_registration_choice_and_template(self):
        page = self.client.get(reverse("osca:seniors"))
        self.assertContains(page, "Manual registration")
        self.assertContains(page, "Bulk registration")
        self.assertContains(page, 'name="registration_method"', count=2)
        self.assertContains(page, 'data-registration-choice-continue')
        self.assertContains(page, 'type="submit" disabled')
        self.assertContains(page, f'data-registration-url="{reverse("osca:senior_create")}"')
        self.assertContains(page, f'data-registration-url="{reverse("osca:senior_bulk")}"')
        template = self.client.get(reverse("osca:senior_bulk_template"))
        self.assertTrue(template.content.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"senior_id,full_name,date_of_birth,barangay,address,email,mobile_number", template.content)

    def test_valid_import_creates_accounts_and_queues_invitations(self):
        batch = self.upload_valid_batch()
        self.assertEqual(batch.status, BulkSeniorImport.Status.VALIDATED)
        response = self.client.post(reverse("osca:senior_bulk_create", args=[batch.pk]), {"confirm": "yes"})
        self.assertRedirects(response, reverse("osca:senior_bulk_result", args=[batch.pk]))
        self.assertEqual(Senior.objects.filter(senior_id__in=["01001", "01002"]).count(), 2)
        self.assertEqual(SeniorInvitation.objects.count(), 2)
        self.assertFalse(get_user_model().objects.get(username="senior_01001").has_usable_password())
        batch.refresh_from_db()
        self.assertEqual(batch.status, BulkSeniorImport.Status.CREATED)
        self.assertEqual(batch.validated_payload, [])

    def test_any_invalid_or_duplicate_row_rejects_entire_import(self):
        rows = self.valid_rows()
        rows[1] = ("01001", rows[1][1], rows[1][2], rows[1][3], rows[1][4], "bad-email", "123")
        response = self.client.post(reverse("osca:senior_bulk"), {"csv_file": self.csv_upload(rows)})
        self.assertEqual(response.status_code, 422)
        batch = BulkSeniorImport.objects.get()
        self.assertEqual(batch.status, BulkSeniorImport.Status.INVALID)
        self.assertGreater(batch.invalid_records, 0)
        self.assertGreater(batch.duplicate_records, 0)
        self.assertEqual(Senior.objects.count(), 0)
        report = self.client.get(reverse("osca:senior_bulk_errors", args=[batch.pk]))
        self.assertContains(report, "row_number,affected_field,validation_message")

    def test_creation_rolls_back_if_one_account_fails(self):
        batch = self.upload_valid_batch()
        from accounts.registration import create_senior_account as real_create
        calls = 0

        def fail_second(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("simulated failure")
            return real_create(**kwargs)

        with patch("osca.bulk_registration.create_senior_account", side_effect=fail_second):
            with self.assertRaises(RuntimeError):
                create_accounts_from_batch(actor=self.admin, batch_id=batch.pk)
        self.assertFalse(Senior.objects.filter(senior_id__in=["01001", "01002"]).exists())
        self.assertFalse(SeniorInvitation.objects.exists())

    def test_equivalent_local_and_international_mobile_numbers_are_duplicates(self):
        first, second = self.valid_rows()
        second = (*second[:-1], "+639171234567")
        response = self.client.post(reverse("osca:senior_bulk"), {
            "csv_file": self.csv_upload([first, second]),
        })
        self.assertEqual(response.status_code, 422)
        batch = BulkSeniorImport.objects.get()
        self.assertEqual(batch.status, BulkSeniorImport.Status.INVALID)
        self.assertEqual(batch.duplicate_records, 2)
        self.assertIn(
            {"row": 3, "field": "mobile_number", "message": "Duplicates CSV row 2."},
            batch.validation_errors,
        )
        self.assertFalse(Senior.objects.exists())

    def create_batch_accounts(self):
        batch = self.upload_valid_batch()
        self.client.post(reverse("osca:senior_bulk_create", args=[batch.pk]), {"confirm": "yes"})
        return batch

    def test_queue_delivery_and_worker_locking(self):
        self.create_batch_accounts()
        claimed = claim_next_invitation()
        self.assertIsNotNone(claimed)
        second = claim_next_invitation()
        self.assertIsNotNone(second)
        self.assertNotEqual(second.pk, claimed.pk)
        self.assertIsNone(claim_next_invitation())
        SeniorInvitation.objects.update(
            status=SeniorInvitation.Status.PENDING,
            lock_token=None,
            locked_at=None,
            attempts=0,
        )
        call_command("process_invitation_queue", limit=10)
        self.assertEqual(SeniorInvitation.objects.filter(status=SeniorInvitation.Status.SENT).count(), 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("https://padasig.example.test/activate/", mail.outbox[0].body)

    def test_failed_email_can_be_manually_retried_without_new_accounts(self):
        batch = self.create_batch_accounts()
        with patch("accounts.invitations.send_mail", side_effect=OSError("mail server unavailable")):
            call_command("process_invitation_queue", limit=2)
        self.assertEqual(batch.invitations.filter(status=SeniorInvitation.Status.FAILED).count(), 2)
        senior_count = Senior.objects.count()
        response = self.client.post(reverse("osca:senior_bulk_retry", args=[batch.pk]))
        self.assertRedirects(response, reverse("osca:senior_bulk_result", args=[batch.pk]))
        self.assertEqual(Senior.objects.count(), senior_count)
        self.assertEqual(batch.invitations.filter(status=SeniorInvitation.Status.PENDING).count(), 2)

    def test_activation_is_single_use_and_expired_tokens_are_rejected(self):
        self.create_batch_accounts()
        invitation = SeniorInvitation.objects.select_related("senior__user").first()
        user = invitation.senior.user
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        url = reverse("accounts:activate", args=[uid, token])
        response = self.client.post(url, {"new_password1": "FreshSecurePass123!", "new_password2": "FreshSecurePass123!"})
        self.assertRedirects(response, reverse("accounts:onboarding"))
        self.assertEqual(self.client.get(url).status_code, 400)

        other = batch_invitation = SeniorInvitation.objects.select_related("senior__user").last()
        other_user = batch_invitation.senior.user
        timestamp = default_token_generator._num_seconds(default_token_generator._now()) - 172801
        expired = default_token_generator._make_token_with_timestamp(other_user, timestamp, default_token_generator.secret)
        expired_url = reverse("accounts:activate", args=[urlsafe_base64_encode(force_bytes(other_user.pk)), expired])
        self.assertEqual(self.client.get(expired_url).status_code, 400)
