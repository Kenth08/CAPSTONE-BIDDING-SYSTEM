"""Helpers for creating in-app notifications.

Centralising this keeps notification creation consistent across the views and
makes it safe: a notification is only ever addressed to a specific user, and a
failure to notify never breaks the action that triggered it (notifications are
best-effort, the business transition is what matters).
"""

import logging

from django.contrib.auth import get_user_model

from .models import Notification

logger = logging.getLogger(__name__)
User = get_user_model()


def email_user(user, subject, message):
    """Best-effort email alongside an in-app notification, for events a
    supplier needs to know about even if they don't have the dashboard open
    (bid results, qualification decisions). Never raises — a failed or
    unconfigured SMTP server must never break the action that triggered it."""
    if not getattr(user, "email", None):
        return
    try:
        from accounts.mailer import frontend_url, send_branded_mail  # noqa: PLC0415

        send_branded_mail(
            user.email,
            subject,
            heading=subject,
            greeting=f"Hi {user.full_name or user.username},",
            paragraphs=[message],
            action_url=f"{frontend_url()}/login",
            action_label="Open your dashboard",
            footer_note="You received this because you have an account in the system.",
        )
    except Exception:  # pragma: no cover - email must never break the flow
        logger.exception("Failed to email user %s: %s", user.pk, subject)


def notify_users(users, message, link=""):
    """Create one notification per user. `users` may be a queryset or iterable.

    Skips falsy entries (e.g. a supplier with no linked account) and de-duplicates
    so a user is never notified twice for the same event.
    """
    seen = set()
    objs = []
    for user in users:
        if not user or user.pk in seen:
            continue
        seen.add(user.pk)
        objs.append(Notification(user=user, message=message[:300], link=link[:200]))
    if not objs:
        return
    try:
        Notification.objects.bulk_create(objs)
    except Exception:  # pragma: no cover - notifications must never break the flow
        logger.exception("Failed to create notifications: %s", message)


def notify_role(role, message, link=""):
    """Notify every active user with the given role (e.g. all admins, all heads)."""
    notify_users(User.objects.filter(role=role, is_active=True), message, link)


def notify_admins(message, link=""):
    """The procurement office: Admins and Procurement Staff. Staff do the
    preparation work these messages are about; the Admin oversees it. Links
    point at /admin/...; the Staff dashboard maps them to its own pages."""
    notify_users(
        User.objects.filter(role__in=[User.Role.ADMIN, User.Role.STAFF], is_active=True), message, link)


def notify_heads(message, link=""):
    notify_role(User.Role.HEAD, message, link)


def notify_staff(message, link=""):
    notify_role(User.Role.STAFF, message, link)


def notify_bac_members(message, link=""):
    """Every member holding an active seat on the BAC Committee."""
    from .models import BACMembership  # noqa: PLC0415

    users = [m.user for m in BACMembership.objects.filter(active=True, user__is_active=True).select_related("user")]
    notify_users(users, message, link)


def notify_supplier(supplier, message, link="", email_subject=None):
    """Notify the account behind a supplier profile, if it has one.

    Pass `email_subject` to also email this message — reserved for events the
    supplier needs to know about even if they never open the dashboard (bid
    results, qualification decisions); routine notices stay in-app only."""
    user = getattr(supplier, "user", None)
    if not user:
        return
    notify_users([user], message, link)
    if email_subject:
        email_user(user, email_subject, message)
