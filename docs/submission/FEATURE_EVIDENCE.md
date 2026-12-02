# Feature Implementation Evidence

**Project:** Procurechain: E-Procurement Blockchain System
**Project type:** Web-based system
**Hosted system:** https://eprocurement.dpdns.org
**Repository:** https://github.com/Kenth08/CAPSTONE-BIDDING-SYSTEM

This document maps every required feature in Section I of the Final Submission
Checklist to the source code that implements it and to the automated tests that
prove it works. Each feature is also demonstrated in the system demo video.
File paths are relative to the repository root.

## 1. Application Notifications (Real-time)

| Checklist item | How the system meets it | Source code |
|---|---|---|
| Notifications appear without refreshing | The server pushes each new notification to the browser over Server-Sent Events the moment it is created | backend/procurement/realtime.py |
| Received automatically while logged in | The bell opens the event stream on every dashboard and reconnects automatically | frontend/src/components/NotificationBell.jsx |
| Firebase, WebSockets, SSE or similar | Server-Sent Events (text/event-stream), read with fetch so the login token stays in the request header | frontend/src/api.js, frontend/src/utils/sse.js |
| Cron jobs for time-based notifications | send_deadline_reminders (bidding closes tomorrow; bidding closed) and notify_document_expiry, run daily by a scheduler | backend/procurement/management/commands/ |
| Badge / unread count updates without reload | The unread badge and a pop-up toast update from each pushed event | frontend/src/components/NotificationBell.jsx |
| View and mark read or unread | Per-notification read and unread, plus mark all read | backend/procurement/views.py (NotificationViewSet) |
| Relevant to roles and transactions | Sent to the people involved: suppliers, Admin/Staff, Head, BAC members | backend/procurement/notifications.py |
| Integrated with the Activity Logs | log_action can raise the matching notification (password changed, email verified, account locked) | backend/accounts/audit.py |

**Acceptance check:** A notification created while the user's page is open reaches the bell over the
open stream with no reload. Verified by the automated test RealtimeNotificationTests and by a live test
against a running server.

## 2. Email Verification: Account Creation and Registration

| Checklist item | How the system meets it | Source code |
|---|---|---|
| Email verification for new users | Every supplier registration sends a verification link | backend/accounts/serializers.py, backend/accounts/emails.py |
| Link sent to the registered address | Branded email with a Verify my email address button | backend/accounts/emails.py |
| Validated before full access | The procurement office cannot approve a supplier whose email is unverified | backend/procurement/views.py |
| Expiration and validation | Signed token, valid 3 days, works once (verifying changes the token) | backend/accounts/emails.py (EmailVerificationTokenGenerator) |
| Admin-created accounts: secure temporary password | Generated from the operating system's secure random source; the Admin never sees it | backend/accounts/user_admin.py |
| Temporary credentials emailed | Branded email with username and temporary password | backend/accounts/user_admin.py (issue_temporary_password) |
| Password change required at first login | Login returns must_change_password; the Set your own password screen opens | frontend/src/pages/ChangePasswordPage.jsx |
| Main functions restricted until changed | The server answers 403 password_change_required to every other request | backend/accounts/authentication.py |
| Temporary credentials expire / become invalid | Expire after 72 hours; stop working as soon as a new password is set or reset | backend/accounts/serializers.py |
| Email template: logo, name, branding, instructions, responsive | One HTML template for every email, plus a plain-text copy | backend/accounts/templates/emails/branded.html, backend/accounts/mailer.py |

## 3. Email Verification: Forgot and Reset Password

| Checklist item | How the system meets it | Source code |
|---|---|---|
| Functional Forgot Password | Forgot password page on the sign-in screen | frontend/src/pages/ForgotPasswordPage.jsx |
| Request with the registered email | Same answer for every address, so accounts can't be discovered | backend/accounts/views.py (PasswordResetRequestView) |
| Secure link sent automatically | Signed token link in a branded email | backend/accounts/views.py |
| Expiration | Valid 3 days | Django PASSWORD_RESET_TIMEOUT |
| Single use | The token is tied to the password hash, so it dies once used | backend/accounts/serializers.py (PasswordResetConfirmSerializer) |
| Secure new password | Django password validators | backend/accounts/serializers.py |
| Success and error messages | Shown on each page | frontend/src/pages/ResetPasswordPage.jsx |

## 4. Activity Logs and Audit Trail

| Checklist item | How the system meets it | Source code |
|---|---|---|
| Logging mechanism, recorded automatically | log_action is called after every significant action | backend/accounts/audit.py |
| Activities of all user roles | Admin, Head, Staff, BAC, Supplier and system jobs | backend/accounts/audit.py |
| Integrated with notifications | Optional notify argument on log_action | backend/accounts/audit.py |
| Restricted to authorized users | Admin only (others get 403, which is itself logged) | backend/accounts/audit_views.py |
| Protected against modification or deletion | Model refuses edits and deletes; a PostgreSQL trigger refuses them in the database | backend/accounts/models.py, migrations 0008 and 0013 |
| Search and filtering | Search; filters for role, module, status, date range; pages; CSV export | frontend/src/pages/admin/ActivityLogsPage.jsx |
| Required information | User, role, action, module, description, date and time, status (plus record and IP address) | backend/accounts/models.py (AuditLog) |

Recorded activities include: sign-in, sign-out and failed sign-in; account creation, update,
deactivation and lockout; password change, reset request and reset; email verification;
supplier verification, rejection and revision requests; project creation, approval, revision,
publishing and early closing; bid submission, qualification and disqualification; BAC
evaluations, votes and resolutions; awards and post-award documents; file downloads;
blockchain anchoring; and scheduled jobs.

## 5. Automated Test Evidence

| Test class | What it proves |
|---|---|
| TemporaryPasswordTests | Password generated and emailed with the branded template; only a password change is allowed until it is replaced; expired temporary password refused; resend replaces the old one; reset link works once |
| ActivityLogTests | Entries record role, module and status; Admin-only access; search and every filter; entries can't be changed or deleted; a logged activity can notify |
| RealtimeNotificationTests | A notification created during an open stream is pushed; the endpoint is an event stream for the signed-in user only; streams are capped; mark read and unread |
| DeadlineReminderCommandTests | Reminders are sent once; expired biddings close and the office is notified; the run is logged |

All tests are in backend/accounts/tests.py. Full results: 939 backend tests and 181 frontend tests pass.

## 6. Screenshots from the System

**Real-time notifications.** The Administrator (left) publishes a procurement; the supplier's bell and pop-up (right) update with no page refresh.

[Screenshot: bell with badge]

[Screenshot: open notification panel with Live indicator]

**Email verification.** The branded verification email and the confirmation page.

[Screenshot: verification email]

[Screenshot: Email verified page]

**Administrator-created account.** No password field; the generated temporary password is emailed, and the first sign-in requires a new password.

[Screenshot: users page add account]

[Screenshot: credentials email]

[Screenshot: Set your own password screen]

**Forgot and reset password.**

[Screenshot: forgot password page]

[Screenshot: reset email]

[Screenshot: sign in after the password reset]

**Activity Logs and Audit Trail** with a role filter applied.

[Screenshot: Activity Logs with filters]
