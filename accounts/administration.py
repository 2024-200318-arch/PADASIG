"""Shared account administration, used by the portal and maintenance UI."""
import secrets
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from .models import Senior, ChangeLog, AdministrativeAudit

ADMINISTRATOR = 'Administrator'
LEGACY_ROLES = ('OSCA Editor', 'OSCA Publisher', 'System Administrator')


def is_administrator(user):
    return bool(user.is_authenticated and user.is_active and user.is_staff and (user.is_superuser or user.groups.filter(name=ADMINISTRATOR).exists()))


def ensure_administrator():
    group, _ = Group.objects.get_or_create(name=ADMINISTRATOR)
    group.permissions.set(Permission.objects.exclude(codename__in=['add_changelog','change_changelog','delete_changelog','add_administrativeaudit','change_administrativeaudit','delete_administrativeaudit']))
    return group


def require_admin(actor):
    if not is_administrator(actor):
        raise PermissionDenied


def account_state(senior):
    if not senior.user.is_active:
        return 'Inactive'
    return 'Active' if senior.onboarding_completed_at else 'Pending setup'


def audit(actor, target, action, fields=()):
    AdministrativeAudit.objects.create(actor=actor, target=target, action=action, details={'fields': list(fields)})
    senior = Senior.objects.filter(user=target).first()
    if senior:
        ChangeLog.objects.create(senior=senior, action=action, details={'staff_id':actor.pk, 'fields':list(fields)})


def lock_administrators():
    # Lock the stable group row to serialize simultaneous last-administrator changes.
    return Group.objects.select_for_update().get(name=ADMINISTRATOR)


def protect_last_administrator(target):
    if is_administrator(target):
        others = get_user_model().objects.filter(is_active=True,is_staff=True).filter(Q(is_superuser=True)|Q(groups__name=ADMINISTRATOR)).exclude(pk=target.pk)
        if not others.exists():
            raise ValidationError('The last active Administrator cannot be deactivated or removed.')


@transaction.atomic
def change_status(actor, target, active):
    require_admin(actor); lock_administrators()
    target = get_user_model().objects.select_for_update().get(pk=target.pk)
    if not active:
        protect_last_administrator(target)
    if target.is_active != active:
        target.is_active = active; target.save(update_fields=['is_active'])
        # Invalidates existing sessions so reactivation cannot revive an old login.
        from django.contrib.sessions.models import Session
        from django.utils import timezone
        for session in Session.objects.filter(expire_date__gte=timezone.now()).iterator():
            if session.get_decoded().get('_auth_user_id') == str(target.pk):
                session.delete()
        audit(actor,target,'account_activated' if active else 'account_deactivated')


@transaction.atomic
def reset_password(actor, target):
    require_admin(actor)
    target = get_user_model().objects.select_for_update().get(pk=target.pk)
    password = secrets.token_urlsafe(18)
    target.set_password(password)
    target.must_change_staff_password = target.is_staff
    target.save(update_fields=['password','must_change_staff_password'])
    Senior.objects.filter(user=target).update(must_change_password=True)
    audit(actor,target,'staff_password_reset')
    return password
