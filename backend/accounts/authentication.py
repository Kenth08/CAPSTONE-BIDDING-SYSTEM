"""JWT authentication that enforces a required password change.

An account the Admin created signs in with a generated temporary password
(accounts/user_admin.py) and has `must_change_password` set. Until the person
chooses their own password, every API call except the few below answers 403
with code "password_change_required", and the frontend shows only the
change-password screen. This is enforced here, on the server, so it can't be
skipped by typing a dashboard URL.

It is an authentication class (not a permission) so it applies to every view,
including views that set their own permission_classes.
"""

from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication

# URL names (accounts/urls.py, procurement/urls.py) still allowed during a
# required password change.
ALLOWED_DURING_PASSWORD_CHANGE = frozenset({
    "change-password",
    "me",
    "logout",
    "request-outcome",
})


class PasswordChangeRequired(exceptions.PermissionDenied):
    default_detail = "You must change your temporary password before using the system."
    default_code = "password_change_required"


class EnforcedJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        if getattr(user, "must_change_password", False):
            match = getattr(request, "resolver_match", None)
            if match is None or match.url_name not in ALLOWED_DURING_PASSWORD_CHANGE:
                raise PasswordChangeRequired()
        return user, token
