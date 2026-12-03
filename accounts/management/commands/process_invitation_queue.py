import time

from django.core.management.base import BaseCommand

from accounts.invitations import claim_next_invitation, deliver_invitation


class Command(BaseCommand):
    help = "Deliver queued PADASIG senior account invitations."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)
        parser.add_argument("--watch", action="store_true")
        parser.add_argument("--poll-seconds", type=float, default=5.0)

    def handle(self, *args, **options):
        processed = 0
        while options["watch"] or processed < options["limit"]:
            invitation = claim_next_invitation()
            if invitation is None:
                if not options["watch"]:
                    break
                time.sleep(max(options["poll_seconds"], 0.5))
                continue
            delivered = deliver_invitation(invitation)
            processed += 1
            state = "sent" if delivered else "failed"
            self.stdout.write(f"Invitation {invitation.pk}: {state}")
        self.stdout.write(self.style.SUCCESS(f"Processed {processed} invitation(s)."))
