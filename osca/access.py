from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied

from accounts.administration import is_administrator

ROLES = ("Administrator",)
can_access_portal = is_administrator


class OSCAMemberRequiredMixin(AccessMixin):
    login_url = "osca:login"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not can_access_portal(request.user):
            raise PermissionDenied("An authorized OSCA staff account is required.")
        request.osca_login_loading = request.session.pop(
            "osca_login_loading_pending", False
        )
        return super().dispatch(request, *args, **kwargs)
