import io
import json
import urllib.error
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail import send_mail
from django.test import override_settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import status
from rest_framework.test import APITestCase

from procurement.models import Supplier

from .brevo_backend import BrevoAPIError
from .emails import email_verification_token

User = get_user_model()


def dummy_pdf(name="doc.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 fake", content_type="application/pdf")


# All required documents for SupplierRegisterSerializer (see REQUIRED_DOCUMENTS
# in serializers.py) — every self/admin-assisted registration test reuses this.
REQUIRED_DOCS = [
    "sec_dti_certificate", "mayors_permit", "philgeps_certificate", "valid_id",
    "tax_clearance_certificate", "audited_financial_statements",
    "bank_reference_letter", "authorization_letter",
]


def registration_payload(email="new.supplier@example.com"):
    data = {
        "full_name": "Jane Dela Cruz",
        "email": email,
        "password": "Sup3rSecret!9",
        "confirm_password": "Sup3rSecret!9",
        "company_name": "Acme Trading Corp.",
        "company_address": "123 Rizal St, Manila",
        "phone_number": "09171234567",
        "tin": "123-456-789",
        "representative_name": "Jane Dela Cruz",
        "business_types": '["IT Equipment"]',
        "declaration_accepted": "true",
    }
    files = {key: dummy_pdf(f"{key}.pdf") for key in REQUIRED_DOCS}
    return {**data, **files}


class SupplierRegistrationTests(APITestCase):
    def setUp(self):
        # Throttle counters live in the cache, not the DB, so they survive the
        # per-test transaction rollback — clear them so one test's requests
        # never count against another's rate limit.
        cache.clear()

    def test_self_registration_creates_pending_supplier_and_sends_verification_email(self):
        res = self.client.post(
            "/api/auth/register/supplier/", registration_payload(), format="multipart"
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        supplier = Supplier.objects.get(user__email="new.supplier@example.com")
        self.assertEqual(supplier.qualification_status, Supplier.Qualification.PENDING)
        self.assertFalse(supplier.email_verified)

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Verify your", mail.outbox[0].subject)

    def test_registration_rejects_duplicate_email(self):
        self.client.post("/api/auth/register/supplier/", registration_payload(), format="multipart")
        res = self.client.post("/api/auth/register/supplier/", registration_payload(), format="multipart")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registration_rejects_password_mismatch(self):
        payload = registration_payload()
        payload["confirm_password"] = "something-else"
        res = self.client.post("/api/auth/register/supplier/", payload, format="multipart")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_assisted_registration_requires_admin_role(self):
        res = self.client.post(
            "/api/auth/admin/register-supplier/", registration_payload(), format="multipart"
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        supplier_user = User.objects.create_user(username="sup1", password="pw", role=User.Role.SUPPLIER)
        self.client.force_authenticate(user=supplier_user)
        res = self.client.post(
            "/api/auth/admin/register-supplier/", registration_payload(), format="multipart"
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_assisted_registration_succeeds_for_admin(self):
        admin = User.objects.create_user(username="admin1", password="pw", role=User.Role.ADMIN)
        self.client.force_authenticate(user=admin)
        res = self.client.post(
            "/api/auth/admin/register-supplier/",
            registration_payload(email="walkin.supplier@example.com"),
            format="multipart",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        supplier = Supplier.objects.get(user__email="walkin.supplier@example.com")
        self.assertEqual(supplier.qualification_status, Supplier.Qualification.PENDING)


class EmailVerificationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="verify@example.com", email="verify@example.com",
            password="pw", role=User.Role.SUPPLIER,
        )
        self.supplier = Supplier.objects.create(user=self.user, company="Verify Co", contact="Verify")

    def _link_params(self, user=None):
        user = user or self.user
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = email_verification_token.make_token(user)
        return uid, token

    def test_confirm_marks_supplier_email_verified(self):
        uid, token = self._link_params()
        res = self.client.post(
            "/api/auth/verify-email/confirm/", {"uid": uid, "token": token}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.supplier.refresh_from_db()
        self.assertTrue(self.supplier.email_verified)

    def test_confirm_rejects_bad_token(self):
        uid, _ = self._link_params()
        res = self.client.post(
            "/api/auth/verify-email/confirm/", {"uid": uid, "token": "not-a-real-token"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.supplier.refresh_from_db()
        self.assertFalse(self.supplier.email_verified)

    def test_resend_requires_authentication(self):
        res = self.client.post("/api/auth/verify-email/resend/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_resend_sends_an_email_to_the_caller(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post("/api/auth/verify-email/resend/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

    def test_resend_reports_a_delivery_failure(self):
        # It used to answer "sent" even when the mail server refused the
        # message, so suppliers waited for an email that never came.
        self.client.force_authenticate(user=self.user)
        with mock.patch("accounts.emails.send_branded_mail", side_effect=OSError("network unreachable")):
            res = self.client.post("/api/auth/verify-email/resend/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("couldn't send", res.data["detail"])

    def test_helper_returns_false_instead_of_raising_when_sending_fails(self):
        with mock.patch("accounts.emails.send_branded_mail", side_effect=OSError("network unreachable")):
            from .emails import send_verification_email
            self.assertFalse(send_verification_email(self.user))


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b'{"messageId": "<abc@smtp-relay.mailin.fr>"}'


@override_settings(
    EMAIL_BACKEND="accounts.brevo_backend.BrevoEmailBackend",
    BREVO_API_KEY="test-key",
    DEFAULT_FROM_EMAIL="E-Procurement <sender@example.com>",
)
class BrevoEmailBackendTests(APITestCase):
    def test_sends_through_the_brevo_api(self):
        with mock.patch("urllib.request.urlopen", return_value=_FakeResponse()) as urlopen:
            sent = send_mail("Subject", "Body text", None, ["to@example.com"])
        self.assertEqual(sent, 1)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(request.get_header("Api-key"), "test-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["sender"], {"email": "sender@example.com", "name": "E-Procurement"})
        self.assertEqual(payload["to"], [{"email": "to@example.com"}])
        self.assertEqual(payload["subject"], "Subject")
        self.assertEqual(payload["textContent"], "Body text")

    def test_api_rejection_raises_without_leaking_the_key(self):
        error = urllib.error.HTTPError(
            "https://api.brevo.com/v3/smtp/email", 400, "Bad Request", {},
            io.BytesIO(b'{"message": "sender not valid"}'),
        )
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(BrevoAPIError) as ctx:
                send_mail("Subject", "Body", None, ["to@example.com"])
        self.assertIn("sender not valid", str(ctx.exception))
        self.assertNotIn("test-key", str(ctx.exception))

    def test_fail_silently_swallows_errors(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            sent = send_mail("Subject", "Body", None, ["to@example.com"], fail_silently=True)
        self.assertEqual(sent, 0)


class LoginTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="loginme", email="loginme@example.com", password="correct-pw",
            role=User.Role.SUPPLIER,
        )

    def test_login_with_username(self):
        res = self.client.post(
            "/api/auth/login/", {"username": "loginme", "password": "correct-pw"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("access", res.data)
        self.assertEqual(res.data["user"]["role"], "supplier")

    def test_login_with_email(self):
        res = self.client.post(
            "/api/auth/login/", {"username": "loginme@example.com", "password": "correct-pw"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_login_rejects_wrong_password(self):
        res = self.client.post(
            "/api/auth/login/", {"username": "loginme", "password": "wrong"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_rejects_unknown_account(self):
        res = self.client.post(
            "/api/auth/login/", {"username": "nobody", "password": "x"}, format="json"
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)


# ── Final submission requirements ───────────────────────────────────────────────
# Admin-created accounts (generated temporary password, emailed, forced change),
# branded email templates, activity logs and real-time notifications.

from datetime import timedelta as _timedelta  # noqa: E402

from django.core.management import call_command  # noqa: E402
from django.utils import timezone as _tz  # noqa: E402

from procurement.models import Notification, Project  # noqa: E402

from .models import AuditLog, AuditLogImmutable  # noqa: E402


@override_settings(MFA_REQUIRED=False)
class TemporaryPasswordTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user("chief", "chief@example.com", "Admin-Pass-123!",
                                              role=User.Role.ADMIN)

    def create_staff(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post("/api/auth/users/", {
            "username": "newstaff", "email": "newstaff@example.com",
            "first_name": "New", "last_name": "Staff", "role": "staff",
            "password": "the-admin-cannot-choose-this"}, format="json")
        self.client.force_authenticate(user=None)
        self.assertEqual(res.status_code, 201, res.data)
        return res

    def temp_password(self):
        body = mail.outbox[-1].body
        return body.split("Temporary password: ", 1)[1].splitlines()[0].strip()

    def login(self, password, username="newstaff"):
        return self.client.post("/api/auth/login/", {"username": username, "password": password},
                                format="json")

    def bearer(self, access):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def test_admin_created_account_gets_generated_password_by_branded_email(self):
        res = self.create_staff()
        self.assertTrue(res.data["credentials_emailed"])
        self.assertTrue(res.data["must_change_password"])
        user = User.objects.get(username="newstaff")
        self.assertFalse(user.check_password("the-admin-cannot-choose-this"))
        self.assertTrue(user.must_change_password)
        self.assertIsNotNone(user.temp_password_expires_at)

        message = mail.outbox[-1]
        self.assertEqual(message.to, ["newstaff@example.com"])
        html = message.alternatives[0][0]
        self.assertIn("E-Procurement Blockchain System", html)
        self.assertIn("email-logo.png", html)
        self.assertIn("#10b981", html)
        password = self.temp_password()
        self.assertIn(password, html)
        self.assertTrue(user.check_password(password))
        self.assertTrue(AuditLog.objects.filter(action="user.created", user=self.admin).exists())

    def test_temporary_password_only_allows_a_password_change(self):
        self.create_staff()
        password = self.temp_password()
        res = self.login(password)
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data["user"]["must_change_password"])
        self.bearer(res.data["access"])

        blocked = self.client.get("/api/notifications/")
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(blocked.data["code"], "password_change_required")
        self.assertEqual(self.client.get("/api/projects/").status_code, 403)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

        same = self.client.post("/api/auth/password/change/",
                                {"current_password": password, "new_password": password}, format="json")
        self.assertEqual(same.status_code, 400)
        changed = self.client.post("/api/auth/password/change/", {
            "current_password": password, "new_password": "My-Own-Secret-2026"}, format="json")
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertFalse(changed.data["user"]["must_change_password"])
        self.assertEqual(self.client.get("/api/notifications/").status_code, 200)

        user = User.objects.get(username="newstaff")
        self.assertFalse(user.must_change_password)
        self.assertIsNone(user.temp_password_expires_at)
        # The emailed temporary password is now useless.
        self.client.credentials()
        self.assertEqual(self.login(password).status_code, 400)
        self.assertEqual(self.login("My-Own-Secret-2026").status_code, 200)
        # Logged, and the user is told in the bell.
        self.assertTrue(AuditLog.objects.filter(action="auth.password_changed", user=user).exists())
        self.assertTrue(Notification.objects.filter(user=user, message__contains="password was changed").exists())

    def test_expired_temporary_password_is_refused(self):
        self.create_staff()
        password = self.temp_password()
        User.objects.filter(username="newstaff").update(
            temp_password_expires_at=_tz.now() - _timedelta(minutes=1))
        res = self.login(password)
        self.assertEqual(res.status_code, 400)
        self.assertIn("expired", str(res.data))

    def test_resend_credentials_replaces_the_temporary_password(self):
        self.create_staff()
        first = self.temp_password()
        user = User.objects.get(username="newstaff")
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(f"/api/auth/users/{user.id}/resend-credentials/")
        self.assertEqual(res.status_code, 200, res.data)
        second = self.temp_password()
        self.assertNotEqual(first, second)
        user.refresh_from_db()
        self.assertFalse(user.check_password(first))
        self.assertTrue(user.check_password(second))
        supplier = User.objects.create_user("supp", "s@example.com", "x-Pass-123!", role=User.Role.SUPPLIER)
        self.assertEqual(self.client.post(f"/api/auth/users/{supplier.id}/resend-credentials/").status_code, 404)

    def test_password_reset_clears_the_required_change(self):
        self.create_staff()
        user = User.objects.get(username="newstaff")
        mail.outbox.clear()
        res = self.client.post("/api/auth/password/reset/", {"email": "newstaff@example.com"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Reset my password", html)
        link = mail.outbox[0].body.split("Reset my password: ", 1)[1].split()[0]
        uid = link.split("uid=")[1].split("&")[0]
        token = link.split("token=")[1]
        done = self.client.post("/api/auth/password/reset/confirm/",
                                {"uid": uid, "token": token, "new_password": "Reset-Secret-2026"}, format="json")
        self.assertEqual(done.status_code, 200, done.data)
        user.refresh_from_db()
        self.assertFalse(user.must_change_password)
        # Single use: the same link no longer works.
        again = self.client.post("/api/auth/password/reset/confirm/",
                                 {"uid": uid, "token": token, "new_password": "Other-Secret-2026"}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertTrue(AuditLog.objects.filter(action="auth.password_reset", user=user).exists())


class ActivityLogTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("chief", "chief@example.com", "x-Pass-123!", role=User.Role.ADMIN)
        self.supplier = User.objects.create_user("supp", "s@example.com", "x-Pass-123!", role=User.Role.SUPPLIER)
        from .audit import log_action
        log_action(None, "auth.login", user=self.supplier, entity_type="User", entity_id=self.supplier.id,
                   description="supp logged in.")
        log_action(None, "auth.login_failed", user=self.supplier, entity_type="User",
                   description="Failed sign-in for supp.")
        log_action(None, "project.published", user=self.admin, entity_type="Project", entity_id=7,
                   description="Published PC-TEST for bidding.")

    def test_entries_record_role_module_and_status(self):
        entry = AuditLog.objects.get(action="auth.login_failed")
        self.assertEqual((entry.user_role, entry.module, entry.status),
                         ("supplier", "Authentication", "failed"))
        published = AuditLog.objects.get(action="project.published")
        self.assertEqual((published.user_role, published.module, published.status),
                         ("admin", "Procurement Projects", "success"))

    def test_only_the_admin_can_read_the_logs(self):
        self.client.force_authenticate(user=self.supplier)
        self.assertEqual(self.client.get("/api/auth/audit-logs/").status_code, 403)
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/auth/audit-logs/")
        self.assertEqual(res.status_code, 200)
        # The three entries above, plus the supplier's refused request itself.
        self.assertEqual(res.data["count"], 4)
        self.assertEqual(res.data["results"][0]["action"], "auth.permission_denied")
        self.assertEqual(res.data["results"][0]["status"], "denied")
        row = res.data["results"][0]
        for key in ("username", "role_label", "action", "module", "description", "created_at", "status"):
            self.assertIn(key, row)

    def test_search_and_filters(self):
        self.client.force_authenticate(user=self.admin)
        get = lambda **q: self.client.get("/api/auth/audit-logs/", q).data  # noqa: E731
        self.assertEqual(get(q="PC-TEST")["count"], 1)
        self.assertEqual(get(role="supplier")["count"], 2)
        self.assertEqual(get(status="failed")["count"], 1)
        self.assertEqual(get(module="Authentication")["count"], 2)
        self.assertEqual(get(action="project.published")["count"], 1)
        today = _tz.localdate().isoformat()
        self.assertEqual(get(date_from=today, date_to=today)["count"], 3)
        self.assertEqual(get(date_to="2000-01-01")["count"], 0)
        filters = self.client.get("/api/auth/audit-logs/filters/").data
        self.assertIn("Authentication", filters["modules"])

    def test_logs_cannot_be_changed_or_deleted(self):
        entry = AuditLog.objects.first()
        entry.description = "rewritten"
        with self.assertRaises(AuditLogImmutable):
            entry.save()
        with self.assertRaises(AuditLogImmutable):
            AuditLog.objects.all().delete()
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.delete(f"/api/auth/audit-logs/{entry.id}/").status_code, 404)

    def test_a_logged_activity_can_notify(self):
        from .audit import log_action
        log_action(None, "user.updated", user=self.admin, description="Updated someone.",
                   notify=[self.supplier], notify_message="Your account was updated.")
        self.assertTrue(Notification.objects.filter(user=self.supplier, message="Your account was updated.").exists())


class RealtimeNotificationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("supp", "s@example.com", "x-Pass-123!", role=User.Role.SUPPLIER)
        self.other = User.objects.create_user("other", "o@example.com", "x-Pass-123!", role=User.Role.SUPPLIER)

    def test_stream_pushes_a_new_notification_without_a_reload(self):
        from procurement.realtime import stream_events
        now = [0.0]

        def fake_sleep(seconds):
            now[0] += seconds
            if now[0] == 2:   # a notification arrives while the stream is open
                Notification.objects.create(user=self.user, message="Your bid was received.")

        events = list(stream_events(self.user.pk, seconds=5, interval=1, sleep=fake_sleep,
                                    clock=lambda: now[0]))
        text = "".join(events)
        self.assertIn("event: hello", text)
        pushed = [e for e in events if e.startswith("event: notifications")]
        self.assertEqual(len(pushed), 1)
        data = json.loads(pushed[0].split("data: ", 1)[1])
        self.assertEqual(data["unread"], 1)
        self.assertEqual(data["new"][0]["message"], "Your bid was received.")
        self.assertIn("event: bye", text)

    @override_settings(NOTIFICATION_STREAM_SECONDS=0)
    def test_stream_endpoint_is_an_event_stream_for_the_signed_in_user(self):
        self.assertEqual(self.client.get("/api/notifications/stream/").status_code, 401)
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/notifications/stream/", HTTP_ACCEPT="text/event-stream")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res["Content-Type"].startswith("text/event-stream"))
        body = b"".join(res.streaming_content).decode()
        self.assertIn("event: hello", body)

    @override_settings(NOTIFICATION_STREAM_MAX_PER_PROCESS=0)
    def test_streams_are_capped_so_requests_keep_threads(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/notifications/stream/", HTTP_ACCEPT="text/event-stream")
        self.assertEqual(res.status_code, 503)

    def test_mark_one_read_or_unread(self):
        mine = Notification.objects.create(user=self.user, message="one")
        theirs = Notification.objects.create(user=self.other, message="two")
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.get("/api/notifications/unread-count/").data["unread"], 1)
        res = self.client.post(f"/api/notifications/{mine.id}/read/")
        self.assertEqual((res.status_code, res.data["is_read"]), (200, True))
        self.assertEqual(self.client.get("/api/notifications/unread-count/").data["unread"], 0)
        res = self.client.post(f"/api/notifications/{mine.id}/unread/")
        self.assertEqual((res.status_code, res.data["is_read"]), (200, False))
        self.assertEqual(self.client.post(f"/api/notifications/{theirs.id}/read/").status_code, 404)


class DeadlineReminderCommandTests(APITestCase):
    def test_reminds_once_and_closes_expired_biddings(self):
        from procurement.models import Supplier as _Supplier
        admin = User.objects.create_user("chief", "chief@example.com", "x-Pass-123!", role=User.Role.ADMIN)
        user = User.objects.create_user("supp", "s@example.com", "x-Pass-123!", role=User.Role.SUPPLIER)
        _Supplier.objects.create(user=user, company="Acme", business_types=["Office Supplies"],
                                 qualification_status=_Supplier.Qualification.VERIFIED)
        today = _tz.localdate()
        soon = Project.objects.create(code="PC-SOON", name="Bond paper", category="Office Supplies",
                                      budget=1000, status=Project.Status.PUBLISHED,
                                      deadline=today + _timedelta(days=1))
        old = Project.objects.create(code="PC-OLD", name="Ink", category="Office Supplies",
                                     budget=1000, status=Project.Status.PUBLISHED,
                                     deadline=today - _timedelta(days=1))
        out = io.StringIO()
        call_command("send_deadline_reminders", stdout=out)
        call_command("send_deadline_reminders", stdout=io.StringIO())
        self.assertEqual(Notification.objects.filter(user=user, message__contains=soon.code).count(), 1)
        old.refresh_from_db()
        self.assertEqual(old.status, Project.Status.CLOSED)
        self.assertTrue(Notification.objects.filter(user=admin, message__contains="PC-OLD").exists())
        self.assertTrue(AuditLog.objects.filter(action="system.deadline_reminders").exists())


@override_settings(MFA_REQUIRED=False)
class CreateTestAccountsCommandTests(APITestCase):
    """The designated evaluator accounts (Section V of the final checklist)."""

    def run_command(self, *args):
        out = io.StringIO()
        call_command("create_test_accounts", *args, stdout=out)
        return {line.split()[-2]: line.split()[-1] for line in out.getvalue().splitlines()
                if line.split() and line.split()[-2:-1] and line.split()[-2].startswith("test.")}

    def test_accounts_sign_in_and_the_supplier_can_bid(self):
        from procurement.document_requirements import missing_documents
        from procurement.models import Supplier as _Supplier

        cache.clear()
        passwords = self.run_command()
        self.assertEqual(set(passwords), {"test.admin", "test.head", "test.staff", "test.supplier"})
        for username, password in passwords.items():
            res = self.client.post("/api/auth/login/", {"username": username, "password": password}, format="json")
            self.assertEqual(res.status_code, 200, (username, res.data))
            self.assertFalse(res.data["user"]["must_change_password"])
        admin = User.objects.get(username="test.admin")
        self.assertFalse(admin.is_superuser or admin.is_staff)
        supplier = _Supplier.objects.get(user__username="test.supplier")
        self.assertEqual(supplier.qualification_status, _Supplier.Qualification.VERIFIED)
        self.assertTrue(supplier.email_verified)
        self.assertEqual(missing_documents(supplier, supplier.business_types), [])
        self.assertTrue(AuditLog.objects.filter(action="system.test_accounts").exists())

    def test_rerun_keeps_passwords_unless_reset(self):
        first = self.run_command()
        again = self.run_command()
        self.assertTrue(all(v == "(unchanged)" for v in again.values()))
        self.assertTrue(User.objects.get(username="test.head").check_password(first["test.head"]))
        reset = self.run_command("--reset-passwords")
        self.assertNotEqual(reset["test.head"], first["test.head"])
        self.assertTrue(User.objects.get(username="test.head").check_password(reset["test.head"]))
