from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import BulkSeniorImport


class Command(BaseCommand):
    help = "Erase expired validated bulk-registration payloads containing personal data."

    def handle(self, *args, **options):
        expired = BulkSeniorImport.objects.filter(
            status=BulkSeniorImport.Status.VALIDATED,
            expires_at__lte=timezone.now(),
        )
        count = expired.update(validated_payload=[], status=BulkSeniorImport.Status.INVALID)
        self.stdout.write(self.style.SUCCESS(f"Purged {count} expired bulk-registration draft(s)."))
