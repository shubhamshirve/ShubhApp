# E-Bill Platform — Pending Tasks, Security Audit & Code Map

**Baseline Version:** V9.82 (Latest Stable: V9.67)  
**Last Audited:** 2026-12-17  
**Last Weekly Reminder:** 2026-12-17  

> **WEEKLY REMINDER WORKFLOW:** Do **not** ask about `memory/PENDING_TASKS.md` before every `git push`. Surface a brief weekly reminder of open Critical/High items only when `>= 7` days have elapsed since `**Last Weekly Reminder:**` (and update that date when reminding). Always update `memory/PENDING_TASKS.md`, `memory/CHANGELOG.md`, `memory/agent-handoff.md`, `memory/ROADMAP.md`, and `README.md` before pushing.

---

## 1. Security Vulnerabilities & Hardening

### Critical Severity
- [ ] **SEC-01 (Critical): Enforce Razorpay Webhook Signature Verification** (`backend/routers/webhooks.py:247-285`)
  - *Issue:* `razorpay_webhook` accepts incoming JSON without verifying `X-Razorpay-Signature`. Any unauthenticated caller guessing an `invoice_number` or Razorpay order ID can forge `payment.captured` and mark invoices paid.
  - *Fix:* Always verify HMAC-SHA256 `X-Razorpay-Signature` against the platform or operator Razorpay webhook secret; reject with `401`/`403` when missing or invalid.

- [ ] **SEC-02 (Critical): Fix Cashfree Webhook Verification Bypass** (`backend/routers/webhooks.py:325-329`)
  - *Issue:* Signature check only runs inside `if sig_hdr and secret_for_verify:`. Omitting `x-webhook-signature` bypasses verification completely.
  - *Fix:* Fail closed (`HTTP 401`) whenever the webhook secret, `x-webhook-signature`, or `x-webhook-timestamp` is missing or fails HMAC verification.

- [x] **SEC-03 (Critical): Auto-Remove Unauthenticated `POST /api/seed` Once Admin Exists** (`backend/server.py`)
  - *Resolution:* Added `_remove_seed_route()` and `ensure_seed_route_state()` in `server.py`. On `startup_event`, if any non-deleted admin user exists in MongoDB, `/api/seed` is immediately unregistered from the router. Calling `POST /api/seed` also checks DB admin state first (unregistering and returning `404` if an admin was seeded out-of-band) and auto-removes `/api/seed` immediately after initial seeding completes.

- [x] **SEC-04 (Critical): Remove Legacy OTP-Bypass Registration Endpoint** (`backend/routers/auth.py:398`)
  - *Issue:* `POST /api/auth/register` remains active alongside `/register-init` + `/verify-otp`, creating verified operator accounts without email OTP verification (and skipping trial bonus logic).
  - *Resolution:* Replaced handler with `410 Gone` (`include_in_schema=False`), blocking direct OTP-free operator creation.

### High Severity
- [ ] **SEC-05 (High): Hash Passwords & OTPs Before Storing in MongoDB** (`backend/routers/auth.py:159`, `backend/routers/admin.py:2127-2136`)
  - *Issue:* `pending_registrations` stores plaintext user `password` and plaintext 6-digit OTP; `password_recovery` and `admin_reset_otp` store OTPs in plaintext.
  - *Fix:* Call `hash_password()` before inserting into `pending_registrations`, hash OTPs with keyed HMAC/SHA-256, and enforce MongoDB TTL indexes (`expireAfterSeconds`).

- [x] **SEC-06 (High): Enforce `config.py` Security Controls (`API_DOCS_ENABLED`, Rate Limiting, Upload/JSON Size Limits)** (`backend/config.py:77,89-94`, `backend/server.py:77-190`)
  - *Resolution:* Wired `docs_url`/`redoc_url`/`openapi_url` to `API_DOCS_ENABLED` in `server.py`, and added `security_controls_middleware` enforcing `MAX_UPLOAD_SIZE` (50 MB) / `MAX_JSON_SIZE` (10 MB) and sliding-window `RATE_LIMIT_ENABLED` (`RATE_LIMIT_REQUESTS_PER_MINUTE`, stricter cap on `/api/auth/*`, exempting `/api/health` and `/api/webhooks/*`).

- [x] **SEC-07 (High): Remove Hardcoded Fallback Secrets & Resolve Backup Password Drift** (`backend/config.py`, `backend/routers/backup.py`, `backend/services/env_service.py`)
  - *Resolution:* Removed hardcoded fallback secret literals across `config.py`, `backup.py`, and `env_service.py`; `config.py` enforces strong non-default secrets in production and generates ephemeral random secrets in dev; `get_backup_password()` resolves DB `env_settings` -> `BACKUP_PASSWORD` env -> non-prod fallback cleanly.

- [x] **SEC-08 (High): Fix Non-Atomic Wallet Race Conditions** (`backend/routers/wallet.py:28-145`)
  - *Issue:* `credit_wallet` and `deduct_wallet` perform read-modify-`$set` in Python, risking lost updates or overdrafts during concurrent sends/cron/verification.
  - *Resolution:* Switched `get_or_create_wallet`, `credit_wallet`, `deduct_wallet`, suspension/unsuspension flags, and `verify_topup_payment` order claiming to atomic `find_one_and_update` + `$inc` + `$gte` balance preconditions and idempotency keys.

- [ ] **SEC-09 (High): Tighten CORS, Global Caddy Security Headers & `/uploads` Access** (`backend/server.py`, `Caddyfile:4-9`)
  - *Issue:* CORS uses `allow_methods=["*"]` and `allow_headers=["*"]` with `allow_credentials=True`; Caddy applies security headers on `header /` rather than globally; `/uploads/{filename:path}` is publicly readable without auth.
  - *Fix:* Whitelist explicit methods/headers in CORS, move Caddy `header` block to apply across all routes, and gate non-logo private uploads behind auth/signed URLs.

### Medium / Low Severity
- [x] **SEC-10 (Medium): Validate Support Payloads with `SanitizedModel`** (`backend/routers/support.py`, `backend/models.py`)
  - *Resolution:* Added `SupportTicketCreate`, `SupportTicketReplyCreate`, and `SupportTicketStatusUpdate` (`SanitizedModel` subclasses) across all operator and admin support write endpoints while preserving `HTTP 400` validation semantics.
- [ ] **SEC-11 (Medium): Prevent Public Invoice Enumeration** (`backend/routers/public.py`)
  - *Issue:* Sequential `INV-` numbers allow enumerating `/api/public/invoice/{invoiceRef}`. Add an unguessable HMAC token or random `public_token` (with optional backward-compat grace period if desired).
- [x] **SEC-12 (Low): Enforce 30-Minute TTL on Admin Impersonation Tokens** (`backend/utils.py`, `backend/dependencies.py`, `backend/routers/admin_modules/operators.py`)
  - *Resolution:* Set `IMPERSONATION_TOKEN_TTL_MINUTES = 30` in `utils.py` (`create_token` caps any token with `impersonated_by` to 30m max and includes `iat`), updated `impersonate_operator` to issue 30-minute JWT/cookies (`max_age=1800`, `expires_in=1800`), and updated `get_current_user` in `dependencies.py` to enforce max impersonation lifetime and active admin check.
- [x] **SEC-13 (Low): Run Backend Docker Container as Non-Root User** (`backend/Dockerfile`, `docker/init-env.sh`)
  - *Resolution:* Added non-root `appuser` (`uid/gid 10001`), `--chown=appuser:appuser`, owned `/app` and `/uploads` directories, and `USER appuser` in `backend/Dockerfile`, plus `chown -R 10001:10001` on `dbbackups` in `docker/init-env.sh`.

---

## 2. Wrong Flows, Broken Logic & Technical Debt

- [ ] **FLOW-01: Fix Partial-Payment Mismatch on Public Invoices & Payment Links** (`backend/routers/public.py:130-162, 250-294`, `backend/routers/operator.py:3115`)
  - *Issue:* `create_public_payment_order` and `create_payment_link` bill the full `final_amount` instead of `balance_due = max(0, final_amount - amount_paid)` on `partial` invoices. Public `verify-payment` marks `status="paid"` without syncing `amount_paid` / `payments_received` or sending WhatsApp payment confirmation, and `create_payment_link` does not block already `paid`/`cancelled`/`consolidated` invoices.

- [x] **FLOW-02: Remove Dead Payment Gateway Stub & Zombie WhatsApp WebJS Code** (`backend/routers/operator.py`, `backend/config.py`, `frontend/src/pages/operator/Settings.jsx`)
  - *Resolution:* Removed unreachable lines after HTTP 403 in `configure_payment_gateway`, deleted all decommissioned `/whatsapp-webjs/*` routes & `WHATSAPP_WEBJS_URL`, and stripped unused `waWebStatus`/QR polling code & imports from `Settings.jsx` while keeping editable WhatsApp Web templates intact.

- [x] **FLOW-03: Fix Backup & Restore Gaps** (`backend/routers/backup.py`, `backend/database.py`, `backend/server.py`)
  - *Resolution:* Added `whatsapp_web_templates` to `COLLECTIONS` in `backup.py`, extracted `ensure_indexes(target_db)` into `database.py`, and invoked it both on startup (`server.py`) and after `_do_restore()` (`backup.py`) to rebuild `whatsapp_message_logs.message_id` and `webhook_events.received_at` indexes.

- [x] **FLOW-04: Replace Bounded `to_list(1000)` in Cron Jobs with Cursor Streaming** (`backend/services/cron_service.py`)
  - *Resolution:* Added `_stream_cursor()` (`batch_size(500)` + `async for`) and replaced all bounded `.to_list(500|1000|5000)` batch loops in `CronJobService` and cron entrypoints so no operators, subscribers, or invoices are silently skipped past 1,000 records.

- [x] **FLOW-05: Complete Tenant Purge on Operator Delete & Audit System Reset Manifest** (`backend/routers/admin.py`)
  - *Resolution:* Added `whatsapp_web_templates`, `support_tickets`, `support_replies`, and `background_jobs` (plus `deleted_subscribers`) to `delete_operator`; expanded `execute_system_reset` to purge `support_replies`, `whatsapp_web_templates`, `whatsapp_message_logs`, `background_jobs`, `pending_registrations`, and `password_recovery` while preserving admin-level config/templates/plans/backups.

- [x] **FLOW-06: Align Frontend Route RBAC & Logout Race While Preserving Read-Only Support Access** (`frontend/src/App.js`, `frontend/src/components/Layout.jsx`, `backend/routers/operator.py`, `backend/routers/support.py`)
  - *Resolution:*
    1. Marked `/operator/subscription` `operatorOnly: true` in `OperatorSidebar` (`Layout.jsx`), restricted `/operator/subscription` in `App.js` to `allowedRoles={["operator"]}`, and updated operator `/addons/store`, `/checkout/*`, `/subscription`, and `/renew-subscription` endpoints to `require_operator_no_staff`.
    2. Confirmed and documented in `support.py` & `Layout.jsx` that read-only operators keep full access to `/operator/support` (listing, creating, viewing, and replying to tickets) and added a quick **Support** button alongside **Renew Now** in the read-only banner.
    3. Updated `handleLogout` in both `AdminSidebar` and `OperatorSidebar` (`Layout.jsx`) to `await logout()` before navigating to `/login`.

---

## 3. Performance, Architecture & Maintainability (`P1`)

- [x] **PERF-01: Replace Window-Focus Polling with `401` Interceptor & Cached Feature Flags** (`frontend/src/App.js`)
  - *Resolution:* Removed window `focus` event listener and 60s `verifySession` polling loop; added single-flight `loggingOutRef` protection to the Axios `401` response interceptor and 5-minute `staleTime` caching (`featuresCacheRef`) for `/operator/features`.
- [x] **PERF-02: Fix N+1 Operator Lookup in Support Ticket Listing** (`backend/routers/support.py`)
  - *Resolution:* Replaced the per-ticket `db.operators.find_one(...)` loop inside `admin_list_tickets` with a single batched `$in` query across unique `operator_id` values.
- [x] **PERF-03: Add Compound MongoDB & TTL Indexes** (`backend/database.py`, `backend/audit.py`, `backend/services/whatsapp_service.py`, `backend/routers/backup.py`)
  - *Resolution:* Expanded `ensure_indexes()` (invoked at startup and after backup restore) with compound indexes on `invoices`, `subscribers`, `deleted_subscribers`, `audit_logs`, and `whatsapp_message_logs`, plus 90-day TTL indexes on BSON `datetime` `ttl_indexed_at` (with JSON datetime backup/restore serialization).
- [x] **ARCH-01: Persist Background Runner History in MongoDB** (`backend/services/background_runner.py`, `backend/routers/admin_modules/dashboard_audit_cron_reset.py`, `backend/routers/backup.py`)
  - *Resolution:* Added BSON-safe serialization and `db.background_jobs` upsert persistence (`runner="thread"`, preserving `queued`/`running`/`completed`/`failed` statuses and never using `"pending"` so `JobQueueService` never claims thread records), plus `get_background_run_status_async()` / `list_background_runs_async()` so cron and backup run status endpoints survive restarts while synchronous `get_background_run_status()` remains backward-compatible.
- [x] **ARCH-02: Modularize Monolithic Files**
  - *Resolution:* Split `backend/routers/operator.py` into 9 domain sub-modules under `backend/routers/operator_modules/` and `backend/routers/admin.py` into 6 domain sub-modules under `backend/routers/admin_modules/` wired through `ModuleFacadeProxy` (`backend/routers/_module_proxy.py`) with 100% route ordering & monkeypatch compatibility. Extracted `frontend/src/pages/admin/Settings.jsx` into 8 tab components under `frontend/src/components/admin/settings/` and `frontend/src/pages/operator/Invoices.jsx` into 5 UI components under `frontend/src/components/operator/invoices/`.

---

## 4. Feature & UX Enhancements (`P2`)

- [ ] **FEAT-01: Subscriber Self-Service Mini-Portal** — View invoice history, active plan validity, and download receipts using secure tokenized links.
- [ ] **FEAT-02: Dry-Run Preview & Validation Summary for CSV Bulk Uploads** — Show per-row validation errors before queueing `JobQueueService` jobs, plus a top-bar Activity Bell tracking background jobs.
- [ ] **FEAT-03: Mobile Collection Quick-Action UX** — One-tap field collection flow (record Cash/UPI + generate receipt + send via WhatsApp Web).
- [ ] **FEAT-04: Configurable Staged Dunning Cadence** — Automated multi-stage reminders (`T-3` pre-due, `T+1` overdue, `T+7` final notice).
- [ ] **FEAT-05: WhatsApp Delivery Funnel & One-Click Retry** — Surface `Sent -> Delivered -> Read -> Failed (Reason)` counts with retry action.
- [ ] **FEAT-06: GSTR-1 Export & Tax Reconciliation** — B2B (with subscriber GSTIN) + B2C summary Excel/JSON exports.
- [ ] **FEAT-07: Global Command Palette (`Ctrl+K`)** — Instant search across subscriber name, phone, `EB` ID, cable/internet hardware IDs, and invoice numbers.
- [x] **FEAT-08: Expenses, Auto Monthly Staff Salaries, Plan Buying Cost & Profit/Loss Reports (`P1`)** — Approved specification & all 5 accepted suggestions (implemented & verified):
  - *Scope, Audit & Strict RBAC:* Add `operator_expenses` collection (`daily_expense`, `material_cost`, `salary`) + `backend/routers/operator_modules/expenses.py` + `frontend/src/pages/operator/Expenses.jsx`. Gate Staff access behind a **`manage_expenses`** checkbox in `Staff.jsx` (`StaffCreate`/`StaffUpdate`). Staff with `manage_expenses` can add/view `daily_expense` and `material_cost` entries, **cannot view `salary` entries, other staff salaries, or Profit & Loss margins**, and cannot delete (`require_operator_no_staff` for `DELETE`); log `expense_created` / `expense_updated` / `expense_deleted` to `audit_logs`.
  - *Staff Salary Auto-Monthly Consideration & Visibility Date:* Add `salary` field on `StaffCreate`/`StaffUpdate`/`StaffResponse` and `Staff.jsx` form. On staff create/update (when active and `salary > 0`), immediately upsert current-month (`YYYY-MM`) `"salary"` expense defaulting `expense_date` to the **1st of the month** (or staff creation date on the initial month) so monthly P&L filters always catch active salaries. Enforce uniqueness via `(operator_id, staff_id, salary_month)` unique partial index (`is_auto_salary=True, deleted_at=None`), schedule daily/monthly background sync (`cron_service.py` + `server.py`) + idempotent read ensure, and respect `is_manual_override=True` so bonus/leave adjustments are never overwritten.
  - *Plan Buying Cost & Historical Snapshots:* Add optional `buying_cost` field on `OperatorPlanCreate`/`OperatorPlanResponse` (`Plans.jsx` form with tip: *"Adding this cost will help in calculating profits in your reports."*), `plans/sample-csv`, and bulk upload. Scale `buying_cost` by tenure (`_price_for_tenure`) and snapshot onto invoice `line_items[]` in `build_invoice_payload` (`invoice_helpers.py`) & `_create_auto_invoice` (`cron_service.py`), falling back to current plan `buying_cost` only for legacy invoices.
  - *Dashboard Aggregation (`announcements_dashboard.py`, `Dashboard.jsx`):* Compute monthly **Total Expenses**, **Daily Expenses**, **Material Costs**, and **Staff Salaries** via MongoDB `$group` aggregation (`operator_expenses.aggregate`) instead of unbounded `.to_list()`, showing monthly expense KPI cards (+ quick Add Expense action) and hiding salary totals from staff role.
  - *Profit & Loss Reports (`reports_audit_whatsapp.py`, `Reports.jsx`):* Add `GET /operator/reports/profit-loss` & UI **Profit & Loss** / **Expenses** tabs showing **both Collected Revenue and Billed Revenue**, computing Gross Profit against **Net/Base Revenue (Base − Discount, excluding GST)** while displaying **GST/Tax Collected** separately alongside Plan Buying Cost (COGS), Gross Profit, Operating Expenses (`daily_expense`, `material_cost`, `salary` via `$group`), Net Profit & Margin %, plus CSV/XLSX export.
  - *Infra, Indexes, Backup & Purge:* Add compound index `("operator_id", 1), ("deleted_at", 1), ("expense_date", -1), ("category", 1)` and unique auto-salary partial index in `database.py`, and include `"operator_expenses"` in `backup.py` `COLLECTIONS`, tenant delete purge (`operators.py`), and system reset (`dashboard_audit_cron_reset.py`).
- [ ] **INFRA-01: Update VPS Deployment for Private GitHub Repository** (`.github/workflows/docker-build-push.yml`, `.github/workflows/deploy.yml`) — Configure a read-only SSH Deploy Key (`~/.ssh/github_deploy`) on VPS (or fine-grained PAT secret), switch `/root/ebill` remote and workflow `git fetch` / `git pull` commands from unauthenticated `https://github.com/shubhamshirve/ShubhApp.git` to `git@github.com:shubhamshirve/ShubhApp.git`, and verify Docker Hub `docker login` on VPS if Docker Hub repositories are also made private.

---

## 5. Fast Navigation Code Map

| Area | Primary Files |
| :--- | :--- |
| **Infra & Proxy** | `Caddyfile`, `docker-compose.prod.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` |
| **Core & Security** | `backend/server.py`, `backend/config.py`, `backend/database.py`, `backend/dependencies.py`, `backend/models.py`, `backend/sanitization.py`, `backend/utils.py`, `backend/audit.py`, `backend/error_logger.py` |
| **Auth & Sessions** | `backend/routers/auth.py`, `frontend/src/App.js`, `frontend/src/components/Layout.jsx`, `frontend/src/lib/browserCache.js` |
| **Billing & Invoices** | `backend/services/invoice_helpers.py`, `backend/services/invoice_view_service.py`, `backend/services/pdf_service.py`, `backend/routers/operator.py`, `backend/routers/operator_modules/*`, `backend/routers/public.py`, `frontend/src/pages/operator/Invoices.jsx`, `frontend/src/components/operator/invoices/*`, `frontend/src/pages/PublicInvoice.jsx` |
| **Payments & Wallet** | `backend/services/payment_gateway_service.py`, `backend/services/razorpay_service.py`, `backend/services/cashfree_service.py`, `backend/routers/wallet.py`, `backend/routers/webhooks.py`, `frontend/src/lib/paymentCheckout.js` |
| **WhatsApp & Email** | `backend/services/whatsapp_service.py`, `backend/services/email_service.py`, `frontend/src/lib/whatsappWeb.js`, `frontend/src/components/WhatsAppWebTemplatesEditor.jsx`, `frontend/src/pages/operator/WhatsAppStats.jsx`, `frontend/src/pages/admin/WhatsAppStats.jsx` |
| **Cron & Background** | `backend/services/cron_service.py`, `backend/services/background_runner.py`, `backend/services/job_queue_service.py`, `backend/services/scheduler_settings.py` |
| **Admin & Backup** | `backend/routers/admin.py`, `backend/routers/admin_modules/*`, `backend/routers/backup.py`, `backend/routers/support.py`, `backend/services/env_service.py`, `backend/services/global_settings_store.py`, `frontend/src/pages/admin/Settings.jsx`, `frontend/src/components/admin/settings/*` |
