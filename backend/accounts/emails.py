"""Email-verification link generation + delivery.

Uses the same scheme as Django's password-reset tokens (user pk + password
hash + a timestamp, so it self-invalidates once used), but with a distinct
key_salt so a verification link can never be replayed as a password-reset
token and vice versa.
"""

import logging

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import get_connection
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .mailer import send_branded_mail

logger = logging.getLogger(__name__)


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "accounts.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        """The base class hashes `last_login`, which is right for a password
        reset but wrong here: a newly registered supplier is expected to sign in
        before opening the email, and that sign-in silently invalidated the
        link. The address itself is hashed instead, so a link only ever
        confirms the email it was sent to (changing the email voids it), and the
        password hash keeps a reset from leaving old links alive.

        NOTE: links issued before this change no longer validate; the supplier
        resends one from their dashboard.

        The supplier's verified state is hashed too, so a link works ONCE:
        confirming the address changes the hash and every earlier link stops
        validating (it would otherwise stay usable until it expired)."""
        from procurement.models import Supplier  # noqa: PLC0415 - avoid an import cycle

        verified = Supplier.objects.filter(user_id=user.pk, email_verified=True).exists()
        return f"{user.pk}{user.password}{(user.email or '').lower()}{int(verified)}{timestamp}"


email_verification_token = EmailVerificationTokenGenerator()


def mail_service_ready():
    """Can outgoing mail be sent right now? Opens a connection (for SMTP that
    includes logging in) and closes it, sending nothing.

    The password reset request calls this before it looks up the account, so
    wrong credentials or an unreachable server get the same answer for every
    address and can't reveal which ones have accounts. In production the console
    backend counts as "not ready": it only prints the message to the server log."""
    if not settings.DEBUG and settings.EMAIL_BACKEND.endswith("console.EmailBackend"):
        logger.error("Email is not configured: set EMAIL_HOST or BREVO_API_KEY.")
        return False
    try:
        connection = get_connection(fail_silently=False)
        connection.open()
        connection.close()
    except Exception:
        logger.exception("The mail service is not available")
        return False
    return True


def send_verification_email(user):
    """Email a one-time confirmation link to `user`. Best-effort: a failed or
    unconfigured SMTP server must never break registration (mirrors how
    PasswordResetRequestView never lets mail delivery fail the request)."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    frontend = (settings.FRONTEND_URL or "http://localhost:3000").rstrip("/")
    link = f"{frontend}/verify-email?uid={uid}&token={token}"
    try:
        send_branded_mail(
            user.email,
            "Verify your E-Procurement email address",
            heading="Confirm your email address",
            greeting=f"Hi {user.full_name or user.username},",
            paragraphs=[
                "Thank you for registering as a supplier. Please confirm that this email "
                "address belongs to you to complete your registration.",
                "Your account can't be approved by the procurement office until your "
                "email address is confirmed.",
            ],
            action_url=link,
            action_label="Verify my email address",
            notes=["This link is valid for 3 days and can be used only once."],
            footer_note="If you didn't create an account, you can safely ignore this email.",
        )
    except Exception:
        logger.exception("Failed to send verification email to user %s", user.pk)
        return False
    # True = the mail backend accepted it, so the resend button can report
    # a failure instead of always claiming success.
    return True
