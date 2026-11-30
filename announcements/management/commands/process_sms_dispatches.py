from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from announcements.dispatch import process_dispatch
from announcements.models import AnnouncementNotificationDispatch


class Command(BaseCommand):
    help = "Submit due, explicitly confirmed TextBee SMS outbox records."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=20)

    def handle(self, *args, **options):
        if not settings.SMS_ENABLED:
            self.stdout.write("SMS_ENABLED is false; no provider requests were made.")
            return
        ids = list(
            AnnouncementNotificationDispatch.objects.filter(
                mode=AnnouncementNotificationDispatch.MODE_LIVE,
                status=AnnouncementNotificationDispatch.Status.QUEUED,
                announcement__removed_at__isnull=True,
                announcement__publish_date__lte=timezone.localdate(),
            ).order_by("created_at").values_list("pk", flat=True)[:max(1, options["limit"])]
        )
        for dispatch_id in ids:
            dispatch = process_dispatch(dispatch_id)
            self.stdout.write(f"Dispatch {dispatch_id}: {dispatch.status}")

