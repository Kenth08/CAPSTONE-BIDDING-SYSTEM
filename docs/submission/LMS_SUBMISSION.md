# LMS Submission — Final Capstone Project

Copy this into the LMS submission activity. Replace every `«…»` before submitting.

> The GitHub links point at the `main` branch. They work once the branch
> `feat/final-submission-requirements` has been merged into `main`.

**Group Number:** «Group number»

**Capstone Project Title:** E-Procurement Blockchain System «or your official title»

**Group Members:** «Member 1», «Member 2», «Member 3»

**Project Type:** Web-Based

**GitHub Repository Link:** https://github.com/Kenth08/CAPSTONE-BIDDING-SYSTEM
(Give the evaluator access if the repository is private: Settings → Collaborators → Add people.)

**Hosted System URL:** https://capstone-bidding-system.vercel.app

**Hosted Web Landing Page URL:** Not applicable (web-based system). The system's own public landing page is https://capstone-bidding-system.vercel.app and the public transparency portal is https://capstone-bidding-system.vercel.app/public

---

## Proof of feature implementation

Base: `https://github.com/Kenth08/CAPSTONE-BIDDING-SYSTEM/blob/main/`

**Real-time application notifications:**
- Server-Sent Events stream (server push, no reload): `backend/procurement/realtime.py`
- Notification bell, live badge, toast, read/unread: `frontend/src/components/NotificationBell.jsx`
- Stream reader: `frontend/src/api.js` (`apiNotificationStream`), `frontend/src/utils/sse.js`
- Read/unread/mark-all endpoints: `backend/procurement/views.py` (`NotificationViewSet`)
- Scheduled (cron) notifications: `backend/procurement/management/commands/send_deadline_reminders.py`, `notify_document_expiry.py`
- Demo video: «timestamp, e.g. 05:10–06:30»

**Account creation and email verification:**
- Supplier registration + verification email: `backend/accounts/serializers.py` (`SupplierRegisterSerializer`), `backend/accounts/emails.py`
- Verification link check (expires in 3 days, single use): `backend/accounts/emails.py` (`EmailVerificationTokenGenerator`), `frontend/src/pages/VerifyEmailPage.jsx`
- Branded email template: `backend/accounts/templates/emails/branded.html`, `backend/accounts/mailer.py`
- Demo video: «timestamp»

**Automated temporary password and forced password reset:**
- Generated temporary password emailed to the new account: `backend/accounts/user_admin.py` (`generate_temporary_password`, `issue_temporary_password`, `ResendCredentialsView`)
- Server blocks everything except a password change until it is replaced: `backend/accounts/authentication.py`
- Temporary password expires (72 h) and is invalid after the change or reset: `backend/accounts/serializers.py`
- Forced change screen: `frontend/src/pages/ChangePasswordPage.jsx`
- Demo video: «timestamp»

**Forgot Password and Reset Password:**
- Request + branded reset email: `backend/accounts/views.py` (`PasswordResetRequestView`)
- Reset (link expires in 3 days, single use): `backend/accounts/serializers.py` (`PasswordResetConfirmSerializer`)
- Pages: `frontend/src/pages/ForgotPasswordPage.jsx`, `frontend/src/pages/ResetPasswordPage.jsx`
- Demo video: «timestamp»

**Activity Logs and Audit Trail:**
- Model (append-only) and fields: `backend/accounts/models.py` (`AuditLog`), migrations `0008` and `0013` (PostgreSQL trigger refusing edits and deletes)
- Automatic recording + link to notifications: `backend/accounts/audit.py` (`log_action`)
- Admin API with search and filters: `backend/accounts/audit_views.py`
- Admin page: `frontend/src/pages/admin/ActivityLogsPage.jsx`
- Demo video: «timestamp»

**Automated tests:** `backend/accounts/tests.py` (classes `TemporaryPasswordTests`, `ActivityLogTests`, `RealtimeNotificationTests`, `DeadlineReminderCommandTests`) — 939 backend tests and 181 frontend tests pass.

---

## System test accounts

Create dedicated test accounts on the hosted system. Don't submit real users' or production administrator credentials.

| User role | Email or username | Password |
|-----------|-------------------|----------|
| Administrator | «test admin username» | «password» |
| Department Head | «test head username» | «password» |
| Supplier (regular user) | «test supplier email» | «password» |
| Procurement Staff (if the BAC workflow is on) | «username» | «password» |
| BAC Committee member (if the BAC workflow is on) | «username» | «password» |

Sample data: «say which procurements are in each state, e.g. one open for bidding, one awarded».

---

## File attachments

- [ ] `Group«NN»_«ProjectName»_DemoVideo.mp4`
- [ ] `Group«NN»_«ProjectName»_UserManual.pdf`
- [ ] `Group«NN»_«ProjectName»_FeatureEvidence.pdf`
- Android application (.apk): not applicable (web-based)
- Windows application (.exe): not applicable (web-based)
