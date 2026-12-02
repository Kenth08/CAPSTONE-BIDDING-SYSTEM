"""Create the designated test accounts the evaluator signs in with.

    python manage.py create_test_accounts                    # create missing ones
    python manage.py create_test_accounts --reset-passwords  # new passwords for all

The final-submission checklist (Section V) asks for test accounts for every
role, separate from real users. This creates them on whatever database the
app is connected to, including production, and touches nothing else:

  test.admin     Administrator   (not a Django superuser, no /admin/ access)
  test.head      Department Head
  test.staff     Procurement Staff
  test.supplier  Supplier, already verified, every category, with sample
                 compliance documents, so it can bid at once

Addresses use example.com, which by definition never receives mail, so
nothing is ever emailed to a real person. Passwords are random, printed once,
and never stored in plain text. Accounts that already exist keep their password
unless --reset-passwords is given. No temporary-password change is required:
the evaluator signs straight in. Every run is written to the Activity Logs.
"""
import secrets
import string
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.audit import log_action
from procurement.document_requirements import BASE_EXPIRY_FIELDS, requirements_for
from procurement.models import PROCUREMENT_CATEGORIES, Supplier, SupplierCategoryDocument

User = get_user_model()

ACCOUNTS = [
    # username, role, first, last
    ("test.admin", User.Role.ADMIN, "Test", "Administrator"),
    ("test.head", User.Role.HEAD, "Test", "Department Head"),
    ("test.staff", User.Role.STAFF, "Test", "Procurement Staff"),
    ("test.supplier", User.Role.SUPPLIER, "Test", "Supplier"),
]
SUPPLIER_COMPANY = "Procurechain Test Supplier Co."


def new_password():
    alphabet = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
    body = "".join(secrets.choice(alphabet) for _ in range(10))
    return f"Test-{body}-{secrets.choice('23456789')}"


def sample_pdf(title):
    """A small, valid one-page PDF saying what it is (an fpdf2 document)."""
    from fpdf import FPDF  # noqa: PLC0415 — already a project dependency

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 12, "SAMPLE DOCUMENT - TEST ACCOUNT", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 12)
    pdf.multi_cell(0, 8, f"{title}\n{SUPPLIER_COMPANY}\n\nThis file belongs to the designated "
                         "test supplier used for evaluating Procurechain. It is not a real document.")
    return bytes(pdf.output())


class Command(BaseCommand):
    help = "Create the designated test accounts (Admin, Head, Staff, verified Supplier)."

    def add_arguments(self, parser):
        parser.add_argument("--reset-passwords", action="store_true",
                            help="Give every test account a new password.")

    def handle(self, *args, reset_passwords=False, **options):
        rows = []
        with transaction.atomic():
            for username, role, first, last in ACCOUNTS:
                user = User.objects.filter(username=username).first()
                created = user is None
                if created:
                    user = User(username=username, email=f"{username}@example.com", role=role)
                elif user.role != role:
                    self.stderr.write(f"{username} exists with role {user.role}; left unchanged.")
                    continue
                user.first_name, user.last_name = first, last
                user.full_name = f"{first} {last}"
                user.is_active = True
                user.is_staff = user.is_superuser = False
                user.must_change_password = False
                user.temp_password_expires_at = None
                password = None
                if created or reset_passwords:
                    password = new_password()
                    user.set_password(password)
                    user.password_changed_at = timezone.now()
                user.failed_login_count = 0
                user.locked_until = None
                user.save()
                if role == User.Role.SUPPLIER:
                    self._supplier_profile(user)
                rows.append((username, role, password))

        log_action(None, "system.test_accounts", entity_type="User",
                   description="Designated test accounts created or refreshed: "
                               + ", ".join(r[0] for r in rows) + ".")
        self.stdout.write("")
        self.stdout.write(f"{'Role':<20}{'Username':<16}Password")
        for username, role, password in rows:
            label = User.Role(role).label
            self.stdout.write(f"{label:<20}{username:<16}{password or '(unchanged)'}")
        self.stdout.write(self.style.SUCCESS("\nTest accounts ready. Save these passwords now; "
                                             "they are not shown again."))

    def _supplier_profile(self, user):
        supplier = Supplier.objects.filter(user=user).first() or Supplier(user=user)
        supplier.company = SUPPLIER_COMPANY
        supplier.contact = "Test Supplier"
        supplier.representative_name = "Test Supplier"
        supplier.business_types = list(PROCUREMENT_CATEGORIES)
        supplier.business_type = ", ".join(PROCUREMENT_CATEGORIES)
        supplier.status = Supplier.Status.APPROVED
        supplier.qualification_status = Supplier.Qualification.VERIFIED
        supplier.email_verified = True
        supplier.reviewed_at = timezone.now()
        expiry = timezone.localdate() + timedelta(days=365)
        for req in requirements_for(supplier.business_types):
            if req["source"] != "base":
                continue
            field = getattr(supplier, req["key"])
            if not field:
                field.save(f"{req['key']}.pdf", ContentFile(sample_pdf(req["label"])), save=False)
            if req["key"] in BASE_EXPIRY_FIELDS and not getattr(supplier, BASE_EXPIRY_FIELDS[req["key"]]):
                setattr(supplier, BASE_EXPIRY_FIELDS[req["key"]], expiry)
        supplier.save()
        for req in requirements_for(supplier.business_types):
            if req["source"] != "category" or not req.get("required"):
                continue
            if SupplierCategoryDocument.objects.filter(supplier=supplier, key=req["key"]).exists():
                continue
            doc = SupplierCategoryDocument(supplier=supplier, key=req["key"],
                                           expiry_date=expiry if req.get("has_expiry") else None)
            doc.file.save(f"{req['key']}.pdf", ContentFile(sample_pdf(req["label"])), save=False)
            doc.save()
