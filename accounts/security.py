from datetime import timedelta
from django.conf import settings
from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from .models import LoginThrottle
from .validators import normalize_senior_id


def senior_setup_destination(senior):
    if senior.must_change_password:
        return "accounts:password"
    if senior.onboarding_completed_at is None:
        return "accounts:onboarding"
    if senior.consent_accepted_at is None:
        return "accounts:consent"
    return "accounts:portal"


def throttle_key(kind, value):
    return salted_hmac("padasig-login", f"{kind}:{value}", algorithm="sha256").hexdigest()


def authenticate_senior(request, senior_id, password):
    return authenticate_with_throttle(
        request, "id", normalize_senior_id(senior_id),
        senior_id=senior_id, password=password,
    )


def authenticate_with_throttle(request, kind, identifier, **credentials):
    """Reuse locked database counters for senior and staff authentication."""
    now = timezone.now()
    window = timedelta(seconds=settings.LOGIN_LOCK_SECONDS)
    id_key = throttle_key(kind, identifier)
    keys = sorted([id_key, throttle_key("ip", request.META.get("REMOTE_ADDR", "unknown"))])
    with transaction.atomic():
        for key in keys:
            LoginThrottle.objects.get_or_create(key=key, defaults={"window_started_at": now})
        counters = list(LoginThrottle.objects.select_for_update().filter(key__in=keys).order_by("key"))
        if any(row.locked_until and row.locked_until > now for row in counters):
            return None
        for row in counters:
            if now - row.window_started_at >= window:
                row.failures, row.locked_until, row.window_started_at = 0, None, now
        user = authenticate(request, **credentials)
        for row in counters:
            if user is None:
                row.failures += 1
                if row.failures >= settings.LOGIN_FAILURE_LIMIT:
                    row.locked_until = now + window
            elif row.key == id_key:
                row.failures, row.locked_until = 0, None
            row.save()
        return user
