from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from accounts.administration import ensure_administrator, LEGACY_ROLES


class Command(BaseCommand):
    help = 'Consolidate legacy administrative memberships into Administrator.'

    @transaction.atomic
    def handle(self, *args, **options):
        group = ensure_administrator()
        legacy = list(Group.objects.filter(name__in=LEGACY_ROLES))
        users = get_user_model().objects.filter(is_staff=True, groups__in=legacy).distinct()
        for user in users:
            user.groups.add(group); user.groups.remove(*legacy)
        self.stdout.write(self.style.SUCCESS('Administrator role ready. Existing records and ownership preserved.'))
