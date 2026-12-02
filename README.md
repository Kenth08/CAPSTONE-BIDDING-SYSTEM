# Procurechain: E-Procurement Blockchain System

A full-stack procurement management web application built as a capstone project. It covers the complete lifecycle of a Philippine public procurement (RA 9184 terms: ABC, BAC Resolution, Notice of Award, Notice to Proceed) — from project creation and Head approval, to supplier bidding, BAC evaluation, contract awarding and public transparency reporting — with every lifecycle step fingerprinted on the Ethereum Sepolia testnet so the history is tamper-evident and publicly verifiable.

**Project type:** Web-based system

| | URL |
|---|---|
| Hosted system | **https://eprocurement.dpdns.org** (also https://capstone-bidding-system.vercel.app) |
| Public transparency portal | https://eprocurement.dpdns.org/public |
| Backend API | https://e-procurement-363179e05df6.herokuapp.com/api/ (also deployed on Render) |
| Repository | https://github.com/Kenth08/CAPSTONE-BIDDING-SYSTEM |

---

## Features

### Procurement Lifecycle
- **Project Planning** — Admin creates procurement projects with category, budget (ABC), procurement type, delivery location, required documents (Purchase Request, Technical Specifications, Terms of Reference, Approved Budget, Bid Evaluation Criteria), and a bidding period
- **Head Approval** — Department Head reviews submitted projects, can approve the project or flag specific documents for revision. The Head can't reject: the project was approved before it was filed
- **Publishing & Bidding** — Admin publishes approved projects; bidding deadline is computed automatically on publish (today + bidding period), eliminating stale deadlines. Published projects are only visible to eligible suppliers (matched by business category)
- **Bid Submission** — Verified suppliers submit bids with supporting documents; one bid per supplier per project enforced; expired bidding windows automatically close
- **Bid Evaluation** — Admin reviews submitted bids, can qualify/disqualify, flag individual documents for revision, and select a winner
- **Contract Awarding** — Selecting a winner creates an Award record; expected delivery date is computed at award time (award date + delivery period)
- **Public Transparency Portal** — `/public` — anyone (no login required) can view open biddings and awarded contracts/winners

### Blockchain Audit Trail (Sepolia)
Each key lifecycle step is fingerprinted (SHA-256 of the record + its key document) and anchored on an Ethereum smart contract, giving the procurement a tamper-evident, independently verifiable history. Hashes only — no documents, amounts or personal data ever go on-chain. Individual bids and qualify/disqualify decisions are database records; they are fixed on-chain together, as one salted evaluation commitment, when the winner is selected. See [BLOCKCHAIN.md](BLOCKCHAIN.md#what-is-on-chain-and-what-is-not).

- **Anchored stages** — `SUBMITTED` → `HEAD_APPROVED` / `REVISION_REQUESTED` (`HEAD_REJECTED` (older projects only: the Head can no longer reject)) → `BIDDING_OPEN` → (at award) `BID_SUBMITTED` for the winning bid only → `AWARDED` → `RESOLUTION_ISSUED` → `NOA_ISSUED` → `NTP_ISSUED`. Bid submission and qualify/disqualify are database records only, so losing bids never reach the ledger.
- **Post-award documents** — the signed BAC Resolution, Notice of Award and Notice to Proceed are uploaded and anchored with their file hash *and* issue date, so a notice can't be swapped or backdated after the fact
- **MetaMask signing** for the demo, with an optional server-side signing path (`web3.py`) for production
- **Public verification** — `/public` → *Verify on the Blockchain*: replay any procurement's trail straight from the contract with no account, no wallet and no gas, and check a document you hold against the document hash BidBridge recorded for each step (hashed locally in the browser — the file is never uploaded; the ledger holds the fingerprint of the step record that includes it, see [BLOCKCHAIN.md](BLOCKCHAIN.md))
- **Never blocks the business flow** — a declined signature, wrong network or empty gas tank leaves the record valid and simply "not yet anchored", retryable from the record itself

📘 **Setup, demo script and design notes: [BLOCKCHAIN.md](BLOCKCHAIN.md)** · contract deploy steps: [contracts/README.md](contracts/README.md)

### Supplier Management
- Multi-step supplier registration with document uploads (SEC/DTI, Mayor's Permit, PhilGEPS Certificate, Tax Clearance, etc.)
- Email verification on registration
- Admin document review with per-document approve/flag/revision workflow
- Suppliers can self-update their business categories from Settings, with eligibility re-evaluated immediately

### Real-time Notifications
- Notification bell on every dashboard (Admin, Staff, BAC, Head, Supplier). New notifications appear **instantly, without refreshing the page**: the server pushes them over **Server-Sent Events** (`GET /api/notifications/stream/`, [backend/procurement/realtime.py](backend/procurement/realtime.py)); the bell's unread badge, list and a pop-up toast update automatically ([frontend/src/components/NotificationBell.jsx](frontend/src/components/NotificationBell.jsx))
- Mark each notification read or unread, or mark all as read
- Role-relevant: triggered by supplier registration and verification, project submission / approval / revision / publishing, bids, evaluation results, BAC votes and resolutions, awards and post-award documents, password changes and account lockouts
- **Scheduled (cron) notifications**: `python manage.py send_deadline_reminders` reminds suppliers the day before a bidding closes and tells the procurement office when bidding has closed; `python manage.py notify_document_expiry` warns suppliers about expiring documents. Run them daily from Heroku Scheduler, a Render Cron Job or Windows Task Scheduler
- Integrated with the Activity Logs: logged events such as password changes, email verification and account lockouts also create the matching notification

### Accounts and Email Verification
- **Supplier self-registration with email verification**: a one-time link (valid 3 days, single use) is emailed; the procurement office can't approve the supplier until the address is confirmed
- **Administrator-created accounts** (Procurement Staff, BAC Committee, Head): the system **generates a secure temporary password and emails it**; the person **must change it at first sign-in** and can't use anything else until they do (enforced by the server in [backend/accounts/authentication.py](backend/accounts/authentication.py)); the temporary password expires after 72 hours and stops working once replaced; the Admin can email a new one
- **Forgot / reset password**: a secure link (valid 3 days, single use) is emailed; success and error messages are shown at each step
- **Branded HTML email templates** with the system logo, name and colours, a clear call-to-action button and a plain-text copy ([backend/accounts/templates/emails/branded.html](backend/accounts/templates/emails/branded.html))

### Activity Logs and Audit Trail
- Every significant action is recorded automatically: sign-in / sign-out / failed sign-in, account creation and changes, password changes and resets, supplier verification, project and bid transitions, BAC evaluations and votes, awards, file downloads and blockchain anchoring
- Each entry stores the user, their role at the time, action, module, description, record, date and time, status (success / failed / denied) and IP address
- **Admin → Activity Logs** page with search, filters (role, module, status, date range), pagination and CSV export ([frontend/src/pages/admin/ActivityLogsPage.jsx](frontend/src/pages/admin/ActivityLogsPage.jsx))
- Restricted to the Admin; entries are append-only (the application refuses edits and deletes, and a PostgreSQL trigger refuses them below the application)

### Security
- JWT authentication with token rotation and blacklisting on logout
- Rate limiting on login (5/15 min), registration, email verification and password reset; account lockout after repeated failed sign-ins
- **Two-Factor Authentication (MFA)** for Admin and Head accounts with an authenticator app (TOTP) and single-use backup codes
- Encrypted supplier documents at rest, one-time download links, security headers in production (`DEBUG=False`)

### Reports & Data
- Admin Reports page with procurement statistics, supplier performance, and award summaries
- CSV and PDF export of reports
- Manual DB backup via `python manage.py backup_db`

---

## Tech Stack

| Layer       | Technology |
|-------------|-----------|
| Frontend    | React 19, Vite, React Router 7, Lucide React, jsPDF, ethers v6 |
| Backend     | Django 6, Django REST Framework, SimpleJWT |
| Blockchain  | Solidity 0.8 contract on the Ethereum Sepolia testnet, MetaMask (demo) / web3.py (optional server signing) |
| Database    | PostgreSQL via Supabase (SQLite for local dev) |
| File Storage | S3-compatible (Supabase Storage / AWS S3) |
| Real-time   | Server-Sent Events (Django `StreamingHttpResponse` + `fetch` stream reader) |
| Deployment  | Heroku and Render (backend API, Gunicorn), Vercel (frontend), Supabase (PostgreSQL + Storage) |
| Email       | Brevo HTTPS API or any SMTP server via Django's email backend |

---

## Project Structure

```
Capstone-project/
├── contracts/              # Solidity ledger + ABI + Remix deploy notes
│   ├── ProcurementLedger.sol
│   ├── ProcurementLedger.abi.json
│   └── README.md
├── frontend/               # React + Vite SPA
│   └── src/
│       ├── pages/          # AdminDashboard, HeadDashboard, SupplierDashboard, LoginPage, ...
│       ├── components/     # Shared components (Skeleton, NotificationBell, LegalPageLayout,
│       │                   #   AnchorActivity, BlockchainTrail, PublicVerifier)
│       ├── blockchain/     # contract.js (address + ABI), anchor.js (MetaMask + chain reads),
│       │                   #   anchorStore.js (anchoring progress + retry)
│       ├── store/          # projectsStore.js — API-backed shared project state
│       ├── style/          # Per-dashboard CSS files
│       ├── constants/      # categories.js
│       └── api.js          # All fetch wrappers
├── backend/
│   ├── accounts/           # Custom User model, auth, password reset, audit log, throttling
│   └── procurement/        # Supplier, Project, Bid, Award, Document, Notification models + REST API
│       ├── blockchain.py   # Hashing, canonical payloads, anchor recording, optional web3 signing
│       └── management/
│           └── commands/
│               ├── seed.py       # Demo data + role accounts
│               └── backup_db.py  # Manual DB export
├── render.yaml             # Render deployment blueprint
├── BLOCKCHAIN.md           # Blockchain setup + end-to-end demo guide
└── README.md
```

---

## User Roles

| Role         | Access |
|--------------|--------|
| **Admin**    | Creates Staff, BAC and Head accounts; reviews suppliers; Activity Logs; reports. With the BAC workflow off, also prepares, publishes, evaluates and awards |
| **Procurement Staff** | (BAC workflow on) Prepares and publishes projects, drafts BAC Resolutions, records in-person votes, issues the BAC Resolution, NOA and NTP |
| **BAC Committee** | (BAC workflow on) Evaluates every bid, post-qualifies (Chairperson), votes on the resolution with a comment |
| **Head**     | Approves projects or flags documents for revision; approves the award recommended by the BAC |
| **Supplier** | Registers, browses eligible projects, submits bids, tracks status, receives the award documents |
| **Public**   | Views open biddings and awarded contracts and verifies the blockchain trail (no login required) |

---

## Getting Started (Local Development)

### Prerequisites
- Python 3.11+
- Node.js 18+

### 1. Clone the repository

```bash
git clone https://github.com/Kenth08/CAPSTONE-BIDDING-SYSTEM.git
cd CAPSTONE-BIDDING-SYSTEM
```

### 2. Backend setup

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

pip install -r requirements.txt

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your database credentials (or leave DB_* blank to use SQLite)

python manage.py migrate
python manage.py seed        # loads demo data and role accounts (local SQLite only —
                             # refuses remote DBs; add --wipe-local-data to replace existing data)
python manage.py runserver   # http://127.0.0.1:8000
```

### 3. Frontend setup

```bash
cd frontend
npm install
npm run dev                  # http://localhost:3000
```

### 4. Blockchain setup (optional)

The app runs fine without this — transitions are still hashed and stored, records
just show "not anchored". To enable on-chain anchoring, deploy
`contracts/ProcurementLedger.sol` to Sepolia via Remix + MetaMask and put the
address in `frontend/.env` (`VITE_LEDGER_ADDRESS`). Full walkthrough:
**[BLOCKCHAIN.md](BLOCKCHAIN.md)**.

---

## Demo Accounts

| Username   | Role     | Notes |
|------------|----------|-------|
| `admin`    | Admin    | Django superuser — also access `/admin/` |
| `head`     | Head     | |
| `supplier` | Supplier | Pre-verified demo account |

Passwords are set when running `python manage.py seed`. Check the seed command output or ask the system administrator for credentials.
Staff and BAC Committee accounts are created by the Admin under **Users**; their temporary password arrives by email.

Designated **test accounts for the hosted system** are given to the evaluator in the LMS submission, not in this repository.

> **Note:** Admin and Head accounts log in with a plain username (not an email) and are asked for an authenticator-app code when MFA is required.

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | Django secret key (auto-generated if not set in dev) |
| `DEBUG` | `True` for development, `False` in production |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection (Supabase). Leave unset to use SQLite locally |
| `FRONTEND_URL` | Frontend origin for CORS and password reset links (e.g. `https://your-app.vercel.app`) |
| `BREVO_API_KEY` | Sends email through Brevo's HTTPS API instead of SMTP. Needed on Render's free plan, which blocks outbound SMTP ports. Takes priority over `EMAIL_HOST`; `DEFAULT_FROM_EMAIL` must be a sender verified in Brevo |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | SMTP settings for email delivery (password reset, MFA codes, email verification). Unset (and no `BREVO_API_KEY`) = console backend |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL` | S3-compatible file storage (Supabase Storage or AWS S3). Unset = local media/ folder |
| `LEDGER_CONTRACT_ADDRESS`, `SEPOLIA_RPC_URL` | Deployed ProcurementLedger address + Sepolia RPC. Optional — see [BLOCKCHAIN.md](BLOCKCHAIN.md) |
| `BLOCKCHAIN_ANCHORING_ENABLED` | `False` disables anchoring entirely (default `True`) |
| `BLOCKCHAIN_SERVER_SIGNING`, `BLOCKCHAIN_PRIVATE_KEY` | Optional server-side signing with web3.py instead of MetaMask. Off by default |
| `TEMP_PASSWORD_HOURS` | How long an emailed temporary password works (default `72`) |
| `EMAIL_LOGO_URL` | Logo image in branded emails (default `FRONTEND_URL/email-logo.png`) |
| `NOTIFICATION_STREAM_SECONDS`, `NOTIFICATION_STREAM_INTERVAL`, `NOTIFICATION_STREAM_MAX_PER_PROCESS` | Real-time notification stream: length of one stream (default `25` s), how often it checks (default `2` s), and the most streams one server process holds at once (default `4`; keep it below the Gunicorn thread count) |

A complete template with every variable is in [backend/.env.example](backend/.env.example) (and [frontend/.env.example](frontend/.env.example)). Never commit a real `.env`.

### Frontend (`frontend/.env`)

| Variable | Description |
|----------|-------------|
| `VITE_API_URL` | Backend API base URL (e.g. `https://your-api.onrender.com/api`). Defaults to `http://127.0.0.1:8000/api` |
| `VITE_LEDGER_ADDRESS` | Deployed ProcurementLedger contract address on Sepolia. Unset = records stay "not anchored" |
| `VITE_SEPOLIA_RPC_URL` | Read-only Sepolia RPC for the public verification page. Defaults to a public endpoint |

---

## API Overview

Base URL: `http://127.0.0.1:8000/api/`

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/auth/login/` | Login with username/email + password. Returns JWT tokens + user info. If MFA is enabled, returns `mfa_required: true` instead |
| `POST` | `/auth/mfa/setup/` | Start authenticator enrolment after a correct password |
| `POST` | `/auth/mfa/verify/` | Submit the authenticator or backup code to complete login |
| `POST` | `/auth/logout/` | Blacklist refresh token |
| `POST` | `/auth/refresh/` | Refresh access token |
| `GET` | `/auth/me/` | Current user (includes `must_change_password`) |
| `POST` | `/auth/password/change/` | Change your password (required after a temporary password) |
| `POST` | `/auth/register/supplier/` | Supplier self-registration (multipart); emails a verification link |
| `POST` | `/auth/verify-email/confirm/`, `/auth/verify-email/resend/` | Confirm the emailed link / send a new one |
| `POST` | `/auth/password/reset/` | Request password reset email |
| `POST` | `/auth/password/reset/confirm/` | Confirm password reset |

### Resources (require `Authorization: Bearer <access>`)
| Endpoint | Description |
|----------|-------------|
| `/projects/` | Project CRUD + `publish`, `approve`, `request-revision`, `resubmit-documents`, `bid` actions (`reject` is retired and always answers 403) |
| `/suppliers/` | Supplier list/detail + `approve`, `reject`, `request-revision`, `resubmit` actions |
| `/bids/` | Bid list/detail + `qualify`, `disqualify`, `select-winner`, `request-revision`, `resubmit-documents` actions |
| `/awards/` | Award records + `documents` action (upload a signed BAC Resolution / NOA / NTP, each anchored on-chain) |
| `/documents/` | Supplier compliance document records |
| `/notifications/` | In-app notifications + `mark-read` (all), `{id}/read`, `{id}/unread`, `unread-count` |
| `/notifications/stream/` | Real-time notification events (Server-Sent Events) for the signed-in user |
| `/auth/users/` | Admin: create (temporary password emailed) and manage Staff, BAC and Head accounts; `{id}/resend-credentials/` |
| `/auth/audit-logs/` | Admin: Activity Logs with `q`, `role`, `module`, `action`, `status`, `date_from`, `date_to`, `page` |
| `/public/procurement/` | Public procurement results (no auth required) |

### Blockchain anchoring
Every transition endpoint above additionally returns an `anchor` object (`{ id, stage, data_hash, attach_url, … }`) — the hash to write on-chain and where to post the confirmed transaction back.

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/projects/{id}/anchor/` | Record a confirmed Sepolia tx for a project anchor (Admin or Head) |
| `POST` | `/bids/{id}/anchor/` | Record a confirmed tx for a bid anchor (scoped to your own bids) |
| `POST` | `/awards/{id}/anchor/` | Record a confirmed tx for an award anchor (Admin) |
| `GET` | `/projects/{id}/anchors/` | A procurement's full anchor trail |
| `GET` | `/public/procurement/{code}/anchors/` | Public trail for one procurement code — hashes only, **no auth required** |

---

## Deployment

The app is deployed using:
- **Backend** → [Render](https://render.com) (Web Service, Gunicorn)
- **Frontend** → [Vercel](https://vercel.com)
- **Database** → [Supabase](https://supabase.com) (PostgreSQL)
- **File Storage** → Supabase Storage (S3-compatible)

### Deploy via Render Blueprint

```bash
# Push to GitHub, then in Render:
# New → Blueprint → select this repository
# Fill in environment variables in the Render dashboard
```

### Scheduled jobs (cron)

Run daily (for example at 08:00 Philippine time) from Heroku Scheduler, a Render Cron Job or Windows Task Scheduler:

```bash
cd backend
python manage.py send_deadline_reminders   # bidding closes tomorrow → suppliers; bidding closed → procurement office
python manage.py notify_document_expiry    # expiring / missing supplier documents
```

Both are safe to repeat: each message is sent once. Add `--dry-run` to preview.

### Manual backup

```bash
python manage.py backup_db              # saves to backups/ folder (+ a .sha256 checksum)
python manage.py backup_db -o /my/path  # custom output directory
python manage.py backup_db --verify <file>   # prove a backup is readable; writes nothing
python manage.py audit_ledger           # check the database against the blockchain (read-only)
```

Restoring, and what to do after an attack: **[RECOVERY.md](RECOVERY.md)**.

---

## Procurement Flow Diagram

```
Admin creates project (Planning)
        │
        ▼
Head reviews → Approve / Flag documents for revision
        │
        ▼ (approved)
Admin publishes → Bidding deadline computed (today + bidding period)
        │
        ▼
Eligible suppliers submit bids (with documents)
        │
        ▼
Admin evaluates bids → Qualify / Disqualify / Flag bid documents
        │
        ▼
Admin selects winner → Award created, delivery date computed
        │
        ▼
Public Results Portal shows awarded contract
```

Each arrow above also writes one hash to the blockchain ledger, so the finished
trail can be replayed and verified by anyone from the public portal — see
[BLOCKCHAIN.md](BLOCKCHAIN.md).

---

## Development Team

| Name | Role and responsibilities |
|------|---------------------------|
| Kenth Charles Repollo | Project Leader / Lead Developer: system design, backend, frontend and blockchain integration |
| Jeff Mico Guerra | Documentation: user manual, technical documents and submission requirements |
| Kurt John Philip Pacia | System Analyst: requirements, process analysis, diagrams and testing |

Davao del Norte State College — Institute of Computing, BSIT 4C, A.Y. 2026–2027.

---

## License

This project was developed as an academic capstone project.
