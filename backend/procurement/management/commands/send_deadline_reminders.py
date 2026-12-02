"""Time-based procurement notifications, for a scheduler (cron job).

    python manage.py send_deadline_reminders --dry-run   # list what would be sent
    python manage.py send_deadline_reminders             # send

What it does, each run:
1. Reminds every eligible supplier that a bidding closes TOMORROW (one reminder
   per supplier per procurement; a supplier who already bid is told so).
2. Closes published procurements whose deadline has passed (the same rule the
   app applies lazily on read) and tells the procurement office the bids are
   ready for evaluation.

Each message is sent once: a reminder that already exists for that user is
skipped, so running it every hour or every day is safe. Run it from Heroku
Scheduler, a Render Cron Job, or Windows Task Scheduler, e.g. daily at 08:00
Philippine time:

    cd backend && python manage.py send_deadline_reminders

The notifications reach open dashboards in real time through the bell
(procurement/realtime.py), and every run is written to the Activity Logs.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.audit import log_action
from procurement.models import OTHERS_CATEGORY, Bid, Notification, Project, Supplier
from procurement.notifications import notify_admins, notify_users


def _eligible_supplier_users(project):
    verified = Supplier.objects.select_related("user").filter(
        qualification_status=Supplier.Qualification.VERIFIED, user__is_active=True)
    if project.category == OTHERS_CATEGORY:
        return [s.user for s in verified]
    return [s.user for s in verified if project.category in (s.business_types or [])]


class Command(BaseCommand):
    help = "Send bidding-deadline reminders and close procurements whose deadline passed."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Only list what would be sent or closed.")

    def handle(self, *args, dry_run=False, **options):
        today = timezone.localdate()
        reminders = 0

        closing = Project.objects.filter(status=Project.Status.PUBLISHED,
                                         deadline=today + timedelta(days=1))
        for project in closing:
            bidders = set(Bid.objects.filter(project=project).values_list("supplier__user_id", flat=True))
            for user in _eligible_supplier_users(project):
                if user.pk in bidders:
                    message = (f"Reminder: bidding for \"{project.name}\" ({project.code}) closes "
                               f"tomorrow, {project.deadline:%B %d, %Y}. Your bid is in; you can still "
                               "update it until then.")
                else:
                    message = (f"Reminder: bidding for \"{project.name}\" ({project.code}) closes "
                               f"tomorrow, {project.deadline:%B %d, %Y}. Submit your bid before the deadline.")
                if Notification.objects.filter(user=user, message=message[:300]).exists():
                    continue
                reminders += 1
                self.stdout.write(f"{project.code} -> {user.username}: deadline reminder")
                if not dry_run:
                    notify_users([user], message, link="/supplier/projects")

        expired = list(Project.objects.filter(status=Project.Status.PUBLISHED, deadline__lt=today))
        for project in expired:
            self.stdout.write(f"{project.code}: bidding period ended, closing")
            if dry_run:
                continue
            with transaction.atomic():
                changed = Project.objects.filter(pk=project.pk, status=Project.Status.PUBLISHED).update(
                    status=Project.Status.CLOSED)
            if changed:
                count = Bid.objects.filter(project=project).count()
                notify_admins(
                    f"Bidding closed for \"{project.name}\" ({project.code}) with {count} bid(s). "
                    "The bids are ready for evaluation.",
                    link="/admin/bids")

        verb = "would be" if dry_run else "were"
        summary = f"{reminders} deadline reminder(s) and {len(expired)} closing(s) {verb} processed."
        if not dry_run:
            log_action(None, "system.deadline_reminders", entity_type="Project",
                       description=f"Scheduled job: {summary}")
        self.stdout.write(self.style.SUCCESS(summary))
