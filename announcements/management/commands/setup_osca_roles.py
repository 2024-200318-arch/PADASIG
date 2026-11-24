from django.core.management.base import BaseCommand

from announcements.roles import ensure_osca_groups


class Command(BaseCommand):
    help = "Create or refresh the OSCA Editor, Publisher, and System Administrator groups."

    def handle(self, *args, **options):
        groups = ensure_osca_groups()
        self.stdout.write(self.style.SUCCESS(
            "OSCA roles ready: " + ", ".join(group.name for group in groups)
        ))
