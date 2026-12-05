from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import LoginThrottle
from accounts.security import throttle_key


@transaction.atomic
def _counter_allowed(scope, identifier, limit):
    if limit <= 0:
        return False

    now = timezone.now()
    window = now.replace(minute=0, second=0, microsecond=0)
    counter, _ = LoginThrottle.objects.select_for_update().get_or_create(
        key=throttle_key(scope, identifier),
        defaults={"window_started_at": window, "locked_until": window + timedelta(hours=1)},
    )
    window = timezone.now().replace(minute=0, second=0, microsecond=0)
    if counter.window_started_at < window:
        counter.window_started_at = window
        counter.locked_until = window + timedelta(hours=1)
        counter.failures = 0
    if counter.failures >= limit:
        return False
    counter.failures += 1
    counter.save(update_fields=["window_started_at", "locked_until", "failures"])
    return True


def endpoint_allowed(senior_pk):
    return _counter_allowed("chatbot-account", senior_pk, settings.CHATBOT_ACCOUNT_REQUESTS_PER_HOUR)


def gemini_allowed(senior_pk):
    return (
        _counter_allowed("gemini-account", senior_pk, settings.GEMINI_ACCOUNT_REQUESTS_PER_HOUR)
        and _counter_allowed("gemini-application", "", settings.GEMINI_APPLICATION_REQUESTS_PER_HOUR)
    )
