# E-Procurement Blockchain System — User Manual

> **How to turn this into the submitted PDF:** paste it into Word or Google Docs,
> add the cover page (project logo, title, group, members, school, date), insert a
> table of contents, and replace every **[Screenshot: …]** with a real screenshot
> of the hosted system. Export as `Group«NN»_«ProjectName»_UserManual.pdf`. The
> checklist requires actual screenshots that match the submitted system.

---

## Table of Contents

1. Introduction
2. System Requirements
3. Accessing the System
4. Accounts: Registration, Sign-in and Email Verification
5. Forgot and Reset Password
6. Notifications
7. Supplier Guide
8. Administrator Guide
9. Head Guide
10. Procurement Staff Guide
11. BAC Committee Guide
12. Public Transparency Portal and Blockchain Verification
13. Activity Logs and Audit Trail
14. Troubleshooting

---

## 1. Introduction

### 1.1 Overview
The E-Procurement Blockchain System digitizes Philippine public procurement under
RA 9184, from the procurement request to the Notice to Proceed. Every lifecycle step
is fingerprinted (SHA-256) and recorded on the Ethereum Sepolia testnet, so anyone can
check that the procurement history wasn't changed afterwards.

### 1.2 Purpose
- Make bidding transparent and verifiable by the public.
- Enforce the approval chain (Admin → Head → publishing → bidding → evaluation → award).
- Keep a complete, tamper-evident audit trail of who did what and when.

### 1.3 Intended users

| User | What they do |
|------|--------------|
| Administrator (procurement office) | Manages accounts and suppliers, reviews the Activity Logs, and (when the BAC workflow is off) prepares, publishes, evaluates and awards procurements |
| Department Head | Approves procurement projects or returns documents for revision; approves the BAC's award recommendation |
| Procurement Staff (BAC Secretariat) | Prepares and publishes projects, drafts BAC Resolutions, issues the BAC Resolution, NOA and NTP |
| BAC Committee members | Evaluate bids, post-qualify (Chairperson) and vote on resolutions |
| Supplier | Registers, bids on eligible projects and receives award documents |
| Public | Views open biddings and awards and verifies the blockchain trail without an account |

## 2. System Requirements

**Client (any user)**
- A computer, tablet or phone with an internet connection.
- A current version of Google Chrome, Microsoft Edge, Mozilla Firefox or Safari.
- A PDF reader for downloaded documents.
- An email account you can open (for verification, temporary passwords and password resets).
- An authenticator app (Google Authenticator, Microsoft Authenticator) for Administrator and Head accounts.
- Optional: the MetaMask browser extension, only for signing blockchain records from the browser.

**Minimum hardware:** dual-core processor, 4 GB RAM, 1366×768 display.

**Server (for running it yourself):** Python 3.11+, Node.js 18+, PostgreSQL or SQLite. See the README for installation.

## 3. Accessing the System

1. Open **https://capstone-bidding-system.vercel.app** in your browser.
2. Click **Sign In** to log in, or **Register** to create a supplier account.
3. The public portal at **/public** needs no account.

[Screenshot: landing page]

To run the system on your own computer, follow "Getting Started" in the README
(clone, install the backend and frontend, `migrate`, `seed`, `runserver`, `npm run dev`).

## 4. Accounts: Registration, Sign-in and Email Verification

### 4.1 Supplier registration
1. On the landing page click **Register**.
2. Fill in the company details, contact person, business categories and address.
3. Upload the required documents (SEC/DTI certificate, Mayor's Permit, PhilGEPS
   certificate, valid ID, tax clearance, audited financial statements, bank reference
   letter, authorization letter) and any licences your categories need.
4. Accept the declaration and click **Submit**.

[Screenshot: registration form, documents step]

### 4.2 Verifying your email
1. After registering, open your inbox. You'll receive **"Verify your E-Procurement email address"**.
2. Click **Verify my email address**. The link works for 3 days and only once.
3. The page confirms **Email verified** and a notification appears in your bell.
4. If the email didn't arrive, sign in and click **Resend email** on your dashboard.

The procurement office can't approve your registration until your email is verified.

[Screenshot: verification email]  [Screenshot: "Email verified" page]

### 4.3 Accounts created by the Administrator (Head, Staff, BAC)
1. The Administrator creates your account. You receive **"Your E-Procurement account is ready"**
   with your username and a **temporary password**.
2. Open the sign-in page and sign in with them.
3. The system shows **Set your own password**. Enter the temporary password, then
   your new password twice, and click **Save new password**.
4. Your dashboard opens. The temporary password no longer works.

Notes:
- Until you change it, no other page opens, even if you type its address.
- The temporary password expires after **72 hours**. If it has expired, use
  **Forgot password** or ask the Administrator to click **Send new password**.

[Screenshot: credentials email]  [Screenshot: Set your own password screen]

### 4.4 Signing in
1. Click **Sign In**. Enter your username or email and your password.
2. Administrator and Head accounts then enter the 6-digit code from the authenticator
   app (the first time, scan the QR code and keep the backup codes).
3. You're taken to your role's dashboard.

After 5 wrong passwords the account is locked for 15 minutes; the Administrator can unlock it.

[Screenshot: sign-in page]  [Screenshot: authenticator code step]

## 5. Forgot and Reset Password

1. On the sign-in page click **Forgot password?**
2. Enter your registered email and click **Send reset link**. A message confirms the request.
3. Open **"Reset your E-Procurement password"** in your inbox and click **Reset my password**.
4. Enter and confirm your new password, then click **Reset Password**.
5. You're returned to the sign-in page.

The link expires after 3 days and can be used only once. If the new passwords don't
match or the link has expired, an error message tells you what to do.

[Screenshot: forgot password page]  [Screenshot: reset email]  [Screenshot: reset page]

## 6. Notifications

- The **bell** at the top right shows the number of unread notifications.
- New notifications appear **immediately, without refreshing the page**: the badge
  changes and a small pop-up appears. The panel shows **Live** while connected.
- Click a notification to open the related page (it's marked read).
- Use the check button to mark one as read, or the circle button to mark it unread.
- Click **Mark all read** to clear the badge.
- You also receive reminders, for example the day before a bidding you can join closes.

[Screenshot: bell with badge]  [Screenshot: open notification panel with Live indicator]

## 7. Supplier Guide

| Menu | Use |
|------|-----|
| Dashboard | Summary of your bids, deadlines and alerts |
| Bid Opportunities | Projects open for bidding in your business categories |
| My Bids | Your submitted bids and their status (submitted, under evaluation, won, not selected, disqualified) |
| My Profile / My documents | Company details and compliance documents; replace expiring documents |
| Reports | Your bidding history and outcomes |
| Settings | Change password, request new business categories |

### 7.1 Submitting a bid
1. Open **Bid Opportunities** and click a project to see its documents and deadline.
2. Click **Submit Bid**. Enter your bid amount, choose the delivery timeline and warranty, and upload the quotation, technical proposal and other attachments.
3. Confirm the declarations and submit. You can update or withdraw the bid until the deadline.

### 7.2 After the deadline
- If a document is flagged, you're notified; re-upload only the flagged file.
- When the award is made you're notified in the bell and by email. The winner can download the Notice of Award and Notice to Proceed.

[Screenshots: Bid Opportunities, bid form, My Bids]

## 8. Administrator Guide

| Menu | Use |
|------|-----|
| Dashboard | Counts, pending tasks and recent activity |
| Planning | Create procurement projects (when the BAC workflow is off) |
| Projects | All projects by status; publish approved projects; end bidding early with a reason |
| Bids | Bids per project; evaluate and select the winner (BAC workflow off) |
| Awards | Award records and post-award documents (BAC Resolution, NOA, NTP) |
| Users | Create and deactivate Staff, BAC and Head accounts; send new sign-in details; unlock accounts |
| BAC Committee | Record designations (Chairperson, Vice-Chairperson, Members) |
| Suppliers | Review registrations, verify, reject or request document revisions |
| Reports | Procurement and supplier statistics, CSV/PDF export |
| Activity Logs | Search the audit trail (Section 13) |

### 8.1 Creating a procurement project
1. **Planning** → **New project**. Enter the name, category, budget (ABC), procurement type, delivery location, bidding period, and delivery and warranty options.
2. Upload the Purchase Request, Technical Specifications, Terms of Reference, Approved Budget and Bid Evaluation Criteria.
3. Submit to the Head. The Head is notified at once.

### 8.2 Publishing
1. **Projects** → open a Head-approved project → **Publish**. The deadline is set automatically (today + bidding period).
2. Eligible suppliers are notified immediately.

### 8.3 Evaluating and awarding (BAC workflow off)
1. **Bids** → choose the project after the deadline. Qualify or disqualify each bid, or flag documents.
2. Click **Select winner**. The award is recorded and anchored on the blockchain; the winner is notified.
3. **Awards** → generate or upload the BAC Resolution, Notice of Award and Notice to Proceed.

### 8.4 Managing accounts
1. **Users** → **Add account**. Choose the role, enter the name, username and email, and click **Create account**. The system emails a temporary password; you never see it.
2. **Send new password** emails a new temporary password (the old one stops working).
3. **Deactivate** stops the person from signing in; their history stays.

### 8.5 Reviewing suppliers
1. **Suppliers** → open a pending supplier → check each document.
2. **Verify**, **Reject** with a note, or **Request revision** for specific documents. The supplier is notified.

[Screenshots: one per menu item]

## 9. Head Guide

| Menu | Use |
|------|-----|
| Approvals | Projects waiting for your review |
| Award Approvals | Awards recommended by the BAC (BAC workflow on) |
| Reviewed Projects | Projects you approved or returned |
| BAC Records | Adopted resolutions, votes and rankings |

1. **Approvals** → open a project → read the five documents.
2. Click **Approve**, or **Request revision** and select the documents to fix. The preparer is notified.
3. **Award Approvals** → read the adopted BAC Resolution → **Approve award** or **Return** with remarks.

[Screenshots: Approvals list, review page, award approval]

## 10. Procurement Staff Guide (BAC workflow on)

Staff use the Admin's procurement screens at `/staff`:
1. Prepare projects in **Planning** and submit them to the Head; **Publish** approved projects.
2. **BAC Meetings** → draft the resolution for the Lowest Calculated Responsive Bid, choose the meeting date and mode, and open voting.
3. Record a member's in-person vote from the ballot when needed.
4. After the Head approves the award, issue the BAC Resolution, NOA and NTP from **Awards**.

[Screenshots: BAC Meetings, resolution draft]

## 11. BAC Committee Guide (BAC workflow on)

| Menu | Use |
|------|-----|
| Evaluations | Projects whose bidding has closed; evaluate every bid |
| Resolutions & Voting | Vote on draft resolutions with a required comment |
| BAC Records | History of evaluations, resolutions and votes |

1. **Evaluations** → open a project → mark each bid passed or failed with remarks. A bid is decided by 3 of 5 members.
2. The system ranks qualified bids lowest first. The **Chairperson** records post-qualification of the top bid.
3. **Resolutions & Voting** → read the draft → vote **Approve** or **Disapprove** with a comment. Votes can't be changed; add a correction note instead. Three approvals adopt the resolution.

[Screenshots: evaluation page, voting page]

## 12. Public Transparency Portal and Blockchain Verification

1. Open **/public** (no account needed) to see open biddings and awarded contracts.
2. Open a procurement and click **Verify on the Blockchain**. The trail is read directly from the Sepolia contract.
3. Choose a document you have (for example the Notice of Award) to hash it **in your browser** and compare it with the recorded fingerprint. The file is never uploaded.
4. The result shows Verified, Mismatch, Missing evidence, Unavailable or Invalid transaction.

[Screenshots: public portal, verification result]

## 13. Activity Logs and Audit Trail (Administrator)

1. Open **Activity Logs** from the sidebar.
2. Each entry shows the date and time, user and role, module, activity description, record, IP address and status (Success, Failed, Denied).
3. **Search** by name, username, action, description or record number.
4. **Filter** by role, module, status and date range. **Clear filters** resets them.
5. Use **Previous / Next** to page through results, and **Export page (CSV)** to download.

Recorded activities include sign-in, sign-out and failed sign-in; account creation,
changes and lockouts; password changes and resets; email verification; supplier
verification; project, bid and award transitions; BAC evaluations and votes; file
downloads; and blockchain anchoring. Entries can't be edited or deleted. Only the
Administrator can open this page.

[Screenshot: Activity Logs with filters]

## 14. Troubleshooting

| Problem | What to do |
|---------|------------|
| No verification, reset or credentials email | Check Spam/Promotions. Wait a few minutes. Use **Resend email**, **Forgot password**, or ask the Administrator to **Send new password** |
| "This link is invalid or has expired" | Links last 3 days and work once. Request a new one |
| "Your temporary password has expired" | Use **Forgot password**, or ask the Administrator for new sign-in details |
| Account locked | Wait 15 minutes, or ask the Administrator to unlock it |
| Authenticator code rejected | Check your phone's time is set automatically; use a backup code |
| A project I expect isn't in Bid Opportunities | Your account must be verified and your business category must match the project's |
| Notification panel shows "Offline" | Check your internet connection. The bell keeps checking every few seconds and reconnects automatically |
| "Cannot reach the server" | Check your connection and try again; the server keeps your submission if it was received |
| Blockchain record shows "Not yet anchored" | The record is saved; anchoring can be retried from the record and doesn't affect the procurement |
| File won't upload | Use PDF, JPG or PNG within the size limit shown on the form |
