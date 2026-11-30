"""Shared account administration, used by the portal and maintenance UI."""
import secrets
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from .models import (
    AdministrativeAudit,
    ChangeLog,
    CorrectionRequest,
    PendingContactChange,
    Proxy,
    Senior,
)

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


def revoke_user_sessions(user_id):
    """Remove every active database session belonging to one user."""
    from django.contrib.sessions.models import Session
    from django.utils import timezone

    for session in Session.objects.filter(expire_date__gte=timezone.now()).iterator():
        try:
            session_user_id = session.get_decoded().get('_auth_user_id')
        except Exception:
            continue
        if session_user_id == str(user_id):
            session.delete()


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
        revoke_user_sessions(target.pk)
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


def deletion_eligibility(actor, target, kind):
    """Return a UI hint only; deletion services repeat every check under lock."""
    permission = 'accounts.delete_senior' if kind == 'senior' else 'accounts.delete_user'
    if not actor.has_perm(permission):
        return False, 'You do not have permission to permanently delete this account.'
    if kind == 'staff':
        if actor.pk == target.pk:
            return False, 'You cannot delete your own account.'
        if target.is_superuser:
            return False, 'Superuser and system maintenance accounts are protected.'
        try:
            protect_last_administrator(target)
        except ValidationError as error:
            return False, error.messages[0]
    return True, ''


def _anonymous_label(kind, reference):
    account_type = 'senior' if kind == 'senior' else 'administrator'
    return f'Deleted {account_type} (ref {str(reference)[:8].upper()})'


def _anonymize_administrative_links(user, label):
    AdministrativeAudit.objects.filter(actor=user).update(actor_label=label)
    AdministrativeAudit.objects.filter(target=user).update(target_label=label)

    from announcements.models import AnnouncementAuditLog
    AnnouncementAuditLog.objects.filter(actor=user).update(actor_label=label)

    # Senior change logs may contain the staff database key in structured metadata.
    for log in ChangeLog.objects.filter(details__staff_id=user.pk).iterator():
        fields = log.details.get('fields', []) if isinstance(log.details, dict) else []
        log.details = {'fields': fields, 'actor_anonymized': True}
        log.save(update_fields=['details'])


def _preserve_django_admin_history(actor, target, label):
    """Snapshot Django admin LogEntry rows before its built-in CASCADE runs."""
    from django.contrib.admin.models import LogEntry

    for entry in LogEntry.objects.filter(user=target).select_related('content_type').iterator():
        AdministrativeAudit.objects.create(
            actor=actor,
            target=target,
            action='django_admin_history_preserved',
            target_label=label,
            details={
                'content_type': str(entry.content_type) if entry.content_type_id else '',
                'object_reference': entry.object_id or '',
                'action_flag': entry.action_flag,
                'change_message': entry.change_message,
                'recorded_at': entry.action_time.isoformat(),
            },
        )


@transaction.atomic
def permanently_delete_senior(actor, senior_pk, confirmation):
    """Delete current identity data while retaining anonymized operational history."""
    require_admin(actor)
    if not actor.has_perm('accounts.delete_senior'):
        raise PermissionDenied('You do not have permission to permanently delete senior accounts.')

    senior = (
        Senior.objects.select_for_update()
        .select_related('user')
        .get(pk=senior_pk)
    )
    if confirmation != senior.senior_id:
        raise ValidationError('Enter the exact Senior ID to confirm permanent deletion.')

    from announcements.models import AnnouncementRead, AnnouncementSMSRecipient, InclusionRecord

    user = get_user_model().objects.select_for_update().get(pk=senior.user_id)
    reference = uuid4()
    label = _anonymous_label('senior', reference)
    picture_name = senior.profile_picture.name if senior.profile_picture else ''
    picture_storage = senior.profile_picture.storage if senior.profile_picture else None

    InclusionRecord.objects.filter(senior=senior).update(senior=None, is_anonymized=True)
    AnnouncementRead.objects.filter(senior=senior).update(senior=None, is_anonymized=True)
    AnnouncementSMSRecipient.objects.filter(senior=senior).update(
        senior=None,
        senior_id_snapshot='',
        full_name='Deleted senior',
        contact_number='',
        normalized_number='',
        is_suppressed=True,
    )
    # Ordinary account activity is not part of the retained audit trail. Remove it
    # inside this transaction; AdministrativeAudit and operational history use
    # separate models and remain preserved below.
    ChangeLog.objects.filter(senior=senior).delete()
    PendingContactChange.objects.filter(senior=senior).delete()
    CorrectionRequest.objects.filter(senior=senior).delete()
    Proxy.objects.filter(senior=senior).delete()

    AdministrativeAudit.objects.create(
        actor=actor,
        target=user,
        action='senior_account_permanently_deleted',
        target_label=label,
        details={'account_type': 'senior', 'account_reference': str(reference), 'result': 'success'},
    )
    _anonymize_administrative_links(user, label)
    revoke_user_sessions(user.pk)
    senior.delete()
    user.delete()

    if picture_name and picture_storage:
        transaction.on_commit(lambda: picture_storage.delete(picture_name))
    return label


@transaction.atomic
def permanently_delete_administrator(actor, user_pk, confirmation):
    """Delete an eligible staff identity without deleting authored operations."""
    require_admin(actor)
    if not actor.has_perm('accounts.delete_user'):
        raise PermissionDenied('You do not have permission to permanently delete administrator accounts.')

    lock_administrators()
    target = get_user_model().objects.select_for_update().get(pk=user_pk, is_staff=True)
    allowed, reason = deletion_eligibility(actor, target, 'staff')
    if not allowed:
        raise ValidationError(reason)
    if confirmation != target.username:
        raise ValidationError('Enter the exact username to confirm permanent deletion.')

    reference = uuid4()
    label = _anonymous_label('administrator', reference)
    _preserve_django_admin_history(actor, target, label)
    AdministrativeAudit.objects.create(
        actor=actor,
        target=target,
        action='administrator_account_permanently_deleted',
        target_label=label,
        details={'account_type': 'administrator', 'account_reference': str(reference), 'result': 'success'},
    )
    _anonymize_administrative_links(target, label)
    revoke_user_sessions(target.pk)
    target.delete()
    return label
