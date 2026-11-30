from django.conf import settings
from django.core.management.base import BaseCommand

from announcements.dispatch import sync_dispatch
from announcements.models import AnnouncementNotificationDispatch


class Command(BaseCommand):
    help = "Refresh TextBee delivery state for submitted live batches."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        if not settings.SMS_ENABLED:
            self.stdout.write("SMS_ENABLED is false; no provider requests were made.")
            return
        ids = list(
            AnnouncementNotificationDispatch.objects.filter(
                mode=AnnouncementNotificationDispatch.MODE_LIVE,
                provider_batch_id__gt="",
                status__in=[
                    AnnouncementNotificationDispatch.Status.SUBMITTED,
                    AnnouncementNotificationDispatch.Status.PARTIAL_SUCCESS,
                    AnnouncementNotificationDispatch.Status.UNKNOWN,
                ],
            ).order_by("updated_at").values_list("pk", flat=True)[:max(1, options["limit"])]
        )
        for dispatch_id in ids:
            dispatch = sync_dispatch(dispatch_id)
            self.stdout.write(f"Dispatch {dispatch_id}: {dispatch.status}")
