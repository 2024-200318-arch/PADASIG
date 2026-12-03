import hashlib
import hmac
import time

from django.conf import settings
from django.core.cache import cache


def _counter_allowed(key, limit, window_seconds=3600):
    bucket = int(time.time() // window_seconds)
    cache_key = f"padasig-chatbot:{key}:{bucket}"
    if cache.add(cache_key, 1, timeout=window_seconds + 60):
        return True
    try:
        return cache.incr(cache_key) <= limit
    except ValueError:
        cache.set(cache_key, 1, timeout=window_seconds + 60)
        return True


def endpoint_allowed(senior_pk):
    digest = hmac.new(
        settings.SECRET_KEY.encode(), str(senior_pk).encode(), hashlib.sha256
    ).hexdigest()[:20]
    return _counter_allowed(f"account:{digest}", settings.CHATBOT_ACCOUNT_REQUESTS_PER_HOUR)


def gemini_allowed(senior_pk):
    digest = hmac.new(
        settings.SECRET_KEY.encode(), str(senior_pk).encode(), hashlib.sha256
    ).hexdigest()[:20]
    return (
        _counter_allowed(f"gemini-account:{digest}", settings.GEMINI_ACCOUNT_REQUESTS_PER_HOUR)
        and _counter_allowed("gemini-application", settings.GEMINI_APPLICATION_REQUESTS_PER_HOUR)
    )

