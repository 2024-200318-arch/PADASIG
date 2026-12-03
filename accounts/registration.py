"""Account creation primitives shared by manual and bulk registration."""

from django.contrib.auth import get_user_model
from django.db import transaction

from .models import AdministrativeAudit, ChangeLog, Senior


@transaction.atomic
def create_senior_account(*, actor, data, password=None, audit_details=None):
    values = dict(data)
    email = values.pop("email", "").strip()
    user = get_user_model()(username=f"senior_{values['senior_id']}", email=email)
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.full_clean(exclude=["password"])
    user.save()

    senior = Senior(user=user, **values)
    senior.must_change_password = bool(password)
    senior.onboarding_completed_at = None
    senior.consent_accepted_at = None
    senior.save()

    details = dict(audit_details or {})
    details.setdefault("fields", [])
    AdministrativeAudit.objects.create(
        actor=actor,
        target=user,
        action="account_created",
        details=details,
    )
    ChangeLog.objects.create(
        senior=senior,
        action="account_created",
        details={"staff_id": actor.pk, **details},
    )
    return senior
