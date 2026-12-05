from datetime import time, timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from announcements.models import Announcement, AnnouncementRead, AnnouncementRequirementImage, InclusionRecord
from benefits.models import Benefit
from .models import Senior


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SeniorAnnouncementViewsTests(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        media_override = override_settings(MEDIA_ROOT=self.media_dir.name)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.addCleanup(self.media_dir.cleanup)
        self.today = timezone.localdate()
        self.staff = get_user_model().objects.create_user(username="announcement_staff", is_staff=True)
        self.user = get_user_model().objects.create_user(username="announcement_senior")
        self.senior = Senior.objects.create(
            user=self.user, senior_id="00001", full_name="Demo Senior",
            preferred_language="fil",
            must_change_password=False, onboarding_completed_at=timezone.now(),
            consent_accepted_at=timezone.now(),
        )
        other_user = get_user_model().objects.create_user(username="other_announcement_senior")
        self.other = Senior.objects.create(user=other_user, senior_id="00002", full_name="Other Senior")
        self.benefit = Benefit.objects.create(name="Social Pension")
        self.other_benefit = Benefit.objects.create(name="Wellness")
        self.client.force_login(self.user)
        session = self.client.session
        session["senior_activity"] = timezone.now().timestamp()
        session.save()

    def post(self, title, *, benefit=None, published=True, publish_offset=0, payout_offset=5,
             requirements="ID", pdf=False, show_list=False, photo=False, has_list=False):
        return Announcement.objects.create(
            benefit=benefit, title=title, body=f"Details for {title}", post_type="main",
            publish_date=self.today + timedelta(days=publish_offset),
            payout_date=self.today + timedelta(days=payout_offset),
            payout_start_time=time(9), payout_end_time=time(16),
            required_documents=requirements, proxy_requirements="Authorization letter",
            venue="Demo Hall", is_published=published, created_by=self.staff,
            list_file="beneficiary_lists/list.csv" if has_list else "",
            pdf_file=SimpleUploadedFile("list.pdf", b"%PDF-1.4\n%%EOF", content_type="application/pdf") if pdf else "",
            show_list_to_seniors=show_list,
            photo=SimpleUploadedFile("flyer.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", content_type="image/svg+xml") if photo else "",
        )

    def test_page_lists_all_published_posts_and_keeps_search(self):
        visible = self.post("Visible post", benefit=self.benefit)
        self.post("Private post", benefit=self.benefit, published=False)
        self.post("Future post", benefit=self.benefit, publish_offset=1)
        response = self.client.get("/portal/announcements/")
        self.assertContains(response, "Visible post")
        self.assertNotContains(response, "Private post")
        self.assertNotContains(response, "Future post")
        self.assertContains(response, 'id="announcement-search"')
        self.assertContains(response, 'data-search-empty hidden')
        self.assertContains(response, f'data-post-detail="{visible.pk}"')
        self.assertContains(response, 'class="post-see-more"')
        self.assertNotContains(response, 'data-lucide="maximize-2"')

    def test_documents_and_announcements_share_the_aligned_content_container(self):
        for path in ("/portal/documents/", "/portal/announcements/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertContains(response, 'class="section-content"', count=1)
                self.assertContains(response, 'class="section-page-head"', count=1)

    def test_page_uses_database_empty_state_when_there_are_no_posts(self):
        response = self.client.get("/portal/announcements/")
        self.assertContains(response, "Wala pang anunsiyo")
        self.assertNotContains(response, 'data-search-empty')
        self.assertNotContains(response, 'id="announcement-search"')
        self.assertNotContains(response, 'data-lucide="maximize-2"')

    def test_tags_come_only_from_list_derived_record(self):
        no_list = self.post("General post", benefit=None)
        excluded = self.post("Excluded post", benefit=self.benefit, has_list=True)
        included = self.post("Included post", benefit=self.other_benefit, has_list=True)
        InclusionRecord.objects.create(senior=self.senior, announcement=included, updated_by=self.staff)
        response = self.client.get("/portal/announcements/")
        items = {item["post"].pk: item for item in response.context["announcement_items"]}
        self.assertFalse(items[no_list.pk]["has_list"])
        self.assertFalse(items[excluded.pk]["is_included"])
        self.assertTrue(items[included.pk]["is_included"])
        self.assertContains(response, "Kasama")
        self.assertContains(response, "Hindi kasama")
        self.assertNotContains(response, "Para sa iyo")

    def test_dashboard_uses_newest_list_backed_benefit_and_all_published_posts(self):
        self.post("General newest", benefit=None, publish_offset=0)
        older = self.post("Older listed", benefit=self.benefit, publish_offset=-2, has_list=True)
        newer = self.post("Newer listed", benefit=self.other_benefit, publish_offset=-1, has_list=True)
        InclusionRecord.objects.create(senior=self.senior, announcement=older, updated_by=self.staff)
        response = self.client.get("/portal/")
        self.assertEqual(response.context["dashboard_benefit"]["post"], newer)
        self.assertFalse(response.context["dashboard_benefit"]["is_included"])
        self.assertEqual(len(response.context["announcement_items"]), 3)
        self.assertContains(response, "Newer listed")
        self.assertContains(response, "General newest")
        self.assertContains(response, "Older listed")
        self.assertContains(response, "Hindi kasama")
        self.assertNotContains(response, 'id="announcement-search"')

    def test_opening_post_records_read_once(self):
        post = self.post("Unread post", benefit=self.benefit)
        url = f"/portal/announcements/{post.pk}/viewed/"
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(AnnouncementRead.objects.filter(senior=self.senior, announcement=post).count(), 1)

    def test_protected_photo_and_redacted_pdf_routes(self):
        visible = self.post("Visible list", benefit=self.benefit, pdf=True, show_list=True, photo=True, has_list=True)
        hidden = self.post("Hidden list", benefit=self.benefit, pdf=True, show_list=False, has_list=True)
        poster_response = self.client.get(f"/portal/announcements/{visible.pk}/photo/")
        self.assertEqual(poster_response.status_code, 200)
        self.assertTrue(b"".join(poster_response.streaming_content).startswith(b"<svg"))
        pdf_response = self.client.get(f"/portal/announcements/{visible.pk}/list/")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(pdf_response.streaming_content).startswith(b"%PDF"))
        self.assertEqual(self.client.get(f"/portal/announcements/{hidden.pk}/list/").status_code, 404)

    def test_modal_never_leaks_another_seniors_record(self):
        post = self.post("Private status", benefit=self.benefit, has_list=True)
        InclusionRecord.objects.create(senior=self.other, announcement=post, updated_by=self.staff)
        response = self.client.get("/portal/announcements/")
        self.assertContains(response, "Hindi kayo kasama sa listahan")
        self.assertNotContains(response, "Other Senior")

    def test_documents_page_shows_two_requirement_columns_without_checkboxes(self):
        self.post("Documents post", benefit=self.benefit, requirements="Senior ID\nPhotocopy")
        response = self.client.get("/portal/documents/")
        self.assertContains(response, "Documents post")
        self.assertContains(response, "Para sa Senior")
        self.assertContains(response, "Para sa Proxy")
        self.assertContains(response, "Authorization letter")
        self.assertContains(response, 'class="requirement-name"')
        self.assertContains(response, 'data-lucide="file-text"')
        self.assertNotContains(response, 'class="reminder-check"')
        self.assertNotContains(response, "proxy-requirements-disclosure")

    def test_documents_page_shows_three_schedule_columns_and_optional_images(self):
        post = self.post(
            "Documents with image", benefit=self.benefit,
            requirements="Senior ID\nPhotocopy",
        )
        reference = AnnouncementRequirementImage.objects.create(
            announcement=post, audience="senior", requirement_text="Senior ID",
            image=SimpleUploadedFile("senior-id.png", b"\x89PNG\r\n\x1a\n", content_type="image/png"),
        )
        response = self.client.get("/portal/documents/")
        self.assertContains(response, "Petsa")
        self.assertContains(response, "Oras")
        self.assertContains(response, "Lugar")
        self.assertContains(response, "9:00 AM")
        self.assertContains(response, "Tingnan ang Larawan", count=1)
        self.assertContains(
            response,
            f'/portal/announcements/{post.pk}/requirements/{reference.pk}/image/',
        )

    def test_requirement_reference_image_is_protected_and_scoped_to_post(self):
        post = self.post("Reference image", benefit=self.benefit, requirements="Senior ID")
        other_post = self.post("Other reference post", benefit=self.benefit, requirements="Senior ID")
        reference = AnnouncementRequirementImage.objects.create(
            announcement=post, audience="senior", requirement_text="Senior ID",
            image=SimpleUploadedFile("senior-id.png", b"\x89PNG\r\n\x1a\n", content_type="image/png"),
        )
        response = self.client.get(
            f"/portal/announcements/{post.pk}/requirements/{reference.pk}/image/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(b"".join(response.streaming_content), b"\x89PNG\r\n\x1a\n")
        self.assertEqual(
            self.client.get(
                f"/portal/announcements/{other_post.pk}/requirements/{reference.pk}/image/"
            ).status_code,
            404,
        )
        post.required_documents = "Different requirement"
        post.save(update_fields=["required_documents"])
        self.assertEqual(
            self.client.get(
                f"/portal/announcements/{post.pk}/requirements/{reference.pk}/image/"
            ).status_code,
            404,
        )

    def test_announcement_modal_keeps_body_visible_and_groups_extra_details(self):
        post = self.post("Modal post", benefit=self.benefit, requirements="Senior ID")
        post.amount = "3000.00"
        post.help_desk_note = "This note must not appear in the modal."
        post.save(update_fields=["amount", "help_desk_note"])
        response = self.client.get("/portal/announcements/")
        self.assertContains(response, "Details for Modal post")
        self.assertContains(response, 'class="announcement-document-grid"')
        self.assertContains(response, "₱3000.00")
        self.assertContains(response, "Tingnan nang mas kaunti")
        self.assertNotContains(response, "This note must not appear in the modal.")

    def test_preference_routes_return_to_new_pages(self):
        response = self.client.post("/language/", {"language": "en", "destination": "announcements"})
        self.assertRedirects(response, "/portal/announcements/")
        response = self.client.post("/portal/text-size/", {"text_size": "110", "destination": "documents"})
        self.assertRedirects(response, "/portal/documents/")
