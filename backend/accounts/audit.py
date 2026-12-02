"""Audit logging helper.

`log_action` records one significant action in the AuditLog table. Call it from
a view *after* the action has succeeded. It deliberately swallows every
exception: auditing is a side effect, and a failure to record it must never turn
a successful operation into an error for the user.
"""
import ipaddress
import logging

from django.conf import settings

from .models import AuditLog

logger = logging.getLogger(__name__)


def get_client_ip(request):
    """The client IP, using the same trust rule as the rate limits.

    The leftmost X-Forwarded-For entry is whatever the client chose to send, so
    trusting it let anyone write a fake IP into the audit log. Only the entries
    appended by our own proxies (settings.TRUSTED_PROXY_COUNT of them, counted
    from the right) can be believed. Returns None for anything that isn't a
    valid IP address, so a garbage header can't break the audit write."""
    if request is None:
        return None
    proxies = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if proxies and forwarded:
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        candidate = hops[-min(proxies, len(hops))] if hops else ""
    else:
        candidate = request.META.get("REMOTE_ADDR", "")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


# Module shown in the Activity Logs page, from the action's prefix.
MODULES = {
    "auth": "Authentication",
    "user": "User Management",
    "supplier": "Supplier Management",
    "category": "Supplier Management",
    "project": "Procurement Projects",
    "bid": "Bidding",
    "award": "Awards",
    "bac": "BAC Committee",
    "blockchain": "Blockchain",
    "commitment": "Blockchain",
    "file": "Documents",
    "system": "System",
}

# Status, from the action's name, when the caller doesn't give one.
_FAILED_MARKERS = ("_failed", "failed")
_DENIED_MARKERS = ("denied", "_blocked", "_refused", "mismatch", "uncertain")


def module_for(action):
    prefix = (action or "").split(".", 1)[0]
    return MODULES.get(prefix, prefix.replace("_", " ").title() or "System")


def status_for(action):
    name = (action or "").split(".", 1)[-1]
    if name.endswith(_FAILED_MARKERS):
        return "failed"
    if any(m in name for m in _DENIED_MARKERS):
        return "denied"
    return "success"


def log_action(request, action, *, entity_type="", entity_id="", description="", user=None,
               status=None, notify=None, notify_message=None, notify_link=""):
    """Record one audit entry. Never raises.

    user defaults to request.user (when authenticated); pass it explicitly for
    flows where request.user isn't set yet, such as login.

    `notify` (users) turns the entry into an in-app notification too, with
    `notify_message` or the description as its text: the activity log and the
    notification bell then show the same event."""
    try:
        if user is None and request is not None:
            candidate = getattr(request, "user", None)
            if candidate is not None and getattr(candidate, "is_authenticated", False):
                user = candidate
        AuditLog.objects.create(
            user=user,
            user_role=(getattr(user, "role", "") or "")[:20] if user else "",
            action=action,
            module=module_for(action)[:40],
            status=(status or status_for(action))[:20],
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id not in (None, "") else "",
            description=(description or "")[:300],
            ip_address=get_client_ip(request),
        )
    except Exception:  # pragma: no cover — auditing must never break the request
        logger.exception("Failed to write audit log for action %r", action)
    if notify:
        try:
            from procurement.notifications import notify_users  # noqa: PLC0415 — avoid an import cycle

            notify_users(notify, notify_message or description or action, notify_link)
        except Exception:  # pragma: no cover
            logger.exception("Failed to notify for audit action %r", action)
