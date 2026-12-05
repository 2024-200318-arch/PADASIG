"""Fictional input boundaries for senior login and beneficiary CSV validation."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.utils import timezone

from accounts.models import LoginThrottle, Senior
from announcements.services import BeneficiaryCSVValidationError, validate_beneficiary_csv


class SeniorLoginBoundaries(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model().objects.create_user("qa_boundary", password="Fictional-QA-46!")
        Senior.objects.create(user=user, senior_id="90002", full_name="Fictional Boundary Senior")

    def submit(self, identifier, password="Fictional-QA-46!", ip="192.0.2.1"):
        return Client().post("/login/", {"senior_id": identifier, "password": password}, REMOTE_ADDR=ip)

    def test_equal_public_error_for_unknown_id_and_wrong_password(self):
        error = "Incorrect Senior ID or password. Please try again."
        self.assertContains(self.submit("90002", "Wrong"), error)
        self.assertContains(self.submit("99999", "Wrong"), error)

    def test_valid_login_redirects_to_first_password_setup(self):
        self.assertRedirects(self.submit("90002"), "/setup/password/", fetch_redirect_response=False)

    def test_account_and_client_lock_after_five_failures_then_expire(self):
        for _ in range(5):
            self.submit("90002", "Wrong")
        self.assertEqual(LoginThrottle.objects.filter(locked_until__gt=timezone.now()).count(), 2)
        self.assertEqual(self.submit("90002", ip="192.0.2.2").status_code, 200)
        LoginThrottle.objects.update(
            locked_until=timezone.now() - timedelta(seconds=1),
            window_started_at=timezone.now() - timedelta(minutes=16),
        )
        self.assertEqual(self.submit("90002").status_code, 302)


def malformed_login(value):
    def check(self):
        self.assertContains(self.submit(value), "Incorrect Senior ID or password.")

    return check


for name, value in (("four_digits", "9002"), ("six_digits", "900002"),
                    ("letters", "abcde"), ("spaces_only", "     ")):
    setattr(SeniorLoginBoundaries, f"test_{name}", malformed_login(value))


class BeneficiaryCSVBoundaries(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model().objects.create_user("qa_csv")
        Senior.objects.create(user=user, senior_id="90003", full_name="Fictional CSV Senior")

    def test_valid_registered_id(self):
        upload = SimpleUploadedFile("qa.csv", b"senior_id\n90003\n")
        self.assertEqual(validate_beneficiary_csv(upload), ["90003"])


def invalid_csv(data, expected):
    def check(self):
        upload = SimpleUploadedFile("qa.csv", data)
        with self.assertRaises(BeneficiaryCSVValidationError) as error:
            validate_beneficiary_csv(upload)
        self.assertIn(expected, " ".join(issue.issue for issue in error.exception.issues))

    return check


for name, data, expected in (
    ("missing_header", b"id\n90003\n", "column is required"),
    ("four_digits", b"senior_id\n9003\n", "exactly five digits"),
    ("six_digits", b"senior_id\n900003\n", "exactly five digits"),
    ("letters", b"senior_id\nabcde\n", "exactly five digits"),
    ("unregistered", b"senior_id\n90004\n", "not registered"),
    ("duplicate", b"senior_id\n90003\n90003\n", "Duplicate Senior ID"),
    ("empty", b"", "column is required"),
    ("header_only", b"senior_id\n", "does not contain any beneficiary rows"),
    ("non_csv_content", b"fictional prose", "column is required"),
    ("wrong_encoding", b"senior_id\n\xff\n", "UTF-8"),
    ("oversize", b"x" * (2 * 1024 * 1024 + 1), "2 MB size limit"),
):
    setattr(BeneficiaryCSVBoundaries, f"test_{name}", invalid_csv(data, expected))
