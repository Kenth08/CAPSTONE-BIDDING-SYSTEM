# Demo Video Script (.mp4)

The checklist requires the video to show **every feature and every user role**,
real transactions, real emails, and real-time notifications without a refresh.
This script covers all of them in order. Target length: 20–30 minutes.

## Before recording

- Record the **hosted system** (https://capstone-bidding-system.vercel.app), not localhost.
- Use **two browser windows side by side** (normal + private/incognito) so one role's
  action and the other role's live notification are both on screen. This is the
  proof that notifications appear without refreshing.
- Open a real **email inbox** in a third tab (a test Gmail you control).
- Turn on the screen recorder's cursor highlight. Zoom the browser to 110–125% so text is readable.
- Prepare: Admin, Head and one verified Supplier test account; one Head-approved project ready to publish.
- Add the timestamp of each section to `LMS_SUBMISSION.md`.

## Scenes

| # | Scene | What to show | Checklist item |
|---|-------|--------------|----------------|
| 1 | Introduction (1 min) | Title slide: project name, group, members. Say the purpose: transparent public procurement under RA 9184 with a blockchain audit trail. Show the landing page | III.1 introduce the project |
| 2 | Supplier registration + email verification (3 min) | Register a new supplier with documents → show the "verify your email" message → open the inbox, show the **branded email** (logo, name, button) → click the link → "Email verified". Try the same link again → "already used". Show the bell notification that the email is verified | I.2, branded templates |
| 3 | Admin reviews the supplier (2 min) | Admin → Suppliers → open the new supplier → review documents → verify. **Supplier window shows the notification appear without a refresh** | I.1 real-time |
| 4 | Admin-created account + forced password change (3 min) | Admin → Users → Add account (Head or Staff) → note there's no password field → show the toast "temporary password was emailed" → open the inbox, show the **branded credentials email** → sign in with the temporary password → the system shows only **Set your own password** → try to open `/admin` or `/head` by URL → it sends you back → change the password → dashboard opens. Sign out and show the **temporary password no longer works**. Show **Send new password** on the Users page | I.2 admin-created accounts |
| 5 | Forgot / reset password (2 min) | Sign-in page → Forgot password → enter email → success message → inbox → **branded reset email** → set a new password → sign in. Reuse the link → error "invalid or expired". Show a wrong-email or mismatched-password error message | I.3 |
| 6 | Procurement lifecycle: Admin (4 min) | Planning: create a project with the five documents → submit to the Head. Head window: **notification arrives live** | Project features, I.1 |
| 7 | Head review (2 min) | Head → Approvals → flag a document for revision → Admin gets a live notification → Admin re-uploads → Head approves | Head role |
| 8 | Publishing and bidding (3 min) | Admin publishes → eligible Supplier window gets **"New procurement open for bidding" live, with the badge count increasing** → Supplier submits a bid with documents → Admin gets a live notification | Supplier role, I.1 |
| 9 | Evaluation and award (3 min) | (If the BAC workflow is on: BAC members evaluate, Chairperson post-qualifies, Staff drafts the resolution, members vote, Head approves the award.) Admin evaluates, selects the winner → Supplier is notified live and by email → issue the BAC Resolution, NOA and NTP | Staff/BAC/Head roles |
| 10 | Blockchain anchoring and public verification (3 min) | Show an anchored step and its Sepolia transaction → open `/public` with no login → verify the trail → hash a document locally and see it match | Project-specific feature |
| 11 | Notifications in detail (1 min) | Open the bell: unread badge, **Live** indicator, mark one read, mark one unread, mark all read | I.1 |
| 12 | Activity Logs (2 min) | Admin → Activity Logs → show the entries from this demo (logins, failed login, account creation, password change, project published, bid submitted) with user, role, module, date/time and status → search for a project code → filter by role, module, status and date → export CSV. Mention that entries can't be edited or deleted. Show a supplier can't open the page | I.4 |
| 13 | Scheduled notifications (1 min) | Show `send_deadline_reminders` running (scheduler dashboard or terminal) and the reminder arriving in the supplier's bell | I.1 cron |
| 14 | Reports and closing (1 min) | Admin → Reports, export a report. Close with a summary of roles and features | All features |

## Recording tips

- Keep each scene in one take; cut between scenes, not inside them.
- Don't show real passwords, API keys or the `.env` file on screen.
- Export as **.mp4 (H.264, 1080p)** and name it `Group«NN»_«ProjectName»_DemoVideo.mp4`.
