from django.contrib.auth.forms import AuthenticationForm
from accounts.security import authenticate_with_throttle
from .access import can_access_portal


class OSCAAuthenticationForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Unable to sign in. Check your staff username and password. After repeated attempts, wait 15 minutes and try again.",
    }

    def clean(self):
        username = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")
        if username is not None and password:
            self.user_cache = authenticate_with_throttle(
                self.request, "staff-username", username,
                username=username, password=password,
            )
            if self.user_cache is None or not can_access_portal(self.user_cache):
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data
