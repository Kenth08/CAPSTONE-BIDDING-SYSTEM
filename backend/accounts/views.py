import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from .mailer import send_branded_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from procurement.permissions import IsAdminOrStaffRole, IsAdminRole

from . import lockout, mfa
from .audit import log_action
from .emails import mail_service_ready, send_verification_email
from .serializers import (
    ChangePasswordSerializer,
    EmailVerifyConfirmSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RoleTokenObtainPairSerializer,
    SupplierRegisterSerializer,
    UserSerializer,
)
from .throttling import (
    EmailVerifyRateThrottle,
    LoginRateThrottle,
    MfaRateThrottle,
    PasswordResetRateThrottle,
    RegisterRateThrottle,
)

User = get_user_model()
logger = logging.getLogger(__name__)


class LoginView(TokenObtainPairView):
    """POST {username, password} -> {access, refresh, user}.

    Rate limited to 5 attempts per 15 minutes per IP to resist brute-force and
    credential-stuffing attacks (overrides the global default throttle)."""

    serializer_class = RoleTokenObtainPairSerializer
    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        # Only a 200 WITH tokens is a completed sign-in; an MFA account is
        # recorded when its code is verified (MfaVerifyView).
        if response.status_code == 200 and "access" in response.data:
            info = response.data.get("user") or {}
            user = User.objects.filter(id=info.get("id")).first()
            log_action(
                request, "auth.login", user=user,
                entity_type="User", entity_id=info.get("id", ""),
                description=f"{info.get('username', '')} logged in.",
            )
        return response


class SupplierRegisterView(generics.CreateAPIView):
    """POST multipart form -> creates a supplier account + profile (pending review).

    The ONLY public sign-up route. A bare /auth/register/ (account with no
    supplier profile) used to exist alongside it; it was unused by the frontend
    and let anyone claim a username equal to a supplier's email, which blocked
    that supplier's real registration — so it was removed (audit item M6).

    Rate limited to 10 per hour per IP — stops scripted mass account creation
    without affecting a real applicant fixing a typo or validation error."""

    queryset = User.objects.all()
    serializer_class = SupplierRegisterSerializer
    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [RegisterRateThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(
            {
                "detail": "Registration submitted. Your account is pending admin verification.",
                # A failed send must not undo the registration, but the applicant
                # needs to know: approval waits on this email (see the sign-in
                # dashboard's Resend Email button).
                "verification_email_sent": serializer.verification_email_sent,
            },
            status=201,
        )


class AdminAssistedSupplierRegisterView(generics.CreateAPIView):
    """POST multipart form -> an Admin registers a supplier on their behalf
    (e.g. the supplier walked into the office with physical documents that
    were scanned/photographed). Goes through the exact same serializer and
    verification gate as self-registration — only who submits the form
    differs, not the resulting record or approval pipeline."""

    queryset = User.objects.all()
    serializer_class = SupplierRegisterSerializer
    # Walk-in registration is front-office work: the Admin or Procurement Staff.
    permission_classes = [IsAdminOrStaffRole]
    parser_classes = [MultiPartParser, FormParser]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(
            {
                "detail": "Supplier registered. Their account is pending admin verification.",
                "verification_email_sent": serializer.verification_email_sent,
            },
            status=201,
        )


class EmailVerifyConfirmView(APIView):
    """POST {uid, token} -> marks the supplier behind that account as
    email-verified. AllowAny because the link itself (mailed only to the
    account's own address) is the credential."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [EmailVerifyRateThrottle]

    def post(self, request):
        serializer = EmailVerifyConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        log_action(request, "auth.email_verified", user=user, entity_type="User", entity_id=user.pk,
                   description=f"{user.username} verified their email address.",
                   notify=[user],
                   notify_message="Your email address is verified. The procurement office can now "
                                  "review your registration.")
        return Response({"detail": "Email verified. Thank you."})


class ResendVerificationEmailView(APIView):
    """POST (authenticated) -> resends the verification link to the caller's
    own address.

    Unlike the password-reset request, a delivery failure IS reported (503):
    the caller is signed in and the address is their own, so there is nothing
    to enumerate, and a false "sent" left suppliers waiting for mail that was
    never delivered."""

    throttle_classes = [EmailVerifyRateThrottle]

    def post(self, request):
        if not send_verification_email(request.user):
            return Response(
                {"detail": "We couldn't send the verification email because our email service is busy. "
                           "Please wait a few minutes and try again. If it still doesn't work, try "
                           "again in a few hours."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"detail": "A verification email has been sent to your address."})


class MeView(APIView):
    """GET the currently authenticated user."""

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ChangePasswordView(APIView):
    """POST {current_password, new_password} -> changes the caller's own password."""

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        was_temporary = request.user.must_change_password
        user = serializer.save()
        log_action(
            request, "auth.password_changed", user=user, entity_type="User", entity_id=user.pk,
            description=f"{user.username} {'replaced their temporary password' if was_temporary else 'changed their password'}.",
            notify=[user],
            notify_message="Your password was changed. If this wasn't you, reset your password "
                           "right away and contact the procurement office.",
        )
        return Response({"detail": "Password changed successfully.",
                         "user": UserSerializer(user).data})


class PasswordResetRequestView(APIView):
    """POST {email} -> emails a one-time reset link if that address has an account.

    Returns the same generic response whether or not the email matches an
    account, so this endpoint can't be used to enumerate registered emails.

    A mail failure is a 503, not that generic response: answering "link sent"
    during an outage left people waiting for an email that was never coming
    (production ran that way, with SMTP refusing every login). The check runs
    before the account lookup, so an outage answers the same for every address.
    A send that fails after the check passed (e.g. the provider refuses the
    sender) is also a 503; that is the one case where the answer depends on the
    account existing, and it can't be triggered at will. Accurate failure
    reporting is worth that narrow exposure."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetRateThrottle]

    GENERIC_RESPONSE = {"detail": "If an account exists for that email, a password reset link has been sent."}
    MAIL_UNAVAILABLE = {
        "detail": "Our email service is busy right now, so no reset link was sent. Your password "
                  "has not changed. Please wait a few minutes and try again. If it still doesn't "
                  "work, try again in a few hours or contact the procurement office."
    }

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        if not mail_service_ready():
            return Response(self.MAIL_UNAVAILABLE, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            frontend = (settings.FRONTEND_URL or "http://localhost:3000").rstrip("/")
            link = f"{frontend}/reset-password?uid={uid}&token={token}"
            try:
                send_branded_mail(
                    user.email,
                    "Reset your E-Procurement password",
                    heading="Reset your password",
                    greeting=f"Hi {user.full_name or user.username},",
                    paragraphs=["We received a request to reset the password for your account. "
                                "Click the button below to choose a new password."],
                    action_url=link,
                    action_label="Reset my password",
                    notes=["This link is valid for 3 days and can be used only once. "
                           "Requesting another link does not cancel this one until a new "
                           "password is set."],
                    footer_note="If you didn't request a password reset, ignore this email: "
                                "your password stays the same.",
                )
            except Exception:
                logger.exception("Failed to send password reset email")
                return Response(self.MAIL_UNAVAILABLE, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            log_action(request, "auth.password_reset_requested", user=user, entity_type="User",
                       entity_id=user.pk, description=f"Password reset link emailed to {user.username}.")

        return Response(self.GENERIC_RESPONSE)


class PasswordResetConfirmView(APIView):
    """POST {uid, token, new_password} -> sets a new password.

    The token is Django's stateless PasswordResetTokenGenerator: it embeds the
    user's pk, password hash and a timestamp, so it expires on its own
    (PASSWORD_RESET_TIMEOUT, 3 days by default) and is invalidated the moment
    the password actually changes — no extra database table or cleanup job."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetRateThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        log_action(
            request, "auth.password_reset", user=user, entity_type="User", entity_id=user.pk,
            description=f"{user.username} reset their password from the emailed link.",
            notify=[user],
            notify_message="Your password was reset using the link sent to your email.",
        )
        return Response({"detail": "Your password has been reset. You can now log in."})


class LogoutView(APIView):
    """POST {refresh} -> blacklists that refresh token so it can't be used again.

    AllowAny because the refresh token itself (not a still-valid access token)
    is the credential proving the caller may invalidate it — this lets logout
    work even if the access token already expired. A missing/invalid/already
    expired token is treated as "already logged out" rather than an error, so
    the frontend's logout button never has to handle a failure case."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh = request.data.get("refresh")
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except TokenError:
                pass
        if getattr(request.user, "is_authenticated", False):
            log_action(
                request, "auth.logout",
                entity_type="User", entity_id=request.user.id,
                description=f"{request.user.username} logged out.",
            )
        return Response(status=status.HTTP_205_RESET_CONTENT)


class UnlockAccountView(APIView):
    """POST /api/auth/users/<id>/unlock/ — an Admin lifts a temporary lockout
    early (see accounts/lockout.py). Audit-logged."""

    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        user = User.objects.filter(pk=pk).first()
        if user is None:
            return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        was_locked = lockout.is_locked(user)
        lockout.unlock(request, user)
        return Response({
            "detail": f"{user.username} is unlocked." if was_locked
            else f"{user.username} was not locked; failed attempts were reset.",
        })


def _issue_tokens(user):
    """The same token pair a password-only login returns."""
    from django.contrib.auth.models import update_last_login

    refresh = RoleTokenObtainPairSerializer.get_token(user)
    update_last_login(None, user)
    return {"refresh": str(refresh), "access": str(refresh.access_token),
            "user": UserSerializer(user).data}


class MfaSetupView(APIView):
    """POST {mfa_token} -> {secret, otpauth_uri, qr} for an account that has
    passed the password step but has not enrolled an authenticator yet."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [MfaRateThrottle]

    def post(self, request):
        user = mfa.user_from_ticket(request.data.get("mfa_token"))
        if user is None:
            return Response({"detail": "Your sign-in expired. Please sign in again."},
                            status=status.HTTP_400_BAD_REQUEST)
        if user.mfa_enabled:
            return Response({"detail": "Two-factor authentication is already set up."},
                            status=status.HTTP_400_BAD_REQUEST)
        secret, uri, qr = mfa.start_enrollment(user)
        return Response({"secret": secret, "otpauth_uri": uri, "qr": qr})


class MfaVerifyView(APIView):
    """POST {mfa_token, code} -> tokens. Completes enrolment on first use (and
    returns the one-time backup codes); afterwards accepts a TOTP code or a
    backup code. Wrong codes count towards the account lockout."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [MfaRateThrottle]

    INVALID = "That code is not valid. Check your authenticator app and try again."

    def post(self, request):
        user = mfa.user_from_ticket(request.data.get("mfa_token"))
        if user is None:
            return Response({"detail": "Your sign-in expired. Please sign in again."},
                            status=status.HTTP_400_BAD_REQUEST)
        if lockout.is_locked(user):
            return Response({"detail": lockout.LOCKED_MESSAGE}, status=status.HTTP_400_BAD_REQUEST)

        code = request.data.get("code", "")
        enrolling = not user.mfa_enabled
        if enrolling:
            method = "totp" if user.mfa_secret and mfa.verify_totp(user, code) else None
        else:
            method = mfa.verify_code(user, code)
        if method is None:
            locked = lockout.record_failure(request, user, user.username, via="mfa")
            return Response({"detail": lockout.LOCKED_MESSAGE if locked else self.INVALID},
                            status=status.HTTP_400_BAD_REQUEST)

        lockout.record_success(user)
        if enrolling:
            user.mfa_enabled = True
            user.save(update_fields=["mfa_enabled"])
        data = _issue_tokens(user)
        if enrolling:
            data["backup_codes"] = mfa.generate_backup_codes(user)
            log_action(request, "auth.mfa_enrolled", user=user, entity_type="User",
                       entity_id=user.pk, description=f"{user.username} set up two-factor authentication.")
        if method == "backup":
            log_action(request, "auth.mfa_backup_code_used", user=user, entity_type="User",
                       entity_id=user.pk, description=f"{user.username} signed in with a backup code.")
        log_action(request, "auth.login", user=user, entity_type="User", entity_id=user.pk,
                   description=f"{user.username} logged in (two-factor).")
        return Response(data)
