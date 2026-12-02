"""Branded transactional email.

Every message the system sends (email verification, temporary credentials,
password reset, procurement notifications) goes through `send_branded_mail`,
so they all share one layout: the system logo and name, the brand colours, a
clear call to action and a plain-text copy for clients that don't show HTML.

The HTML is a table layout with inline styles because that is what email
clients render consistently; it is responsive (max-width 600px, fluid below).

`send_branded_mail` raises on failure. Callers decide whether a failed send is
fatal (the password reset reports it) or best-effort (notifications log it).
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

SYSTEM_NAME = "E-Procurement Blockchain System"
SYSTEM_TAGLINE = "Transparent public procurement, anchored on the blockchain"


def frontend_url():
    return (settings.FRONTEND_URL or "http://localhost:3000").rstrip("/")


def logo_url():
    """A PNG (email clients don't show SVG) served by the frontend.
    EMAIL_LOGO_URL overrides it, e.g. for a CDN copy."""
    return getattr(settings, "EMAIL_LOGO_URL", "") or f"{frontend_url()}/email-logo.png"


def render_branded(*, subject, heading, greeting="", paragraphs=(), action_url="",
                   action_label="", details=(), notes=(), footer_note=""):
    """Return (text_body, html_body). `details` is a list of (label, value)
    pairs shown in a highlighted box (e.g. username / temporary password)."""
    context = {
        "subject": subject,
        "heading": heading,
        "greeting": greeting,
        "paragraphs": list(paragraphs),
        "action_url": action_url,
        "action_label": action_label,
        "details": list(details),
        "notes": list(notes),
        "footer_note": footer_note,
        "system_name": SYSTEM_NAME,
        "tagline": SYSTEM_TAGLINE,
        "logo_url": logo_url(),
        "site_url": frontend_url(),
    }
    html = render_to_string("emails/branded.html", context)

    lines = [heading, ""]
    if greeting:
        lines += [greeting, ""]
    for p in paragraphs:
        lines += [p, ""]
    for label, value in details:
        lines.append(f"{label}: {value}")
    if details:
        lines.append("")
    if action_url:
        lines += [f"{action_label or 'Open'}: {action_url}", ""]
    for n in notes:
        lines += [n, ""]
    if footer_note:
        lines += [footer_note, ""]
    lines += ["—", SYSTEM_NAME, frontend_url()]
    return "\n".join(lines), html


def send_branded_mail(to, subject, **content):
    """Send one branded email to the address `to`. Raises on failure."""
    text, html = render_branded(subject=subject, **content)
    message = EmailMultiAlternatives(
        subject=subject, body=text, from_email=settings.DEFAULT_FROM_EMAIL, to=[to])
    message.attach_alternative(html, "text/html")
    message.send(fail_silently=False)
    return True
