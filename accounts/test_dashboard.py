from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from announcements.models import Announcement, InclusionRecord
from benefits.models import Benefit
from .models import Senior


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DashboardTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="senior_one", password="Password123!")
        self.senior = Senior.objects.create(
            user=user, senior_id="00001", full_name="Demo One",
            preferred_language="fil",
            must_change_password=False, onboarding_completed_at=timezone.now(),
            consent_accepted_at=timezone.now(),
        )
        other_user = get_user_model().objects.create_user(username="senior_two")
        self.other = Senior.objects.create(user=other_user, senior_id="00002", full_name="Demo Two")
        self.staff = get_user_model().objects.create_user(username="staff", is_staff=True)
        self.benefit = Benefit.objects.create(name="Program One")
        self.today = timezone.localdate()
        self.client.force_login(user)
        session = self.client.session
        session["senior_activity"] = timezone.now().timestamp()
        session.save()

    def post(self, title="Post One", **overrides):
        values = {
            "benefit": self.benefit, "title": title, "body": "Public body",
            "publish_date": self.today, "payout_date": self.today + timedelta(days=5),
            "payout_start_time": time(9), "payout_end_time": time(12),
            "is_published": True, "created_by": self.staff,
            "required_documents": "ID\nAuthorization letter", "venue": "Demo Hall",
            "list_file": "beneficiary_lists/demo.csv",
        }
        values.update(overrides)
        return Announcement.objects.create(**values)

    def test_only_own_list_record_controls_included_details(self):
        post = self.post()
        InclusionRecord.objects.create(senior=self.other, announcement=post, updated_by=self.staff)
        response = self.client.get("/portal/")
        self.assertContains(response, "Hindi kasama")
        self.assertContains(response, "Makipag-ugnayan sa Help Desk kung may tanong.")
        self.assertNotContains(response, "Demo Two")
        self.assertNotContains(response, 'class="dashboard-payout-grid"')
        record = InclusionRecord.objects.create(senior=self.senior, announcement=post, updated_by=self.staff)
        response = self.client.get("/portal/")
        self.assertContains(response, "Kasama")
        updated = timezone.localtime(record.updated_at)
        self.assertContains(response, f"Updated by OSCA on {updated:%B} {updated.day}, {updated:%Y}.")
        self.assertContains(response, "Demo Hall")
        self.assertNotContains(response, "beneficiary_pdfs")

    def test_dashboard_uses_newest_list_backed_benefit_and_lists_all_posts(self):
        first = self.post("Older Post", publish_date=self.today - timedelta(days=1))
        second = self.post("Newest Post", venue="Another Hall")
        InclusionRecord.objects.create(senior=self.senior, announcement=first, updated_by=self.staff)
        InclusionRecord.objects.create(senior=self.senior, announcement=second, updated_by=self.staff)
        response = self.client.get("/portal/")
        self.assertEqual(response.context["dashboard_benefit"]["post"], second)
        self.assertEqual(
            [item["post"] for item in response.context["announcement_items"]],
            [second, first],
        )
        self.assertContains(response, "Newest Post")
        self.assertContains(response, "Older Post")
        self.assertContains(response, "data-feed-item", count=2)
        self.assertContains(response, 'data-feed-mode="latest"')
        self.assertContains(response, 'data-feed-mode="all"')
        self.assertContains(response, "Another Hall")

    def test_unpublished_and_future_posts_do_not_create_dashboard_pair(self):
        self.post("Private post", is_published=False)
        self.post("Future post", publish_date=self.today + timedelta(days=1))
        response = self.client.get("/portal/")
        self.assertContains(response, "WALANG ANUNSIYO")
        self.assertContains(response, 'class="dashboard-empty-group"')
        self.assertIsNone(response.context["dashboard_benefit"])
        self.assertEqual(response.context["announcement_items"], [])
        self.assertNotContains(response, "Private post")
        self.assertNotContains(response, "Future post")
        self.assertNotContains(response, 'class="dashboard-benefit-card"')

    def test_text_size_is_post_only_and_restricted(self):
        self.assertEqual(self.client.get("/portal/text-size/").status_code, 405)
        self.client.post("/portal/text-size/", {"text_size": "huge"})
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.text_size, 100)
        self.assertRedirects(self.client.post("/portal/text-size/", {"text_size": "xlarge"}), "/portal/")
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.text_size, 130)
        self.assertContains(self.client.get("/portal/"), 'class="text-130.00 portal-page"')
        self.client.post("/portal/text-size/", {"text_size": "107.25"})
        self.senior.refresh_from_db()
        self.assertEqual(self.senior.text_size, 107.25)
