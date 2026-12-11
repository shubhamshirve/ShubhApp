# E-Bill Platform — Pending Tasks, Security Audit & Code Map

**Baseline Version:** V9.69 (Latest Stable: V9.67)  
**Last Audited:** 2026-12-11  

> **MANDATORY PRE-PUSH WORKFLOW:** Before pushing any commit to Git (`origin`, `live`, or any branch), **ALWAYS review this file (`memory/PENDING_TASKS.md`), summarize open/high-priority items, and explicitly ask the user whether they want to fix any task from this list before pushing.** Do not push until the user confirms.

---

## 1. Security Vulnerabilities & Hardening

### Critical Severity
- [ ] **SEC-01 (Critical): Enforce Razorpay Webhook Signature Verification** (`backend/routers/webhooks.py:247-285`)
  - *Issue:* `razorpay_webhook` accepts incoming JSON without verifying `X-Razorpay-Signature`. Any unauthenticated caller guessing an `invoice_number` or Razorpay order ID can forge `payment.captured` and mark invoices paid.
  - *Fix:* Always verify HMAC-SHA256 `X-Razorpay-Signature` against the platform or operator Razorpay webhook secret; reject with `401`/`403` when missing or invalid.

- [ ] **SEC-02 (Critical): Fix Cashfree Webhook Verification Bypass** (`backend/routers/webhooks.py:325-329`)
  - *Issue:* Signature check only runs inside `if sig_hdr and secret_for_verify:`. Omitting `x-webhook-signature` bypasses verification completely.
  - *Fix:* Fail closed (`HTTP 401`) whenever the webhook secret, `x-webhook-signature`, or `x-webhook-timestamp` is missing or fails HMAC verification.

- [ ] **SEC-03 (Critical): Remove/Protect Unauthenticated `POST /api/seed`** (`backend/server.py:228-315`)
  - *Issue:* `POST /api/seed` requires zero authentication and returns hardcoded `admin@saas.com` / `admin123` if no admin exists (e.g., fresh deploy or partial restore).
  - *Fix:* Remove `/api/seed` from the production web API and move admin bootstrapping to an explicit CLI command or one-time environment-gated secret token.

- [x] **SEC-04 (Critical): Remove Legacy OTP-Bypass Registration Endpoint** (`backend/routers/auth.py:398`)
  - *Issue:* `POST /api/auth/register` remains active alongside `/register-init` + `/verify-otp`, creating verified operator accounts without email OTP verification (and skipping trial bonus logic).
  - *Resolution:* Replaced handler with `410 Gone` (`include_in_schema=False`), blocking direct OTP-free operator creation.

### High Severity
- [ ] **SEC-05 (High): Hash Passwords & OTPs Before Storing in MongoDB** (`backend/routers/auth.py:159`, `backend/routers/admin.py:2127-2136`)
  - *Issue:* `pending_registrations` stores plaintext user `password` and plaintext 6-digit OTP; `password_recovery` and `admin_reset_otp` store OTPs in plaintext.
  - *Fix:* Call `hash_password()` before inserting into `pending_registrations`, hash OTPs with keyed HMAC/SHA-256, and enforce MongoDB TTL indexes (`expireAfterSeconds`).

- [ ] **SEC-06 (High): Enforce `config.py` Security Controls (`API_DOCS_ENABLED`, Rate Limiting, Upload/JSON Size Limits)** (`backend/config.py:77,89-94`, `backend/server.py:77`)
  - *Issue:* `config.py` declares `API_DOCS_ENABLED = IS_DEVELOPMENT`, `RATE_LIMIT_ENABLED`, `RATE_LIMIT_REQUESTS_PER_MINUTE = 60`, `MAX_UPLOAD_SIZE = 50MB`, and `MAX_JSON_SIZE = 10MB`, but `server.py` never passes `docs_url`/`redoc_url`/`openapi_url` and has no rate-limit or request-size middleware.
  - *Fix:* Disable Swagger/ReDoc/OpenAPI when `API_DOCS_ENABLED` is `False`; implement sliding-window rate limiting (tightest on `/auth/*`, `/public/*`, `/webhooks/*`) and request body size guards.

- [ ] **SEC-07 (High): Remove Hardcoded Fallback Secrets & Resolve Backup Password Drift** (`backend/config.py`, `backend/routers/backup.py:21-22`, `backend/services/env_service.py:57`)
  - *Issue:* `config.py` has dev fallback `JWT_SECRET` / `BACKUP_PASSWORD`; `backup.py` defaults to `"Shubham@123"` while `env_service.py` defaults to `"ebill_default_bk_pw_2024"`.
  - *Fix:* Resolve backup password exclusively via `get_backup_password()`, remove hardcoded weak literals, and fail fast on production startup if `JWT_SECRET` or `BACKUP_PASSWORD` are unset.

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
- [ ] **SEC-12 (Low): Enforce Short TTL on Admin Impersonation Tokens** (`backend/dependencies.py`, `backend/routers/admin.py`)
  - *Issue:* Impersonation tokens bypass `active_session_id` checks; cap impersonation JWT expiry to 15–30 minutes.
- [ ] **SEC-13 (Low): Run Backend Docker Container as Non-Root User** (`backend/Dockerfile`)
  - *Fix:* Add non-root `USER appuser` before `CMD`.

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

- [ ] **FLOW-05: Complete Tenant Purge on Operator Delete & Audit System Reset Manifest** (`backend/routers/admin.py`)
  - *Issue:* Operator deletion leaves behind `whatsapp_web_templates` and `support_tickets`; system reset omits/retains collections inconsistently.

- [ ] **FLOW-06: Align Frontend Route RBAC & Backend Read-Only Guards** (`frontend/src/App.js`, `frontend/src/components/Layout.jsx:117-125`, `backend/routers/support.py`)
  - *Issues:*
    1. `App.js` permits `staff` role on `/operator/subscription` even though `OperatorSidebar` hides it (`require_operator_no_staff` / route guard mismatch).
    2. `support.py` does not call `check_operator_read_only` before creating/replying to tickets.
    3. `Layout.jsx` `handleLogout` calls async `logout()` without `await` before navigating to `/login`.

---

## 3. Performance, Architecture & Maintainability (`P1`)

- [ ] **PERF-01: Replace Window-Focus Polling with `401` Interceptor & Cached Feature Flags** (`frontend/src/App.js:111-113`)
  - *Issue:* Re-fetches `/auth/me` and `/operator/features` on every tab focus + every 60s. Use an Axios `401` response interceptor and cached `staleTime` checks.
- [ ] **PERF-02: Fix N+1 Operator Lookup in Support Ticket Listing** (`backend/routers/support.py`)
  - *Issue:* `admin_list_tickets` calls `db.operators.find_one(...)` inside a loop; replace with batch `$in` lookup.
- [ ] **PERF-03: Add Compound MongoDB & TTL Indexes** (`backend/server.py`)
  - Add compound indexes on `invoices (operator_id, deleted_at, status, created_at)`, `invoices (operator_id, subscriber_id, deleted_at)`, `subscribers (operator_id, deleted_at, status)`, and 90-day TTL indexes on `audit_logs.created_at` & `whatsapp_message_logs.created_at`.
- [ ] **ARCH-01: Persist Background Runner History in MongoDB** (`backend/services/background_runner.py`)
  - `_RUN_HISTORY` is stored in-memory (`_MAX_HISTORY = 100`) and lost on restart; persist run logs in `db.background_jobs`.
- [ ] **ARCH-02: Modularize Monolithic Files**
  - Split `backend/routers/operator.py` (4,296 lines), `backend/routers/admin.py` (2,837 lines), `frontend/src/pages/admin/Settings.jsx` (2,349 lines), and `frontend/src/pages/operator/Invoices.jsx` (1,733 lines) into focused domain modules.

---

## 4. Feature & UX Enhancements (`P2`)

- [ ] **FEAT-01: Subscriber Self-Service Mini-Portal** — View invoice history, active plan validity, and download receipts using secure tokenized links.
- [ ] **FEAT-02: Dry-Run Preview & Validation Summary for CSV Bulk Uploads** — Show per-row validation errors before queueing `JobQueueService` jobs, plus a top-bar Activity Bell tracking background jobs.
- [ ] **FEAT-03: Mobile Collection Quick-Action UX** — One-tap field collection flow (record Cash/UPI + generate receipt + send via WhatsApp Web).
- [ ] **FEAT-04: Configurable Staged Dunning Cadence** — Automated multi-stage reminders (`T-3` pre-due, `T+1` overdue, `T+7` final notice).
- [ ] **FEAT-05: WhatsApp Delivery Funnel & One-Click Retry** — Surface `Sent -> Delivered -> Read -> Failed (Reason)` counts with retry action.
- [ ] **FEAT-06: GSTR-1 Export & Tax Reconciliation** — B2B (with subscriber GSTIN) + B2C summary Excel/JSON exports.
- [ ] **FEAT-07: Global Command Palette (`Ctrl+K`)** — Instant search across subscriber name, phone, `EB` ID, cable/internet hardware IDs, and invoice numbers.

---

## 5. Fast Navigation Code Map

| Area | Primary Files |
| :--- | :--- |
| **Infra & Proxy** | `Caddyfile`, `docker-compose.prod.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` |
| **Core & Security** | `backend/server.py`, `backend/config.py`, `backend/database.py`, `backend/dependencies.py`, `backend/models.py`, `backend/sanitization.py`, `backend/utils.py`, `backend/audit.py`, `backend/error_logger.py` |
| **Auth & Sessions** | `backend/routers/auth.py`, `frontend/src/App.js`, `frontend/src/components/Layout.jsx`, `frontend/src/lib/browserCache.js` |
| **Billing & Invoices** | `backend/services/invoice_helpers.py`, `backend/services/invoice_view_service.py`, `backend/services/pdf_service.py`, `backend/routers/operator.py`, `backend/routers/public.py`, `frontend/src/pages/operator/Invoices.jsx`, `frontend/src/pages/PublicInvoice.jsx` |
| **Payments & Wallet** | `backend/services/payment_gateway_service.py`, `backend/services/razorpay_service.py`, `backend/services/cashfree_service.py`, `backend/routers/wallet.py`, `backend/routers/webhooks.py`, `frontend/src/lib/paymentCheckout.js` |
| **WhatsApp & Email** | `backend/services/whatsapp_service.py`, `backend/services/email_service.py`, `frontend/src/lib/whatsappWeb.js`, `frontend/src/components/WhatsAppWebTemplatesEditor.jsx`, `frontend/src/pages/operator/WhatsAppStats.jsx`, `frontend/src/pages/admin/WhatsAppStats.jsx` |
| **Cron & Background** | `backend/services/cron_service.py`, `backend/services/background_runner.py`, `backend/services/job_queue_service.py`, `backend/services/scheduler_settings.py` |
| **Admin & Backup** | `backend/routers/admin.py`, `backend/routers/backup.py`, `backend/routers/support.py`, `backend/services/env_service.py`, `backend/services/global_settings_store.py`, `frontend/src/pages/admin/Settings.jsx` |
