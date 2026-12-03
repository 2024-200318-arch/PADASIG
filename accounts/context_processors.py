from django.conf import settings
from django.utils import translation


SENIOR_AUTH_PATHS = {"/login/", "/help/password/"}


def senior_auth_context(request):
    """Shared, non-auth display values for the two public senior auth pages."""
    language = request.session.get("portal_language", "en")
    if request.path in SENIOR_AUTH_PATHS and language in {"en", "fil"}:
        translation.activate(language)
    return {
        "OSCA_HELP_DESK_PHONE": settings.OSCA_HELP_DESK_PHONE,
        "OSCA_HELP_DESK_EXT": settings.OSCA_HELP_DESK_EXT,
        "OSCA_HELP_DESK_DISPLAY": settings.HELP_DESK_NUMBER,
        "OSCA_HELP_DESK_TEL": f"tel:{settings.OSCA_HELP_DESK_TEL},{settings.OSCA_HELP_DESK_EXT}",
    }
