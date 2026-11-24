from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Proxy, Senior
from announcements.models import Announcement, AnnouncementRead, AnnouncementRequirementImage, InclusionRecord
from announcements.services import parse_senior_ids, sync_inclusion_records
from benefits.models import Benefit

DEMO_NAME = "Lourdes M. Santos"
PROGRAMS = ["Pamaskong Handog", "Senior Wellness Support", "Birthday Incentive",
            "Senior Social Pension", "Pasig City Local Senior Pension"]
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"

# These fields mirror the future staff form. The fictional PDF contains only
# names and clusters. A future upload flow must preview and match Senior IDs on
# the server before it creates InclusionRecord rows.
POSTS = [
    {"title": "Paalala: Suriin ang Inyong Impormasyon", "legacy_title": "Pamaskong Handog: Paalala",
     "program": None, "post_type": "reminder", "published": date(2026, 11, 20),
     "body": "Suriin kung tama ang pangalan at contact details sa inyong OSCA record bago ang huling araw. Para sa pagwawasto ng read-only na impormasyon, makipag-ugnayan sa OSCA Help Desk.",
     "deadline": date(2026, 11, 30), "poster": "check-information.svg"},
    {"title": "Senior Social Pension Payout", "program": "Senior Social Pension", "post_type": "main",
     "published": date(2026, 11, 18), "payout": date(2026, 12, 5), "poster": "social-pension.svg",
     "body": "Inilathala na ang iskedyul para sa Senior Social Pension. Dumating sa itinakdang oras at dalhin ang kumpletong dokumento.",
     "venue": "Demo Community Hall", "amount": Decimal("3000.00"), "show_list": True,
     "list_csv": "demo-qualified-seniors.csv",
     "requirements": "Orihinal na Senior Citizen ID\nDalawang photocopy ng ID\nItim o asul na ballpen",
     "proxy": "Authorization letter na pirmado ng senior\nValid government ID ng proxy",
     "help": "Kung may hindi tugma sa tala, tumawag sa OSCA Help Desk bago pumunta."},
    {"title": "Local Senior Pension Schedule", "program": "Pasig City Local Senior Pension", "post_type": "main",
     "published": date(2026, 11, 15), "payout": date(2026, 12, 12), "poster": "local-pension.svg",
     "body": "Narito ang demo schedule para sa Local Senior Pension. Ang listahan ay para lamang sa internal verification sa halimbawang ito.",
     "venue": "Demo Barangay Covered Court", "amount": Decimal("2500.00"),
     "requirements": "Orihinal na Senior Citizen ID\nPhotocopy ng Senior Citizen ID",
     "proxy": "Authorization letter\nID ng senior at proxy"},
    {"title": "Birthday Incentive", "program": "Birthday Incentive", "post_type": "main",
     "published": date(2026, 11, 12), "payout": date(2026, 12, 18), "poster": "birthday-incentive.svg",
     "body": "Tingnan ang demo listahan at ihanda ang dokumentong kailangan para sa Birthday Incentive.",
     "venue": "Demo OSCA Service Desk", "amount": Decimal("1000.00"),
     "requirements": "Orihinal na Senior Citizen ID\nPhotocopy ng birth certificate",
     "proxy": "Authorization letter\nValid government ID ng proxy",
     "help": "Kung nakalista kayo sa PDF ngunit hindi ito lumalabas sa portal, makipag-ugnayan sa Help Desk."},
    {"title": "Senior Wellness Support", "program": "Senior Wellness Support", "post_type": "main",
     "published": date(2026, 11, 8), "payout": date(2026, 12, 20), "poster": "wellness.svg",
     "body": "Magdala ng Senior Citizen ID para sa demo wellness support activity.",
     "venue": "Demo Health Center", "requirements": "Orihinal na Senior Citizen ID",
     "proxy": "Hindi maaaring kunin sa pamamagitan ng proxy"},
    {"title": "Pamaskong Handog 2026", "program": "Pamaskong Handog", "post_type": "main",
     "published": date(2026, 11, 2), "payout": date(2026, 12, 22), "poster": "holiday-reminder.svg",
     "body": "Paalala para sa demo Pamaskong Handog: ihanda ang inyong ID at sundin ang iskedyul ng barangay.",
     "venue": "Demo Community Hall", "amount": Decimal("3000.00"),
     "requirements": "Orihinal na Senior Citizen ID\nDalawang photocopy ng ID",
     "proxy": "Authorization letter na pirmado ng senior\nValid government ID ng proxy"},
]

REFERENCE_IMAGES = {
    "Senior Social Pension Payout": [
        ("senior", "Orihinal na Senior Citizen ID", "demo-senior-id.png"),
        ("senior", "Itim o asul na ballpen", "demo-ballpen.png"),
        ("proxy", "Authorization letter na pirmado ng senior", "demo-authorization-letter.png"),
    ],
    "Local Senior Pension Schedule": [
        ("senior", "Orihinal na Senior Citizen ID", "demo-senior-id.png"),
    ],
}


class Command(BaseCommand):
    help = "Create or refresh fictional PADASIG development records without duplicates."

    def add_arguments(self, parser):
        parser.add_argument("--demo-no-active", action="store_true", help="Move only these demo payouts into the past; rerun normally to restore.")
        parser.add_argument("--relative-dates", action="store_true", help="Shift demo dates together so November 20, 2026 becomes today.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo is for DEBUG=True local development only.")
        User = get_user_model()
        author, created = User.objects.get_or_create(username="demo_seed_staff", defaults={"is_staff": True})
        if created:
            author.set_unusable_password()
            author.save()
        if not author.is_staff or hasattr(author, "senior"):
            raise CommandError("demo_seed_staff conflicts with an existing account.")
        programs = {name: Benefit.objects.get_or_create(name=name, defaults={"description": "Fictional demo program."})[0]
                    for name in PROGRAMS}
        senior_id = "10001"
        username = f"demo_senior_{senior_id}"
        existing = Senior.objects.filter(senior_id=senior_id).select_related("user").first()
        if existing and existing.user.username != username:
            raise CommandError(f"Senior ID {senior_id} already belongs to a non-demo account; no changes committed.")
        user, new_user = User.objects.get_or_create(username=username)
        if new_user:
            user.set_password(settings.DEMO_PASSWORD)
            user.save()
        if user.is_staff:
            raise CommandError(f"{username} conflicts with a staff account.")
        senior, _ = Senior.objects.get_or_create(senior_id=senior_id, defaults={
            "user": user, "full_name": DEMO_NAME, "date_of_birth": date(1950, 3, 12),
            "barangay": "Demo Barangay A", "benefit_category": "Demo registered senior",
            "address_details": "Demo address only", "mobile_number": "09XX-XXX-XXXX",
            "must_change_password": True, "onboarding_completed_at": None,
        })
        if senior.user_id != user.pk:
            raise CommandError("Demo account/profile conflict; no changes committed.")
        Proxy.objects.get_or_create(senior=senior, defaults={
            "name": "Ana P. Navarro", "mobile_number": "09XX-XXX-XXXX", "consent_on_file": True})

        today = timezone.localdate()
        shift = today - date(2026, 11, 20) if options["relative_dates"] else timedelta()
        posts = []
        for fixture in POSTS:
            titles = [fixture["title"]]
            if fixture.get("legacy_title"):
                titles.append(fixture["legacy_title"])
            post = Announcement.objects.filter(created_by=author, title__in=titles).first()
            if post is None:
                post = Announcement(created_by=author, title=fixture["title"])
            payout = fixture.get("payout")
            post.title = fixture["title"]
            post.benefit = programs.get(fixture["program"])
            post.post_type = fixture["post_type"]
            post.body = fixture["body"]
            post.publish_date = fixture["published"] + shift
            post.payout_date = today - timedelta(days=1) if payout and options["demo_no_active"] else (payout + shift if payout else None)
            post.payout_start_time = time(8) if payout else None
            post.payout_end_time = time(11) if payout else None
            post.amount = fixture.get("amount")
            post.venue = fixture.get("venue", "")
            post.deadline = fixture.get("deadline") + shift if fixture.get("deadline") else None
            post.required_documents = fixture.get("requirements", "")
            post.proxy_requirements = fixture.get("proxy", "")
            post.help_desk_note = fixture.get("help", "")
            post.show_list_to_seniors = fixture.get("show_list", False)
            if not fixture.get("list_csv"):
                post.list_file = ""
            post.is_published = True
            post.save()
            poster_path = FIXTURES / "posters" / fixture["poster"]
            if Path(post.photo.name).name != poster_path.name:
                with poster_path.open("rb") as source:
                    post.photo.save(poster_path.name, File(source), save=True)
            if fixture.get("list_csv"):
                csv_path = FIXTURES / fixture["list_csv"]
                if Path(post.list_file.name).name != csv_path.name:
                    with csv_path.open("rb") as source:
                        post.list_file.save(csv_path.name, File(source), save=True)
            if fixture.get("show_list") and not post.pdf_file:
                pdf_path = FIXTURES / "demo-qualified-seniors.pdf"
                with pdf_path.open("rb") as source:
                    post.pdf_file.save(f"{post.pk}-demo-qualified-seniors.pdf", File(source), save=True)
            for audience, requirement_text, filename in REFERENCE_IMAGES.get(post.title, []):
                reference = AnnouncementRequirementImage.objects.filter(
                    announcement=post, audience=audience, requirement_text=requirement_text,
                ).first()
                if reference is None:
                    reference = AnnouncementRequirementImage(
                        announcement=post, audience=audience, requirement_text=requirement_text,
                    )
                image_path = FIXTURES / "requirement-references" / filename
                if Path(reference.image.name).name != filename:
                    with image_path.open("rb") as source:
                        reference.image.save(filename, File(source), save=True)
            posts.append(post)

        # Reset only seed-owned relationships so rerunning the command produces
        # the documented demo states without touching staff-created records.
        demo_post_ids = [post.pk for post in posts]
        InclusionRecord.objects.filter(senior=senior, announcement_id__in=demo_post_ids).delete()
        AnnouncementRead.objects.filter(senior=senior, announcement_id__in=demo_post_ids).delete()
        for post in posts:
            if post.list_file:
                with post.list_file.open("rb") as source:
                    sync_inclusion_records(post, parse_senior_ids(source), author)
        for post_index in (4, 5):
            AnnouncementRead.objects.get_or_create(senior=senior, announcement=posts[post_index])

        self.stdout.write(self.style.SUCCESS(
            "Demo ready: 1 managed senior, 5 benefits, 6 announcements, 1 proxy. Existing passwords were preserved."))
        self.stdout.write("The private Social Pension CSV includes the managed demo senior; 2 older posts are viewed.")
        self.stdout.write("Open /portal/ after senior login. Create your own staff administrator with: python manage.py createsuperuser")
