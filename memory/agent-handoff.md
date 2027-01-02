# Agent Handoff — E-Bill Platform

**Last Updated:** 2027-01-02
**Active Branch:** `live` (auto-deploys to production)
**Latest Version:** V9.94
**Latest Stable Update:** V9.67

---

## Current State

### Infrastructure
- Production server: `/root/ebill` on VPS
- Docker Compose: `docker-compose.prod.yml` (backend, frontend, mongodb, caddy, init-env)
- CI/CD: GitHub Actions on push to `live` → builds images → Docker Hub → SSH deploy
- Reboot Auto-Start: `vps-restart.sh` (`sudo bash vps-restart.sh --install` installs `ebill-autostart.service` / `@reboot` fallback; `sudo ./vps-restart.sh` pulls latest images and starts/recreates containers manually)
- WhatsApp WebJS service: **fully removed** (decommissioned in V8.6, source deleted)

### Auth & Sessions
- JWT with single active session enforcement per user (concurrent sessions allowed for `is_demo` Demo Account `demo@demo.in` / `Demo1234`, while all non-auth API write calls are blocked with `403 "Edits not possible in Demo Account"`)
- Strict Staff RBAC (`dependencies.py` + `frontend/src/utils/permissions.js`): `manage_*` implies `view_*`, staff dashboard hides operator financials/salaries/estimates/limits, and operator-only modules (Staff, Wallet, Announcements, Audit Logs, WA Stats, Settings, SaaS Payment History) reject staff (`require_operator_no_staff`)
- `POST /api/seed` automatically unregisters itself on startup, if an admin appears out-of-band, and right after initial seeding (`SEC-03` in `server.py`)
- Email OTP registration and password recovery (Resend + SMTP fallback); legacy unverified `POST /api/auth/register` disabled (`410 Gone`, `SEC-04`)
- Production config enforces `API_DOCS_ENABLED` (`False` disables `/docs`/`/redoc`/`/openapi.json`), request body size caps (`MAX_JSON_SIZE` / `MAX_UPLOAD_SIZE`), sliding-window rate limiting (`SEC-06` in `server.py`), and strong non-default `JWT_SECRET` & `BACKUP_PASSWORD` resolution (`SEC-07` in `config.py` / `env_service.py`)
- Admin impersonation flow with return capability (`IMPERSONATION_TOKEN_TTL_MINUTES = 30`, strictly capped to 30m TTL in `utils.py`, `operators.py`, and `dependencies.py`)
- Frontend `AuthContext` (`frontend/src/App.js`) handles session expiry via single-flight `401` interceptor and caches `/operator/features` for 5 minutes (`PERF-01`); sidebars `await logout()` cleanly, use unified `AppBanners` (`Layout.jsx`), keep Support accessible to read-only operators (`FLOW-06`), and align Auth, Public Invoice, Shell, Operator, and Admin views with the spreadsheet Teal Navy palette (`#0a4d7a` primary, `#0d65a0` hover, `#073554` pressed, `#e6f0f7` tint, `#f8fafc` bg, `#0f172a` text, `#475569` secondary, `tabular-nums`, `:focus-visible`)

### Subscribers
- Up to 5 plans per subscriber (stored as embedded array in subscriber document)
- Plan discounts carry `discount_validity` so auto/first-invoice generation applies a subscriber discount only when the invoice tenure matches the discount's configured tenure (`get_applicable_plan_discount()` in `backend/services/invoice_helpers.py`)
- Add/Edit Subscriber modal (`frontend/src/pages/operator/Subscribers.jsx`) uses stable `_rowKey` IDs across cached/fresh refreshes, preserves empty `plan_start_date` in edit mode, normalizes dates (`YYYY-MM-DD`/`DD-MM-YYYY`/`ISO`) & validities (`normalizeValidity`/`inferValidityFromDates`), falls back to `plan_name`/`VALIDITY_OPTIONS` when `plans` hasn't loaded or `plan_id` is missing, and includes optional `cable_hardware_id` and `internet_hardware_id` fields (`null` by default); `update_subscriber` preserves explicit `plan_expiry_date` and `get_operator_plans` returns unbounded plans (`.to_list(None)`)
- **Suspended Subscriber Delete & Deleted Users Archive**: Non-staff operators can delete suspended (`inactive` / `suspended`) subscribers (`DELETE /api/operator/subscribers/{id}`), archiving them to per-operator `deleted_subscribers` (included in backups/cleanup) and viewing them directly on `Subscribers.jsx` via the **Deleted Users** toggle beside **Bulk Upload** (`GET /api/operator/subscribers/deleted`); active subscribers cannot be deleted directly
- Invoice creation subscriber search (`GET /api/operator/subscribers/search` + `SearchableSubscriberSelect` in `Invoices.jsx`) includes `status` and displays `(Suspended)` after inactive/suspended subscriber names
- Bulk upload via CSV/XLSX: columns `cable_hardware_id`, `internet_hardware_id` (optional), `plan_name_1..5`, `plan_start_date_1..5`, `tenure_1..5`, `discount_1..5`
- Duplicate WhatsApp check on bulk upload; subscriber limit enforced from SaaS plan

### Invoices
- Multi-line invoices with operator branding
- Public links and public payment verification
- Manual payment link generation for operators
- **Remind All WhatsApp Payment Reminders**: Replaced `Bulk Upload` on Operator Invoices with **Remind All** (`GET /api/operator/invoices/remind-all/preview` + `POST /api/operator/invoices/remind-all`), letting operators select `pending`, `partial`, and/or `overdue` statuses while displaying eligible counts, ₹0.50/message deduction, and wallet check before dispatching reminders + per-send `deduct_wallet` in a background daemon thread (`_run_remind_all_worker`)
- **Invoice generation blocked when wallet balance < ₹50** (was ₹100)
- **Generate Payment Link button** visible for `status=pending` or `status=overdue` + gateway configured + `accept_payment_gateway=true` in invoice settings; `Mark as Paid` / `Record More Payment` also available for `overdue` invoices
- **Automatic Overdue Transition**: Pending invoices automatically transition to `overdue` when their IST calendar due date has passed (`is_due_date_passed()` & `sync_overdue_invoices()` in `backend/services/invoice_helpers.py`), enforced via daily cron (`00:10` IST), app startup, invoice create/update/bulk upload, and read endpoints (dashboard, invoices, reports, ledger, public invoice)
- **Pagination & Amount/Plan Sorting**: All lists across admin and operator pages use 15-per-page pagination (`ListControls.jsx` + backend `limit=15` defaults) and sortable amount columns, plus full sorting on Operator Plans (`Plan Name`, `Price`, `Base Validity`, `Available Tenures`, `Tax`, `Status` + toolbar Sort selector in `Plans.jsx`) and Admin SaaS Plans (`Name`, `Monthly Price`, `Per Invoice Price` selector in `SaaSPlans.jsx`) using natural case-insensitive string ordering in `sortItemsByField`
- **Invoices page** uses the Flat invoice table view by default (Flat / By Subscriber toggle and grouped view removed) and includes `partial` in status filter; `Edit Invoice` is enabled for both `pending` and `overdue` invoices (moving due date to today/future resets `overdue` → `pending`); uses direct subscriber lookup (`GET /operator/subscribers/{id}`), `fallbackLabel` on `PlanCombobox`, timezone-safe date parsing, and sends `selected_validity`
- **Cancellation revert**: Cancelling pending, overdue, partial, or already-`paid` invoices clears payment state (`amount_paid`, `payments_received`, `paid_at`, `payment_mode`, `payment_id`, `payment_link` after snapshotting to `cancelled_payment_snapshot`), reverts `subscriber.plans[]` expiry/start/status (and removes newly added plans) via `plan_sync_snapshot` + active-invoice reconciliation, and un-consolidates rolled-up invoices; `Invoices.jsx` provides a confirmation dialog explaining reverted payment/plan/consolidation changes
- **Total Collected parity**: Dashboard (`total_revenue`, `total_value_received_this_month`) and Payments (`/operator/payments`) share `invoice_helpers.py` (`get_invoice_collected_amount`, `build_payment_records`), counting `partial` invoices by amount received only
- **Cancelled invoices** shown as 5th card in operator dashboard
- **Payments tab** (`/operator/payments` / `GET /api/operator/payments`) lists received payments from `paid` + `partial` invoices with search, XLSX/CSV export, and print
- **Date formatting** standardized to `dd/mm/yyyy` via `frontend/src/utils/dateFormat.js`
- **Dashboard `total_pending_value` & `total_value_pending_this_month`**: Sum `pending`, `overdue`, and remaining unpaid balances of `partial` invoices using `get_invoice_pending_amount()` in `backend/services/invoice_helpers.py` (excluding `paid`, `cancelled`, and `consolidated`)

### Payments
- **Razorpay & Cashfree (`payment_gateway_service.py`, `razorpay_service.py`, `cashfree_service.py`)**: Platform/SaaS checkouts, wallet topups (`wallet.py`), renewal links, operator invoice payment links (`operator.py`), public invoice payments (`public.py`), and webhooks (`/api/webhooks/razorpay`, `/api/webhooks/cashfree`); frontend uses shared `openGatewayCheckout()` (`frontend/src/lib/paymentCheckout.js` + `cashfree.js` SDK v3); Cashfree secret prefix `cfsk_ma_test_` auto-selects Sandbox environment
- Direct UPI intent payments (Google Pay, PhonePe, Paytm, BHIM)
- Payment mode and date captured when operator manually marks paid

### WhatsApp
- WhatsApp Cloud API (Meta Business) via `WhatsAppService` in `whatsapp_service.py`
- **Template categories:**
  - `invoice_notification` — new invoice (before due date cron + auto-invoice)
  - `payment_reminder` — on due date
  - `payment_due_reminder` — **overdue** (days_diff < 0); separate template assigned in settings
  - `partial_payment` — **partial payment** (`status=partial`, persisted in `whatsapp_template_settings.partial_payment_template`); supports `amount_paid`, `amount_paid_raw`, `balance_due`, `balance_due_raw`
  - `payment_confirmation` — payment confirmed
  - `announcement` — bulk or targeted announcements (`SubscriberPicker` in `Announcements.jsx`, dispatched via `spawn_background_thread` with bounded concurrency)
  - `custom` — generic
- **Cron reminder logic** (`process_scheduled_reminders`):
  - `days_diff < 0` → uses `payment_due_reminder_template` setting (falls back to `reminder_template`)
  - `days_diff == 0` → uses `reminder_template`
  - `days_diff > 0` → uses `invoice_template`
- **Message logging:** Every send logged to `whatsapp_message_logs` collection with operator_id, template_name, template_category, recipient_phone, status, message_id, wa_id, invoice_id, invoice_number, trigger (`cron`/`manual`/`auto_invoice`/`remind_all`), created_at; logs older than **3 months** are auto-deleted on startup and daily (`03:15` IST via `cleanup_old_whatsapp_logs()`)
- **Template testing:** `POST /admin/whatsapp-test-template` — send test to any phone, auto-fill variables with defaults
- **WhatsApp Web Templates & Emoji Fix** (`frontend/src/lib/whatsappWeb.js`, `frontend/src/components/WhatsAppWebTemplatesEditor.jsx`, `GET/PUT /api/operator/whatsapp-web-templates`): Operators can customize `pending_template`, `overdue_template`, and `paid_template` via Operator Settings (**WhatsApp Web** tab); `buildWhatsAppWebUrl` routes desktop directly to `web.whatsapp.com/send` (bypassing `wa.me` redirector that corrupted 4-byte emojis into ``) and mobile to `api.whatsapp.com/send` with Unicode NFC normalization

### WhatsApp Stats (`/admin/whatsapp-stats` & `/operator/whatsapp-stats`)
- Stats: total, today, this month, sent, failed, success rate (`compute_whatsapp_stats` + `whatsapp_stats_cache` in `whatsapp_service.py`)
- Silent background cache refresh (`?background_only=true`) + visible UI update on manual **Refresh** (`?refresh=true`) without filter-keystroke auto-reloading or spinner flashes; displays 3-month log auto-deletion banner
- 7-day daily activity cards (`ActivityDayCards` in admin & operator `WhatsAppStats.jsx`), breakdown by category and trigger
- Paginated message logs table (filterable by status, category, date range, search incl. `subscriber_name`) displaying `subscriber_name` alongside `recipient_phone` on both Admin and Operator `WhatsAppStats.jsx` via batched `enrich_whatsapp_log_subscriber_names()` (`whatsapp_service.py`)
- WhatsApp error logs section (from `error_logs` filtered by module)
- API: `GET /admin/whatsapp-stats`, `GET /admin/whatsapp-message-logs`, `DELETE /admin/whatsapp-message-logs`

### Wallets
- GST-exclusive crediting
- Atomic `$inc` / `find_one_and_update` wallet balance updates, overdraft preconditions (`balance >= amount`), atomic `wallet_suspended` toggles, and idempotent `verify_topup_payment` order claiming (`SEC-08` in `backend/routers/wallet.py`)
- Auto-initialized with SaaS plan `monthly_price` when admin creates operator
- **Minimum balance ₹50** to generate invoices (cron skips, manual returns HTTP 402)

### Scheduled Jobs & Background Execution (IST, configurable from admin UI)
- Auto Backup: 03:00 | Expiry Check: 00:05 | Overdue Check: 00:10 | Invoice Generation: 08:00
- Reminder Processing: 10:00 | Wallet Check: 09:00 | Daily Operator Report: 09:30 | WhatsApp Log Cleanup (3m): 03:15 | Audit Log Cleanup (3m): 03:25
- **Cursor streaming & Index Integrity**: Cron batch loops stream unbounded via `_stream_cursor()` (`cron_service.py`, `FLOW-04`), and backups include `whatsapp_web_templates` with automatic index rebuild (`ensure_indexes()` in `database.py`) after restore (`FLOW-03`)
- **Thread-isolated background execution** (`backend/services/background_runner.py` + `database._ScopedDBProxy`): scheduled cron jobs, manual cron triggers (`POST /api/admin/cron/*`), announcements (`POST /api/operator/announcements`), manual backups/restore/purge (`POST /api/admin/backup/*`), and post-action invoice/payment WhatsApp notifications run on daemon worker threads with isolated Motor DB clients so UI requests return immediately; PDF generation runs via `asyncio.to_thread`

### Other
- Support tickets (`SupportTicketCreate`, `SupportTicketReplyCreate`, `SupportTicketStatusUpdate` validated via `SanitizedModel`, `SEC-10`), audit logs, automated backups
- Maintenance mode, browser cache clear tools
- Discount codes, referral codes
- Installable PWA
- **Staff management** (no destructive delete access)
- **Operator & Admin Audit Logs** (`GET /api/operator/audit-logs` in `backend/routers/operator.py`, `backend/routers/admin.py`, `frontend/src/pages/operator/AuditLogs.jsx`, `frontend/src/pages/admin/AuditLogs.jsx`): normalizes legacy string/non-dict `old_value`/`new_value` values and `Z`/missing timestamps so support ticket and legacy audit records serialize without 500 errors; supports full filtering (`search`, `action`, `role`, `module`, `date_from`, `date_to`), auto-deletes logs older than 3 months on startup and daily at `03:25` IST (`cleanup_old_audit_logs()`), and displays the 3-month retention notice banner on both pages

---

## Key Files

| File | Purpose |
|------|---------|
| `backend/routers/admin.py` | Admin router facade mounting 6 domain modules in `admin_modules/` (`saas_plans_addons`, `operators`, `settings_comms`, `whatsapp_config_gateways`, `whatsapp_templates_logs`, `dashboard_audit_cron_reset`) |
| `backend/routers/operator.py` | Operator router facade mounting 10 domain modules in `operator_modules/` (`settings_profile`, `announcements_dashboard`, `addons_checkout`, `plans`, `subscribers`, `invoices_remind_all`, `invoices_payments`, `staff_gateway`, `reports_audit_whatsapp`, `expenses`) |
| `backend/services/cron_service.py` | Auto invoice gen, reminder cron, wallet check, daily monthly estimates refresh, daily staff salary sync |
| `backend/services/expense_service.py` | Monthly staff salary idempotent sync (`operator_expenses`) & MongoDB `$group` category aggregations |
| `backend/services/monthly_estimates_service.py` | Daily cached next 3-month operator invoice estimates (`operator_monthly_estimates_cache`) |
| `backend/services/background_runner.py` | Thread-isolated daemon runner persisting history to `db.background_jobs` (`runner="thread"`) with async post-restart lookups |
| `backend/database.py` | Motor connection, `_ScopedDBProxy`, and `ensure_indexes()` compound + 90-day TTL indexes |
| `backend/services/invoice_helpers.py` | Shared payment collection helpers, plan sync snapshots, cancel revert, overdue sync |
| `backend/services/whatsapp_service.py` | WhatsApp Cloud API + `log_whatsapp_message()` + `enrich_whatsapp_log_subscriber_names()` |
| `backend/services/cashfree_service.py` | Cashfree PG API `2023-08-01` client (orders, verification, links, webhook HMAC, QR) |
| `backend/services/payment_gateway_service.py` | Unified Razorpay/Cashfree platform & operator gateway resolver |
| `frontend/src/lib/paymentCheckout.js` | Shared Razorpay + Cashfree JS SDK v3 checkout dispatcher |
| `frontend/src/lib/whatsappWeb.js` | Safe UTF-8 WhatsApp Web URL builder (`web.whatsapp.com/send`) & template renderer |
| `frontend/src/components/WhatsAppWebTemplatesEditor.jsx` | Shared operator WhatsApp Web template editor (Settings + Invoices modal) |
| `backend/models.py` | All Pydantic models incl. `WhatsAppTemplateTestRequest` |
| `frontend/src/components/ListControls.jsx` | Shared 15-per-page `PaginationControls`, `SortableAmountHead`, sort/page helpers |
| `frontend/src/components/SubscriberLedger.jsx` | Slide-over subscriber ledger with paginated/sortable invoice history |
| `frontend/src/pages/operator/Invoices.jsx` | Invoice page container + 5 UI modules in `components/operator/invoices/` |
| `frontend/src/pages/operator/Payments.jsx` | Received payments list + XLSX/CSV/print export |
| `frontend/src/pages/operator/Expenses.jsx` | Operator & staff daily expenses, material costs & auto monthly staff salaries |
| `frontend/src/pages/operator/Announcements.jsx` | Announcements + `SubscriberPicker` multi-select |
| `frontend/src/utils/dateFormat.js` | Shared `dd/mm/yyyy` date formatting helpers |
| `frontend/src/pages/admin/WhatsAppTemplates.jsx` | Template CRUD + test dialog |
| `frontend/src/pages/admin/WhatsAppStats.jsx` | Stats, logs, error logs |
| `frontend/src/pages/admin/Settings.jsx` | Admin settings page container + 8 tab components in `components/admin/settings/` |
| `vps-restart.sh` | VPS reboot auto-start & latest Docker image loader (`--install`, `--status`, manual start) |
| `backend/scripts/create_demo_account.py` | Idempotent seed script creating read-only demo operator (`demo@demo.in` / `Demo1234`) & simulated dataset |
| `frontend/src/utils/permissions.js` | Shared frontend staff permission evaluator (`hasPermission`, `hasAnyPermission`) |
| `memory/PENDING_TASKS.md` | Security audit findings, broken flow fixes, fast Code Map & prioritized feature backlog (check before every `git push`) |
| `memory/passed_tests.md` | Date-stamped log of passed tests archived after removal from `backend/tests/` |

---

## Critical Notes

- **MongoDB auth:** Credentials in `.env.production` must match the volume’s initialization credentials. Mismatch = `SCRAM authentication failed` → requires `docker-compose down -v` (data loss)
- **Route ordering:** In FastAPI, static routes (`/subscribers/sample-csv`) must be defined before parameterized ones (`/subscribers/{id}`)
- **Dev vs Prod:** Backend uses `requirements_local.txt` (dev) vs `requirements.txt` (prod) via `BUILD_ENV` Dockerfile arg
- **API docs:** Disabled in production
- **OperatorResponse:** `owner_name` and `status` are Optional with defaults — older operator documents may not have these fields; do NOT make them required again
- **DB name:** Config defaults to `saas_db` (loaded from `DB_NAME` env var, defaults if absent)
- **Standalone Scripts**: Standard standalone Python scripts (like `backend/scripts/migrate_subscriber_ids.py`) import `db` and `client` from `database.py` directly rather than creating a separate `AsyncIOMotorClient` instance, which prevents connection failures inside Docker or different environments.
- **MongoDB Compass Access**: MongoDB is bound to `127.0.0.1:27017` on the VPS host (loopback only). To connect from a laptop, open an SSH tunnel: `ssh -L 27017:127.0.0.1:27017 root@45.196.196.21 -N`, then use Compass with `mongodb://admin:<password>@localhost:27017/saas_db?authSource=admin`.

---

## Outstanding Validation

- Social preview / Open Graph tags on production HTTPS
- Web app install (manifest + service worker) on production
- SMTP test mail and fallback delivery in live environment
- Scheduler persistence after server restart
- Payment gateway delegation end-to-end on production
- WhatsApp message log delivery confirmation in production (needs real WA config)

---

## Pre-Push Checklist (Mandatory)

- **Weekly Pending-Tasks Reminder Only:** Do not stop or ask about `memory/PENDING_TASKS.md` on every push. Check `**Last Weekly Reminder:**` in `memory/PENDING_TASKS.md` and show a brief reminder only once every `>= 7` days (updating the date).
- Update `memory/PENDING_TASKS.md` (marking any fixed items `[x]`), `memory/CHANGELOG.md`, `memory/agent-handoff.md`, `memory/ROADMAP.md`, and `README.md` before committing and pushing.
