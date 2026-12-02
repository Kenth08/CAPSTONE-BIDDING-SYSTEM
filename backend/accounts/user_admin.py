"""Account management for the Admin (separation of duties, docs/BAC_ROLES_PLAN.md).

The Admin creates and deactivates the accounts of the procuring entity's
people: Procurement Staff, BAC Committee members and the Head. It can't create
another Admin (that stays a deliberate, out-of-band act through the Django
admin or the seed command), can't create suppliers (they register themselves
and go through verification), and can't change anyone's role afterwards: a
person who changes job gets a new account, so the history of the old one stays
attributed to the role it had.

Accounts are deactivated, never deleted, so evaluations, votes and the audit
log keep pointing at a real person.

Credentials: the Admin never chooses or sees the password. The system generates
a random temporary password, emails it to the new account's address with a
branded template, and marks the account `must_change_password`. Until the
person replaces it they can only change their password
(accounts/authentication.py), and the temporary password stops working after
TEMP_PASSWORD_HOURS (72 by default). Changing or resetting the password clears
both, so the emailed password is useless afterwards. If the email is lost or
the password expired, the Admin sends a new one (resend-credentials).
"""
import logging
import secrets
import string
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from procurement.permissions import IsAdminRole

from .audit import log_action
from .mailer import frontend_url, send_branded_mail
from .names import apply_name, resolve_name

logger = logging.getLogger(__name__)
User = get_user_model()

# Unambiguous characters only (no 0/O, 1/l/I), so a password copied by hand
# from the email still works.
_TEMP_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
_TEMP_SYMBOLS = "!@#$%*?"


def temp_password_lifetime():
    return timedelta(hours=int(getattr(settings, "TEMP_PASSWORD_HOURS", 72)))


def generate_temporary_password(user=None, length=14):
    """A random password that passes the configured validators: mixed-case
    letters, digits and a symbol, from the OS's secure random source."""
    while True:
        body = [secrets.choice(_TEMP_ALPHABET) for _ in range(length - 2)]
        body.insert(secrets.randbelow(len(body) + 1), secrets.choice(_TEMP_SYMBOLS))
        body.insert(secrets.randbelow(len(body) + 1), secrets.choice("23456789"))
        candidate = "".join(body)
        if not (any(c.islower() for c in candidate) and any(c.isupper() for c in candidate)):
            continue
        try:
            validate_password(candidate, user=user)
        except DjangoValidationError:
            continue
        return candidate


def issue_temporary_password(user):
    """Give `user` a new temporary password, require a change at next sign-in,
    and email the credentials. Returns True when the mail was accepted.

    The password is saved before the email is sent and never returned to the
    caller, so the Admin can't see it; a failed send is fixed by sending again."""
    password = generate_temporary_password(user)
    user.set_password(password)
    user.must_change_password = True
    user.temp_password_expires_at = timezone.now() + temp_password_lifetime()
    user.save(update_fields=["password", "must_change_password", "temp_password_expires_at"])
    hours = int(temp_password_lifetime().total_seconds() // 3600)
    try:
        send_branded_mail(
            user.email,
            "Your E-Procurement account is ready",
            heading="Your account has been created",
            greeting=f"Hi {user.full_name or user.username},",
            paragraphs=[
                f"The system administrator created a {user.get_role_display()} account for you. "
                "Use the temporary credentials below to sign in.",
                "For your security you will be asked to choose a new password the first time "
                "you sign in. You can't use the rest of the system until you do.",
            ],
            details=[("Username", user.username), ("Email", user.email),
                     ("Temporary password", password)],
            action_url=f"{frontend_url()}/login",
            action_label="Sign in and set my password",
            notes=[f"The temporary password expires in {hours} hours and stops working as soon "
                   "as you set your own. If it has expired, use Forgot password on the sign-in "
                   "page or ask the administrator to send a new one."],
            footer_note="If you weren't expecting this account, contact the procurement office.",
        )
    except Exception:
        logger.exception("Failed to email temporary credentials to user %s", user.pk)
        return False
    return True

# The roles the Admin may create through this endpoint.
MANAGED_ROLES = (User.Role.STAFF, User.Role.BAC, User.Role.HEAD)


class ManagedUserSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    bac_position = serializers.SerializerMethodField()
    locked = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "full_name", "first_name", "middle_name", "last_name",
                  "role", "role_label", "is_active",
                  "mfa_enabled", "last_login", "date_joined", "bac_position", "locked",
                  "must_change_password", "temp_password_expires_at"]
        read_only_fields = ["id", "full_name", "is_active", "mfa_enabled", "last_login", "date_joined",
                            "must_change_password", "temp_password_expires_at"]

    def get_bac_position(self, user):
        seat = next((m for m in user.bac_memberships.all() if m.active), None)
        return seat.get_position_display() if seat else ""

    def get_locked(self, user):
        from . import lockout  # noqa: PLC0415

        return lockout.is_locked(user)

    def validate_username(self, value):
        value = value.strip()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That username is already taken.")
        return value

    def validate_email(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("An email address is required.")
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Another account already uses this email address.")
        return value

    def validate_role(self, value):
        if value not in MANAGED_ROLES:
            raise serializers.ValidationError(
                "Choose Procurement Staff, BAC Committee or Head. Admin accounts can't be created "
                "here, and suppliers register themselves.")
        return value

    def validate(self, attrs):
        if self.instance is None:
            attrs["_name"] = resolve_name(self.initial_data)
        return attrs

    def create(self, validated_data):
        """The password is generated and emailed by the view
        (issue_temporary_password); until then the account can't sign in."""
        resolved = validated_data.pop("_name")
        for key in ("first_name", "middle_name", "last_name"):
            validated_data.pop(key, None)
        user = User(**validated_data)
        apply_name(user, resolved)
        user.set_unusable_password()
        user.save()
        return user


class ManagedUserUpdateSerializer(serializers.ModelSerializer):
    """What the Admin may change on an existing account: name and email, and
    whether it is active. Never the role, the username or the password."""

    class Meta:
        model = User
        fields = ["first_name", "middle_name", "last_name", "email", "is_active"]

    def validate_email(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("An email address is required.")
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("Another account already uses this email address.")
        return value


def _managed_users():
    return (User.objects.filter(role__in=[*MANAGED_ROLES, User.Role.ADMIN])
            .prefetch_related("bac_memberships").order_by("-date_joined", "-id"))  # newest account first


class ManagedUserListCreateView(generics.ListCreateAPIView):
    """GET the procuring entity's accounts (Admin, Staff, BAC, Head);
    POST {username, email, full_name, role, password} to create one."""

    permission_classes = [IsAdminRole]
    serializer_class = ManagedUserSerializer

    def get_queryset(self):
        return _managed_users()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        emailed = issue_temporary_password(user)
        log_action(request, "user.created", entity_type="User", entity_id=user.pk,
                   description=f"Created {user.get_role_display()} account {user.username}; "
                               f"temporary password {'emailed' if emailed else 'NOT emailed (send failed)'}.")
        data = dict(ManagedUserSerializer(user).data)
        data["credentials_emailed"] = emailed
        return Response(data, status=status.HTTP_201_CREATED)


class ManagedUserDetailView(generics.RetrieveUpdateAPIView):
    """PATCH {full_name?, email?, is_active?} on a Staff, BAC or Head account."""

    permission_classes = [IsAdminRole]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return _managed_users()

    def get_serializer_class(self):
        return ManagedUserSerializer if self.request.method == "GET" else ManagedUserUpdateSerializer

    def partial_update(self, request, *args, **kwargs):
        user = self.get_object()
        if user.role not in MANAGED_ROLES:
            return Response({"detail": "Admin accounts are managed outside this page."},
                            status=status.HTTP_403_FORBIDDEN)
        serializer = ManagedUserUpdateSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        deactivating = user.is_active and serializer.validated_data.get("is_active") is False
        if deactivating and user.bac_memberships.filter(active=True).exists():
            return Response(
                {"detail": "This person still holds a seat on the BAC Committee. End their "
                           "designation first, then deactivate the account."},
                status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            serializer.save()
            resolved = resolve_name(request.data, required=False)
            if resolved is not None:
                apply_name(user, resolved)
                user.save(update_fields=["first_name", "middle_name", "last_name", "full_name"])
        changed = ", ".join(sorted(serializer.validated_data)) or "nothing"
        log_action(request, "user.deactivated" if deactivating else "user.updated",
                   entity_type="User", entity_id=user.pk,
                   description=f"{'Deactivated' if deactivating else 'Updated'} {user.username} ({changed}).")
        return Response(ManagedUserSerializer(user).data)


class ResendCredentialsView(APIView):
    """POST /api/auth/users/<id>/resend-credentials/ — generate and email a new
    temporary password (the old one stops working at once). For a lost email,
    an expired temporary password, or a person locked out of a Staff, BAC or
    Head account."""

    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        user = User.objects.filter(pk=pk, role__in=MANAGED_ROLES).first()
        if user is None:
            return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        if not user.is_active:
            return Response({"detail": "Reactivate the account before sending new credentials."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not user.email:
            return Response({"detail": "Add an email address to this account first."},
                            status=status.HTTP_400_BAD_REQUEST)
        emailed = issue_temporary_password(user)
        log_action(request, "user.credentials_sent", entity_type="User", entity_id=user.pk,
                   status="success" if emailed else "failed",
                   description=f"New temporary password for {user.username} "
                               f"{'emailed' if emailed else 'could not be emailed'}.")
        if not emailed:
            return Response(
                {"detail": "The new temporary password could not be emailed, and the previous one "
                           "no longer works. Check the email settings and try again.",
                 "credentials_emailed": False},
                status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"detail": f"New sign-in details were emailed to {user.email}.",
                         "credentials_emailed": True})
