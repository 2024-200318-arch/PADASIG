from datetime import date, time, timedelta
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Proxy, Senior
from benefits.models import Benefit

from .models import Announcement, AnnouncementRead, AnnouncementRequirementImage, InclusionRecord
from .services import parse_senior_ids, sync_inclusion_records


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AnnouncementTests(TestCase):
    def setUp(self):
        self.day = date(2026, 10, 11)
        self.staff = get_user_model().objects.create_user(username="staff", is_staff=True)
        self.user = get_user_model().objects.create_user(username="senior")
        self.senior = Senior.objects.create(user=self.user, senior_id="00001", full_name="Demo Senior")
        other_user = get_user_model().objects.create_user(username="other")
        self.other = Senior.objects.create(user=other_user, senior_id="00002", full_name="Other Senior")
        self.benefit = Benefit.objects.create(name="Demo benefit")
        self.post = Announcement.objects.create(
            benefit=self.benefit, title="Demo post", body="Example",
            publish_date=self.day, payout_date=self.day, is_published=True,
            payout_start_time=time(9), payout_end_time=time(12), venue="Demo Hall",
            created_by=self.staff,
        )

    def test_record_existence_is_the_only_inclusion_state(self):
        self.assertFalse(Announcement.objects.no_active_benefit(self.day))
        self.assertTrue(Announcement.objects.not_in_list(self.senior, self.day).exists())
        record = InclusionRecord.objects.create(
            senior=self.senior, announcement=self.post, updated_by=self.staff
        )
        self.assertFalse(Announcement.objects.not_in_list(self.senior, self.day).exists())
        self.assertEqual(record.updated_by, self.staff)
        self.assertTrue(Announcement.objects.no_active_benefit(self.day + timedelta(days=1)))

    def test_future_publication_and_unscheduled_posts_are_not_active(self):
        self.post.publish_date = self.day + timedelta(days=1)
        self.post.save()
        self.assertTrue(Announcement.objects.no_active_benefit(self.day))
        self.post.publish_date = self.day
        self.post.payout_date = None
        self.post.payout_start_time = None
        self.post.payout_end_time = None
        self.post.venue = ""
        self.post.save()
        self.assertTrue(Announcement.objects.no_active_benefit(self.day))

    def test_reminder_and_nonstaff_cannot_create_inclusion(self):
        self.post.post_type = "reminder"
        self.post.save()
        with self.assertRaises(ValidationError):
            InclusionRecord.objects.create(
                senior=self.senior, announcement=self.post, updated_by=self.staff
            )
        self.post.post_type = "main"
        self.post.save()
        with self.assertRaises(ValidationError):
            InclusionRecord.objects.create(
                senior=self.senior, announcement=self.post, updated_by=self.user
            )

    def test_duplicate_record_and_reminder_conversion_are_rejected(self):
        InclusionRecord.objects.create(
            senior=self.senior, announcement=self.post, updated_by=self.staff
        )
        with self.assertRaises(ValidationError):
            InclusionRecord.objects.create(
                senior=self.senior, announcement=self.post, updated_by=self.staff
            )
        self.post.post_type = "reminder"
        with self.assertRaises(ValidationError):
            self.post.save()

    def test_private_csv_parser_requires_valid_senior_id_column(self):
        upload = SimpleUploadedFile(
            "qualified.csv",
            b"\xef\xbb\xbfsenior_id,name\n00001,Demo\n00002,Other\n",
        )
        self.assertEqual(parse_senior_ids(upload), ["00001", "00002"])
        with self.assertRaisesMessage(ValidationError, "rejected"):
            parse_senior_ids(SimpleUploadedFile("bad.csv", b"name\nDemo\n"))
        with self.assertRaisesMessage(ValidationError, "rejected"):
            parse_senior_ids(SimpleUploadedFile("bad.csv", b"senior_id\n1234\n"))
        with self.assertRaisesMessage(ValidationError, "rejected"):
            parse_senior_ids(SimpleUploadedFile(
                "duplicate.csv", b"senior_id\n00001\n00001\n"
            ))

    def test_csv_sync_exactly_matches_registered_ids(self):
        InclusionRecord.objects.create(
            senior=self.other, announcement=self.post, updated_by=self.staff
        )
        sync_inclusion_records(self.post, [self.senior.senior_id], self.staff)
        self.assertQuerySetEqual(
            InclusionRecord.objects.filter(announcement=self.post)
            .values_list("senior__senior_id", flat=True),
            ["00001"],
        )
        with self.assertRaisesMessage(ValidationError, "not registered"):
            sync_inclusion_records(self.post, ["99999"], self.staff)

    def test_database_rejects_invalid_times_and_negative_amount(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Announcement.objects.filter(pk=self.post.pk).update(amount=-1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Announcement.objects.filter(pk=self.post.pk).update(
                payout_start_time=time(11), payout_end_time=time(8)
            )

    @skipUnless(connection.vendor == "postgresql", "Database triggers are PostgreSQL-specific.")
    def test_database_guards_bulk_writes(self):
        self.post.post_type = "reminder"
        self.post.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            InclusionRecord.objects.bulk_create([
                InclusionRecord(
                    senior=self.senior, announcement=self.post, updated_by=self.staff
                )
            ])
        self.post.post_type = "main"
        self.post.save()
        record = InclusionRecord.objects.create(
            senior=self.senior, announcement=self.post, updated_by=self.staff
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Announcement.objects.filter(pk=self.post.pk).update(post_type="reminder")
        with self.assertRaises(IntegrityError), transaction.atomic():
            InclusionRecord.objects.filter(pk=record.pk).update(updated_by=self.user)

    def test_database_preserves_leading_zero_id_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Senior.objects.filter(pk=self.senior.pk).update(senior_id="12O45")

    def test_inclusion_admin_is_read_only(self):
        self.staff.is_superuser = True
        self.staff.save()
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:announcements_inclusionrecord_add"))
        self.assertEqual(response.status_code, 403)

    def test_requirement_image_must_match_its_announcement_requirement(self):
        self.post.required_documents = "Senior ID"
        self.post.save()
        valid = AnnouncementRequirementImage(
            announcement=self.post, audience="senior", requirement_text="Senior ID",
            image=SimpleUploadedFile("id.png", b"\x89PNG\r\n\x1a\n"),
        )
        valid.full_clean()
        invalid = AnnouncementRequirementImage(
            announcement=self.post, audience="senior", requirement_text="Authorization letter",
            image=SimpleUploadedFile("letter.png", b"\x89PNG\r\n\x1a\n"),
        )
        with self.assertRaisesMessage(ValidationError, "must exactly match"):
            invalid.full_clean()


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SeedTests(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.media_dir.name)
        self.media_override.enable()

    def tearDown(self):
        self.media_override.disable()
        self.media_dir.cleanup()

    def test_seed_is_repeatable_and_preserves_password(self):
        call_command("seed_demo", stdout=StringIO())
        user = Senior.objects.get(senior_id="10001").user
        user.set_password("ChangedPassword123!")
        user.save()
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Senior.objects.count(), 1)
        self.assertEqual(Benefit.objects.count(), 5)
        self.assertEqual(Announcement.objects.count(), 6)
        self.assertEqual(InclusionRecord.objects.count(), 1)
        self.assertEqual(Proxy.objects.count(), 1)
        self.assertEqual(AnnouncementRead.objects.count(), 2)
        self.assertEqual(AnnouncementRequirementImage.objects.count(), 4)
        user.refresh_from_db()
        self.assertTrue(user.check_password("ChangedPassword123!"))
        self.assertEqual(
            list(InclusionRecord.objects.values_list("senior__senior_id", flat=True)),
            ["10001"],
        )
        self.assertTrue(Announcement.objects.filter(benefit__isnull=True).exists())
        self.assertEqual(Announcement.objects.filter(show_list_to_seniors=True).count(), 1)

    def test_seed_preserves_unmanaged_existing_senior(self):
        user = get_user_model().objects.create_user(username="existing_senior")
        Senior.objects.create(user=user, senior_id="10002", full_name="Existing Senior")
        call_command("seed_demo", stdout=StringIO())
        self.assertTrue(
            Senior.objects.filter(senior_id="10002", full_name="Existing Senior").exists()
        )
        self.assertTrue(Senior.objects.filter(senior_id="10001").exists())

    def test_no_active_flag_is_reversible(self):
        call_command("seed_demo", demo_no_active=True, stdout=StringIO())
        self.assertTrue(Announcement.objects.no_active_benefit())
        call_command("seed_demo", relative_dates=True, stdout=StringIO())
        self.assertFalse(Announcement.objects.no_active_benefit())

    @override_settings(DEBUG=False)
    def test_seed_refuses_production_settings(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())
