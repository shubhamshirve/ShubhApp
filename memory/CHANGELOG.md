# E-Bill Platform — CHANGELOG
# Current Version: V9.94
# Latest Stable Update: V9.67

## 2027-01-02

### V9.94 — Simplify Dashboard Invoice Revenue Toggle to Icon-Only Eye Button

- **Operator Dashboard Revenue Card (`frontend/src/pages/operator/Dashboard.jsx`)**:
  - Updated `toggle-revenue-btn` on the **Invoice Revenue (Collected)** card to an icon-only `Eye` / `EyeOff` button (`size="icon"` with `aria-label` and `title` tooltips), removing the `"Show Value"` / `"Hide Value"` text and the trailing `IndianRupee` icon badge.
  - Verified with `@babel/parser`.

### V9.93 — Apply Custom Spreadsheet UI Color Palette (`#0a4d7a`)

- **Design Tokens & Shared Controls (`frontend/src/index.css`, `frontend/src/components/ui/button.jsx`, `frontend/src/contexts/ThemeContext.jsx`, `frontend/src/lib/paymentCheckout.js`)**:
  - Updated global tokens and component variants to the spreadsheet palette: Primary Default (`#0a4d7a`), Primary Hover (`#0d65a0`), Primary Pressed (`#073554`), Primary Subtle Tint (`#e6f0f7`), Page Background (`#f8fafc`), Card Surface (`#ffffff`), Border/Divider (`#e2e8f0`), Primary Text (`#0f172a`), and Secondary Text (`#475569`).
  - Updated `button.jsx` variants, `.sidebar-link` / `.sidebar-link.active`, `.data-table`, `.badge-trial`, `.kpi-card`, `:focus-visible` focus borders, `ThemeContext.jsx` `modern` theme config, and `paymentCheckout.js` default `themeColor`.
- **Shell, Auth, Public Invoice, Operator & Admin Views (31 additional `.jsx` files)**:
  - Updated branding panels, avatars, demo & impersonation banners (`Layout.jsx`), `WelcomeModal.jsx`, auth screens (`Login.jsx`, `Register.jsx`, `ForgotPassword.jsx`), `PublicInvoice.jsx` header & payment CTAs (`bg-emerald-600` for `"Pay with UPI"`), hero revenue cards (`operator/Dashboard.jsx`, `admin/Dashboard.jsx`), support threads (`operator/Support.jsx`, `admin/Support.jsx`), invoice dialogs/tables, wallet/subscription plans & checkout colors, print styles (`Payments.jsx`), and operator/admin settings & list highlights to `#0a4d7a` / `#0d65a0` / `#073554` / `#e6f0f7`.
  - Verified all 34 modified `.js`/`.jsx` files with `@babel/parser` and `src/index.css` brace balance.

## 2027-01-01

### V9.92 — Revert V9.91 (`#2563EB` Primary Theme) Back to V9.90

- **Theme Revert (`git revert b3763a5`)**:
  - Reverted all `V9.91` (`#2563EB` primary theme) modifications across `frontend/src/index.css`, `frontend/src/components/Layout.jsx`, `frontend/src/components/WelcomeModal.jsx`, `frontend/src/lib/paymentCheckout.js`, `Login.jsx`, `Register.jsx`, `ForgotPassword.jsx`, `PublicInvoice.jsx`, `operator/*`, and `admin/*` back to the `V9.90` Swiss & High-Contrast palette (`#0F172A` primary / `slate-900` active sidebar & hero cards / `blue-600` secondary accents).
  - Verified all 21 restored `.js`/`.jsx` files with `@babel/parser` and `src/index.css` brace balance.

### V9.90 — UI/UX Polish Phase 3 & Phase 4 (Operator Workflows, Admin Consoles & Shared Components)

- **Operator Dashboards & Workflows — Phase 3 (`frontend/src/pages/operator/*`, `frontend/src/components/operator/invoices/*`)**:
  - Replaced legacy gradients, `#004080`/`#0066B2` hardcoded styles, and `indigo-*`/`purple-*`/`violet-*` badge drift across `Dashboard.jsx`, `Payments.jsx` (including print template `#0F172A`), `Expenses.jsx`, `Reports.jsx`, `Subscribers.jsx`, `Staff.jsx`, `Support.jsx`, `Wallet.jsx`, `Subscription.jsx`, `Announcements.jsx`, `AuditLogs.jsx`, `WhatsAppStats.jsx`, `InvoiceActionDialogs.jsx`, `InvoiceTable.jsx`, and `RemindAllDialog.jsx` with solid `slate-900`/`blue-600`/`cyan-*`/`sky-*`/`teal-*` tokens and `tabular-nums` on financial figures.
  - Updated Gateway checkout `themeColor` in `Wallet.jsx` and `Subscription.jsx` to `#0F172A`, and removed `bg-gradient-to-br` and `purple-600` accents from the Theme selector header/icons in `Settings.jsx` while keeping Classic theme swatch previews intact.
- **Admin Consoles, Settings & WelcomeModal — Phase 4 (`frontend/src/pages/admin/*`, `frontend/src/components/admin/settings/*`, `frontend/src/components/WelcomeModal.jsx`)**:
  - Replaced hero gradient and `indigo-*`/`purple-*`/`violet-*` accents in `admin/Dashboard.jsx`, `Operators.jsx`, `SaaSPlans.jsx`, `Support.jsx`, `Reports.jsx`, `AuditLogs.jsx`, `ErrorLogs.jsx`, `WhatsAppStats.jsx`, `WhatsAppTemplates.jsx`, `LandingPage.jsx`, `EmailTab.jsx`, `GeneralTab.jsx`, and `WelcomeModal.jsx` with `slate-900`/`blue-600`/semantic slate-cyan-sky-rose tokens and `tabular-nums` on KPIs, error metrics, and revenue tables (keeping configurable theme fallback color values in `LandingPage.jsx` intact).
  - Verified all 29 modified `.jsx` files across Phase 3 (16 files) and Phase 4 (13 files) parse cleanly via `@babel/parser` and passed legacy class/color scans.

### V9.89 — UI/UX Polish Phase 1 & Phase 2 (Shared Shell, Public Invoice & Auth Screens)

- **Shared CSS & App Shell (`frontend/src/index.css`, `frontend/src/components/Layout.jsx`)**:
  - Aligned global styles to `design_guidelines.json` (Swiss & High-Contrast `#0F172A` / `#2563EB` / `#10B981` / `#F8FAFC` / `#E2E8F0` tokens): flat `1px` bordered `.card-hover` surfaces, `tabular-nums` on `.data-table td` and `.kpi-card .kpi-value`, `:focus-visible` outlines, `150ms` button transitions, and refined `.sidebar-link` / `.read-only-banner` styling.
  - Extracted shared `AppBanners` component unifying Demo Account, Maintenance Mode (`amber-50`), and responsive Read-Only Mode banners across `AdminLayout` and `OperatorLayout`; migrated sidebar branding/impersonation colors from `#004080`/`#0066B2`/`indigo-600` to `slate-900`/`blue-50`; added `aria-label` accessibility attributes on mobile sidebar controls.
- **Public Invoice & Auth Entry Screens (`frontend/src/pages/Login.jsx`, `frontend/src/pages/Register.jsx`, `frontend/src/pages/PublicInvoice.jsx`, `frontend/src/pages/ForgotPassword.jsx`)**:
  - Replaced legacy blue/indigo linear gradients, `backdrop-blur-sm`, and heavy drop shadows across Login, Register, Forgot Password, and Public Invoice with solid `bg-slate-900` headers/panels, `bg-slate-50` canvas, crisp `bg-white` `border-slate-200` cards, `slate-900`/`blue-600` CTAs, `tabular-nums` numbers/OTP fields, `#0F172A` checkout `themeColor`, and `pb-24 sm:pb-4` mobile sticky-footer clearance on Public Invoice.
  - Fixed Register Step 2 heading (`"Verify Your Email"`) and added `aria-label` attributes on password toggles, back buttons, and the Public Invoice UPI modal close button.
  - Verified all 5 modified `.jsx` files with `@babel/parser`, `src/index.css` brace balance, and zero remaining legacy `#004080`/`#0066B2`/`indigo-*`/`linear-gradient` occurrences in the updated files.

### V9.88 — Show Subscriber Name with Mobile Number in WhatsApp Stats Message Logs

- **Backend Batch Enrichment & Search (`backend/services/whatsapp_service.py`, `backend/routers/admin_modules/whatsapp_templates_logs.py`, `backend/routers/operator_modules/reports_audit_whatsapp.py`, `backend/routers/operator_modules/invoices_remind_all.py`, `backend/services/cron_service.py`)**:
  - Added `enrich_whatsapp_log_subscriber_names(db, logs)` to batch-resolve missing `subscriber_name` values via `invoice_id` → `invoices`, `subscriber_id` → `subscribers`/`deleted_subscribers`, and `(operator_id, recipient_phone)` tail-10 phone fallback (skipping `operator_*` system notifications).
  - Wired enrichment into `GET /admin/whatsapp-message-logs`, `GET /admin/whatsapp-message-logs/{log_id}`, and `GET /operator/whatsapp-message-logs` (replacing the N+1 lookup loop), added `subscriber_name` to log search `$or` queries, and passed `subscriber_id` + `subscriber_name` directly in `reports_audit_whatsapp.py`, `invoices_remind_all.py`, and `cron_service.py`.
- **Frontend Message Logs UI (`frontend/src/pages/admin/WhatsAppStats.jsx`, `frontend/src/pages/operator/WhatsAppStats.jsx`)**:
  - Updated the Admin Message Logs table (`Subscriber / Recipient` column) and detail dialog to render `subscriber_name` alongside `recipient_phone`, and updated search placeholders on both Admin and Operator WhatsApp Stats pages.
  - Verified via `@babel/parser`, `py_compile`, `import server`, and offline `enrich_whatsapp_log_subscriber_names` unit check.

## 2026-12-31

### V9.87 — Fix Edit Subscriber Modal Pre-fill & Plan Expiry Preservation

- **Edit Subscriber Modal Loading (`frontend/src/pages/operator/Subscribers.jsx`)**:
  - Updated `createPlanRow` / `mapSubscriberToForm` with `isEdit` mode so editing a subscriber does not inject `todayStr()` into missing `plan_start_date` fields, preserves `_rowKey` across cached → fresh `GET /operator/subscribers/{id}` refreshes (also updating `editingSubscriber`), and falls back to `plan_name` matching when `plan_id` is absent.
  - Added `normalizeValidity`, `inferValidityFromDates`, and expanded `toDateInputValue` to normalize `YYYY-MM-DD`, `YYYY-M-D`, `DD-MM-YYYY`, `DD/MM/YYYY`, and ISO strings; updated the Plan display label fallback, Tenure `<Select>` `VALIDITY_OPTIONS` fallback, `useEffect` post-load plan/validity sync, and `handleSubmit` payload normalization.
- **Backend Plan List & Explicit Expiry Preservation (`backend/routers/operator_modules/plans.py`, `backend/routers/operator_modules/subscribers.py`)**:
  - Removed the 100-item limit in `get_operator_plans` (`.to_list(None)`) so all operator plans load in the edit modal.
  - Updated `update_subscriber` to preserve an explicitly supplied `plan_expiry_date` instead of overwriting it when `plan_start_date` changes.
  - Verified via `@babel/parser` (`Subscribers.jsx`), `py_compile`, and `import server`.

## 2026-12-29

### V9.86 — Fix Off-by-One Renewal Billing Cycle & Monthly Estimates Date Logic

- **Renewal Billing Cycle Fix (`backend/services/cron_service.py`)**:
  - Updated `_create_auto_invoice` so renewal `service_start` begins on `plan_expiry_date + 1 day` instead of reusing `plan_expiry_date`, ensuring an inclusive period such as `10 Jan – 9 Feb` renews to `10 Feb – 9 Mar` (`due_date = 9 Feb`) instead of `9 Feb – 8 Mar`.
- **Monthly Estimates & Cancel Revert Alignment (`backend/services/monthly_estimates_service.py`, `backend/services/invoice_helpers.py`)**:
  - Updated `compute_monthly_estimates_for_operator` (`_next_cycle_expiry`) to project subsequent expiry dates from `(prev_exp + 1 day) + relativedelta(months=months) - 1 day`, eliminating 1-day backward drift across months.
  - Unified the legacy cancel-revert fallback in `_revert_plan_ids_for_subscriber` to revert `plan_expiry_date` to `service_start_date - 1 day`.
- **Frontend Month-End Clamping & Auto End-Date Sync (`frontend/src/pages/operator/Invoices.jsx`, `frontend/src/pages/operator/Subscribers.jsx`)**:
  - Updated `serviceEndForTenure` and `calcExpiry` to clamp target month lengths consistently with Python `relativedelta` and recalculated `service_end_date` automatically when `service_start_date` is edited in `Invoices.jsx`.
  - Verified via `test_billing_cycle_dates.py` (`2 passed`, logged in `memory/passed_tests.md`), `compileall`, and `@babel/parser`.

## 2026-12-28

### V9.85 — Normalize VPS Deploy Directory to `/root/ebill` & Clean Up Legacy `ShubhApp` Folders

- **Deployment Workflow Path Hardening (`.github/workflows/docker-build-push.yml`, `.github/workflows/deploy.yml`)**:
  - Sanitized `secrets.DEPLOY_PATH` (stripping CR/whitespace) and normalized any legacy `*shubhapp*` path (including `'ShubhApp  '` with trailing spaces) to `/root/ebill` across all SSH deploy steps.
  - Expanded the post-pull legacy cleanup loop to glob `/root/ShubhApp*` and `/root/shubhapp*`, stop old Compose containers, preserve any `dbbackups/` files into `/root/ebill/dbbackups/`, and delete stale `/root/ShubhApp*` folders while keeping the GitHub git remote URL (`github.com/shubhamshirve/ShubhApp.git`) intact.
- **Scripts & Docs (`vps-restart.sh`, `README.md`, `memory/agent-handoff.md`)**:
  - Removed `/root/ShubhApp` from `vps-restart.sh` directory candidates and updated production path documentation in `README.md` and `memory/agent-handoff.md` to `/root/ebill`.
  - Verified workflow YAML syntax (`yaml.safe_load`) and repository path scan.

### V9.84 — Strict Staff RBAC & Read-Only Demo Account (`demo@demo.in`)

- **Staff Permission Enforcement & Account View Cleanup (`backend/dependencies.py`, `backend/routers/operator.py`, `backend/routers/wallet.py`, `backend/routers/operator_modules/*`, `frontend/src/utils/permissions.js`, `frontend/src/App.js`, `frontend/src/components/Layout.jsx`, `frontend/src/pages/operator/*`)**:
  - Added `has_staff_permission`, `require_staff_permission`, and `require_any_staff_permission` (`manage_*` automatically implies `view_*`) across Subscribers, Plans, Invoices, Payments, Reports, Expenses, and helper lookups, while restricting Staff Management, Wallet, Announcements, Audit Logs, WhatsApp Stats/Logs, Settings writes, SaaS Payment History, and Bulk CSV Uploads to operators (`require_operator_no_staff`) and stripping `api_key` from `GET /operator/payment-gateway` for staff.
  - Sanitized `GET /operator/dashboard` for staff logins: hides operator financials (`total_revenue`, Monthly Value Snapshot, 3-month `monthly_estimates`, trial/subscription dates, subscriber/staff plan limits, and staff salaries) and scopes Subscriber/Invoice/Expense metrics strictly to granted permissions.
  - Enforced view vs. manage controls across `ProtectedRoute`, `OperatorSidebar`, `Dashboard.jsx`, `Subscribers.jsx`, `Plans.jsx`, `Invoices.jsx`, `InvoiceTable.jsx`, and `Reports.jsx`.
- **Read-Only Demo Account Mode & Seed Script (`backend/models.py`, `backend/routers/auth.py`, `backend/server.py`, `backend/services/cron_service.py`, `backend/scripts/create_demo_account.py`, `frontend/src/components/Layout.jsx`, `frontend/src/pages/operator/Settings.jsx`, `frontend/src/pages/operator/Addons.jsx`)**:
  - Added `is_demo` user flag with concurrent multi-session login support, cron exclusions for `is_demo` operators, UI Demo Account indicator banner/badge, and middleware blocking all API mutations (`POST`/`PUT`/`PATCH`/`DELETE`, excluding `/api/auth/login` and `/api/auth/logout`) with `403 {"detail": "Edits not possible in Demo Account"}` and zero external WhatsApp or Payment Gateway API calls.
  - Created idempotent `backend/scripts/create_demo_account.py` seeding `demo@demo.in` / `Demo1234` with 6 plans, 3 staff, 20 active/suspended subscribers, 2 archived deleted subscribers, 28 invoices across all statuses, expenses, pre-computed 3-month monthly estimates, simulated WA stats/logs, wallet balance/transactions, announcements, audit logs, and a sample support ticket.
  - Verified via `test_staff_rbac_and_demo.py` (`2 passed`, logged in `memory/passed_tests.md`), `compileall`, and `@babel/parser`.

## 2026-12-27

### V9.83 — Invoice Plan-Sync Confirmation, Ledger App-UI Alignment & Active Ledger Totals

- **Invoice Plan Change Confirmation (`backend/models.py`, `backend/routers/operator_modules/invoices_payments.py`, `frontend/src/pages/operator/Invoices.jsx`, `frontend/src/components/operator/invoices/InvoiceActionDialogs.jsx`)**:
  - Added `sync_subscriber_plan: bool = True` to `InvoiceCreate` and `InvoiceUpdate` so `create_invoice` and `update_invoice` only sync `subscriber.plans[]` when confirmed (`sync_subscriber_plan=True`).
  - Added plan-change detection in `Invoices.jsx` against both the original invoice plans and the subscriber's current active base plans, opening a confirmation dialog (**Update Subscriber Base Plan?** → **No, Invoice Only** vs **Yes, Update Subscriber Plan**).
- **View Ledger Page UI Alignment (`frontend/src/pages/operator/SubscriberLedgerPage.jsx`)**:
  - Wrapped the page in `<OperatorLayout>` with `space-y-6 animate-fade-in` (restoring app sidebar, top bar, read-only/maintenance banners, and padding), converted custom tabs/tiles to shared shadcn `<Tabs>`, `<Card className="kpi-card card-hover">`, and standard `<Card><CardContent className="p-0">` tables matching sibling Operator pages.
- **Ledger Total Invoiced Reconciliation (`backend/routers/operator_modules/subscribers.py`)**:
  - Updated `get_subscriber_ledger()` so `total_invoiced` and `invoice_count` exclude `consolidated` and `cancelled` invoices (counting `paid`, `partial`, `pending`, and `overdue` invoices only), while crediting partial payments on `overdue` invoices in `total_paid` so `Total Invoiced == Total Paid + Pending + Overdue`.
  - Verified via `test_ledger_and_invoice_plan_confirm.py` (`3 passed`, logged in `memory/passed_tests.md`), `py_compile`, and `@babel/parser`.

---

## 2026-12-17

### V9.82 — Hide Plan Buying Price from Plans List & Strip Buying Cost from Staff/Public APIs

- **Plan List & Staff Buying Cost Privacy (`frontend/src/pages/operator/Plans.jsx`, `backend/routers/operator_modules/plans.py`, `backend/routers/operator_modules/invoices_payments.py`, `backend/routers/operator_modules/subscribers.py`, `backend/routers/operator_modules/reports_audit_whatsapp.py`, `backend/routers/public.py`)**:
  - Removed the `Buying: ₹...` display from the Plans table list in `Plans.jsx` and hid the **Buying Cost (₹) (Optional)** input from staff in the Create/Edit Plan modal.
  - Updated `plans.py` (`GET /plans`, `POST /plans`, `PUT /plans/{id}`) so staff receive `buying_cost: null` and cannot alter or wipe existing `buying_cost` when editing a plan.
  - Stripped `buying_cost` from `line_items[]` across `_parse_invoice_document()` (`GET /invoices`, `POST /invoices`, `PUT /invoices/{id}`, `GET /subscribers/{id}/ledger`), `GET /reports/invoices` for `role == "staff"`, and `/api/public/invoice/{ref}` (`public.py`).
  - Added `INFRA-01` (Private GitHub Repository Deployment Update) to `memory/PENDING_TASKS.md`.
  - Verified via `test_buying_cost_privacy.py` (`1 passed`, logged in `memory/passed_tests.md`), `py_compile`, and `@babel/parser` (`Plans.jsx`).

---

### V9.81 — Operator & Staff Expenses, Auto Monthly Staff Salaries, Plan Buying Cost & Profit/Loss Reports (`FEAT-08`)

- **Expenses Module & Strict Staff RBAC (`backend/routers/operator_modules/expenses.py`, `backend/services/expense_service.py`, `backend/models.py`, `backend/routers/auth.py`, `frontend/src/pages/operator/Expenses.jsx`, `frontend/src/components/Layout.jsx`, `frontend/src/App.js`)**:
  - Added `operator_expenses` collection (`daily_expense`, `material_cost`, `salary`) with paginated/sortable/filterable `GET/POST/PUT/DELETE /api/operator/expenses` endpoints, audit logging, and `/operator/expenses` UI.
  - Added `permissions` to `UserResponse` (`/auth/me`, `/login`) and gated Staff access behind **`manage_expenses`** checkbox; staff with `manage_expenses` can add/view Daily Expenses & Material Costs only (**blocked from viewing/adding/editing `salary` records, viewing other staff salaries, deleting expenses, and viewing Profit & Loss reports**).
- **Staff Salary Field & Automatic Monthly Accrual (`backend/routers/operator_modules/staff_gateway.py`, `backend/services/cron_service.py`, `backend/server.py`, `frontend/src/pages/operator/Staff.jsx`)**:
  - Added `salary` on `StaffCreate`/`StaffUpdate`/`StaffResponse` and **Monthly Salary (₹)** input + table column + **Manage Expenses** permission checkbox in `Staff.jsx`.
  - Automatically upserts monthly `"salary"` expenses (`expense_date` defaulting to 1st of month or hire date in the initial month) keyed by a unique partial index `(operator_id, staff_id, salary_month)` (`is_auto_salary=True, deleted_at=None`), running on staff create/update, `daily_staff_salary_sync` cron (`00:20 IST`), and idempotent read ensure while preserving manual edits (`is_manual_override=True`).
- **Plan Buying Cost & Invoice Line-Item Snapshots (`backend/routers/operator_modules/plans.py`, `backend/services/job_queue_service.py`, `backend/services/invoice_helpers.py`, `backend/services/cron_service.py`, `frontend/src/pages/operator/Plans.jsx`)**:
  - Added optional `buying_cost` to plans, bulk CSV sample/upload, and `Plans.jsx` modal with helper tip: *"Adding this cost will help in calculating profits in your reports."*
  - Tenure-scaled `buying_cost` (`_price_for_tenure`) snapshots onto invoice `line_items[]` at invoice creation (`build_invoice_payload` & `_create_auto_invoice`), falling back to current plan cost only for legacy invoices.
- **Dashboard & Profit/Loss Reports (`backend/routers/operator_modules/announcements_dashboard.py`, `backend/routers/operator_modules/reports_audit_whatsapp.py`, `frontend/src/pages/operator/Dashboard.jsx`, `frontend/src/pages/operator/Reports.jsx`)**:
  - Added MongoDB `$group` aggregated `expenses_this_month` KPI cards on Operator Dashboard (Staff Salaries card hidden from staff logins).
  - Added `GET /api/operator/reports/profit-loss` & **Profit & Loss** tab in `Reports.jsx` (Operator-only) showing **both Collected Revenue and Billed Revenue** with GST separated, Net Revenue excl. GST, Plan Buying Cost (COGS), Gross Profit, Operating Expenses breakdown, Net Profit & Margin %, itemized expense list, and CSV exports.
- **Indexes, Backup & Purge (`backend/database.py`, `backend/routers/backup.py`, `backend/routers/admin_modules/operators.py`, `backend/routers/admin_modules/dashboard_audit_cron_reset.py`)**:
  - Added compound & unique auto-salary indexes and included `operator_expenses` in backups, tenant delete purge, and system reset.
  - Verified **3 / 3** offline FEAT-08 tests, AST undefined-global check (`12` modules), `py_compile` (`67` `.py` files), and `@babel/parser` (`85 / 85` `.js`/`.jsx` files) cleanly; logged in `memory/passed_tests.md`.

---

### V9.80 — Expenses, Staff Salaries & Profit/Loss Specification (`memory/PENDING_TASKS.md`)

- **Backlog & Architecture Specification (`memory/PENDING_TASKS.md`)**:
  - Added **FEAT-08: Expenses, Auto Monthly Staff Salaries, Plan Buying Cost & Profit/Loss Reports (`P1`)** with full RBAC (`manage_expenses` permission, hiding salaries & profit margins from staff), idempotent monthly staff salary sync with unique partial index and `is_manual_override`, tenure-scaled & snapshotted plan `buying_cost`, MongoDB `$group` aggregations, dual Collected/Billed revenue reporting excluding GST, and backup/purge/reset integration.

---

### V9.79 — GitHub Actions Docker BuildKit Rate-Limit Fix (`.github/workflows/docker-build-push.yml`)

- **Authenticated BuildKit Setup & Retry (`.github/workflows/docker-build-push.yml`)**:
  - Moved `docker/login-action@v3` **before** `docker/setup-buildx-action@v3` in both `build-backend` and `build-frontend` so `moby/buildkit:buildx-stable-1` pulls use authenticated Docker Hub credentials instead of GitHub Actions shared anonymous IPs (`auth.docker.io` `429 Too Many Requests`).
  - Added an authenticated `Pre-pull BuildKit image` step with a 3-attempt 15s backoff retry before Buildx initialization and verified workflow YAML via `yaml.safe_load` (`YAML_VALID`).

---

### V9.78 — Operator Payments UI Consistency Alignment & Weekly Pending-Tasks Reminder Workflow

- **Operator Payments Page Layout & Style Alignment (`frontend/src/pages/operator/Payments.jsx`)**:
  - Passed `title="Payments"` to `<OperatorLayout>` so the page title renders in the shared sticky top header bar instead of a duplicate in-body `<h1>`, and replaced `<div className="p-6 space-y-6">` (double padding) with `<div className="space-y-6 animate-fade-in">` to match sibling operator pages (`Dashboard`, `Subscribers`, `Plans`, `Invoices`).
  - Standardized the search + action toolbar (`Refresh`, `Print`, `Export` dropdown), switched the 4 KPI summary cards from borderless gradient cards to `<Card className="kpi-card card-hover">`, aligned the table container (`<Card><CardContent className="p-0"><div className="overflow-x-auto">`), removed the duplicate pagination count footer, and added `own_upi`, `cashfree`, and `phonepe` labels to `MODE_LABELS`.
  - Verified JSX syntax and 7 layout parity checks via `@babel/parser` (`JSX_AND_LAYOUT_CHECKS_OK: 7`, logged in `memory/passed_tests.md`).
- **Pre-Push Workflow Update (`AGENTS.md`, `.cursorrules`, `.windsurfrules`, `memory/PENDING_TASKS.md`, `memory/agent-handoff.md`)**:
  - Switched pre-push `PENDING_TASKS.md` prompting to a non-blocking **weekly reminder** (every `>= 7` days via `**Last Weekly Reminder:**`) instead of asking on every push.

---

### V9.77 — Daily Cached Operator Monthly Estimates, Modernized Test Suite & Passed-Test Archival

- **Daily Cached Monthly Estimates (`backend/services/monthly_estimates_service.py`, `backend/services/cron_service.py`, `backend/server.py`, `backend/database.py`, `backend/routers/operator_modules/announcements_dashboard.py`, `frontend/src/pages/operator/Dashboard.jsx`)**:
  - Moved next 3-month projection logic into `monthly_estimates_service.py` (`compute_monthly_estimates_for_operator`, `refresh_all_operator_monthly_estimates`, `get_cached_monthly_estimates`) backed by `db.operator_monthly_estimates_cache` (with unique `operator_id` index in `ensure_indexes()`).
  - Scheduled `run_daily_monthly_estimates` (`daily_monthly_estimates`) in `server.py` at **00:15 IST** inside a background daemon thread so Operator Dashboard reads (`GET /api/operator/dashboard`) serve cached estimates without scanning `subscribers` or `operator_plans` on every load (computing on initial cache miss only).
  - Added the UI notice (`data-testid="monthly-estimates-notice"`) on `Dashboard.jsx`: *"Computed once daily — based on active users till yesterday night."*
- **Test Suite Modernization, Cleanup & `memory/passed_tests.md` Workflow (`memory/passed_tests.md`, `memory/PENDING_TESTS.md`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`)**:
  - Modernized the 5 legacy offline test suites (`test_announcement_template.py`, `test_invoice_plan_sync.py`, `test_wallet_deduction.py`, `test_whatsapp_headers.py`, `test_whatsapp_variable_resolver.py`) to run cleanly under `pytest` with in-memory DB mocks.
  - Verified **90 / 90** offline unit tests passing across all 17 offline suites, **84 / 84** JS/JSX files passing `@babel/parser`, and all backend `.py` files compiling cleanly via `py_compile`.
  - Created `memory/passed_tests.md` logging all 17 passed offline test suites (`2026-12-17`), removed those 17 passed test files from `backend/tests/` (leaving the 12 unrun live-server E2E scripts), and updated agent rules (`AGENTS.md`, `.cursorrules`, `.windsurfrules`) so future passed tests are removed from code and logged in `memory/passed_tests.md`.

---

## 2026-12-16

### V9.76 — Operator Dashboard Next 3-Month Invoice Estimates & Hidden Collected Revenue Toggle

- **Operator Dashboard Monthly Estimates (`backend/routers/operator_modules/announcements_dashboard.py`, `frontend/src/pages/operator/Dashboard.jsx`)**:
  - Added `_build_next_three_month_buckets()` and `_compute_monthly_estimates()` to `GET /api/operator/dashboard` (`get_operator_dashboard`), returning `monthly_estimates` for the next 3 calendar months (`month`, `label`, `short_label`, `estimated_value`, `invoice_count`, `plan_count`).
  - Projects recurring auto-generated invoices from active subscribers (`status="active"`, `deleted_at=None`) and active plans (`status="active"`) using `auto_invoice_days_before` (default `3`), tenure-scaled pricing (`_op._price_for_tenure`), tenure-scoped discounts (`get_applicable_plan_discount` matching `discount_validity`), operator GST (`charge_gst` + `gst_number` `exclusive`/`inclusive`), and expiry-date / legacy `billing_date` stepping.
  - Added the **Monthly Estimates** card grid (`data-testid="monthly-estimates-section"`) below **Monthly Value Snapshot** displaying each upcoming month's projected total invoice value and invoice count.
- **Hidden Invoice Revenue (Collected) with Show Value Toggle (`frontend/src/pages/operator/Dashboard.jsx`)**:
  - Masked **Invoice Revenue (Collected)** by default (`showRevenue = false`, showing `"₹ ••••••"` via `data-testid="revenue-value-masked"`) and added a right-side **Show Value** / **Hide Value** toggle button (`data-testid="toggle-revenue-btn"`) to reveal or hide the collected revenue figure (`data-testid="revenue-value-amount"`).
- **Pending Security Tasks Preserved (`memory/PENDING_TASKS.md`)**:
  - Kept `SEC-01` (Razorpay webhook signature verification) and `SEC-02` (Cashfree webhook verification bypass) open (`[ ]`) in `memory/PENDING_TASKS.md` per user instruction.
- **Tests (`backend/tests/test_dashboard_monthly_estimates.py`)**:
  - Added offline tests covering next 3-month projections (GST, tenure-scoped discounts, suspended subscriber exclusion), masked revenue + toggle UI controls, and `SEC-01`/`SEC-02` remaining open; **62/62** offline unit tests passing across all 12 suites, `py_compile`, and `@babel/parser` JSX verification.

---

### V9.75 — Hotfix for `WHATSAPP_SEND_COST` in Operator WhatsApp Notification (`backend/routers/operator_modules/reports_audit_whatsapp.py`)

- **Fix `NameError: name 'WHATSAPP_SEND_COST' is not defined` (`POST /api/operator/send-notification`)**:
  - Updated f-string interpolations in `send_whatsapp_notification()` (`reports_audit_whatsapp.py`) to reference `_op.WHATSAPP_SEND_COST` on both insufficient wallet balance (`HTTP 402`) detail messages and post-deduction log lines.
  - Added an automated AST undefined-global audit across all 15 split router modules (`backend/routers/operator_modules/*.py`, `backend/routers/admin_modules/*.py`) and `send_whatsapp_notification()` unit test in `backend/tests/test_sec03_arch01_arch02.py`; **60/60** offline unit tests passing.

---

### V9.74 — Full-App Responsiveness, Overdue Plan-Date Restart Option & AI Token Optimization

- **Complete App Responsiveness & Overflow Fixes (`frontend/src/index.css`, `frontend/src/components/Layout.jsx`, `frontend/src/components/ui/*`, `frontend/src/components/ListControls.jsx`, `frontend/src/pages/*`)**:
  - Added root horizontal overflow containment (`overflow-x: hidden` / `min-w-0`) across `index.css`, `AdminLayout` / `OperatorLayout` (`Layout.jsx`), and `Card` (`card.jsx`) so wide grid/table containers cannot push pages outside the viewport window.
  - Updated `TabsList` (`tabs.jsx`) to wrap multi-tab headers cleanly across breakpoints (`flex-wrap h-auto max-w-full`), bounded `DialogContent` (`dialog.jsx`) to viewport width and height (`w-[calc(100vw-1.5rem)] max-h-[90vh] overflow-y-auto`), wrapped `PaginationControls` (`ListControls.jsx`), and fixed narrow-viewport toolbars/tables/JSON `<pre>` blocks in `SearchableSubscriberSelect.jsx`, `Invoices.jsx`, `Subscribers.jsx`, `PublicInvoice.jsx`, and Admin/Operator `AuditLogs.jsx`.
- **Optional Plan Start & End Date Update on Overdue Invoice Payment (`backend/models.py`, `backend/routers/operator_modules/invoices_payments.py`, `frontend/src/pages/operator/Invoices.jsx`, `frontend/src/components/operator/invoices/InvoiceActionDialogs.jsx`)**:
  - Added `update_plan_dates: bool = False` to `InvoiceStatusUpdate` and `update_invoice_status()`: when an overdue invoice is marked paid with `update_plan_dates=True`, invoice line-item `service_start_date`/`service_end_date` recalculate from `payment_date` (preserving tenure validity/duration) and force-sync the subscriber's `plans[]` start & expiry dates (`force=True`) with full cancel-revert snapshot preservation.
  - Added an interactive **Update Plan Start & End Dates?** prompt inside the Confirm Payment dialog (`InvoiceActionDialogs.jsx`) whenever marking an overdue invoice fully paid, allowing operators to choose between keeping existing dates or restarting from the selected payment date.
- **AI Token & Context Efficiency Optimization (`.claudeignore`, `.cursorignore`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`)**:
  - Expanded `.claudeignore` and added `.cursorignore` to exclude `backend/venv/`, `node_modules/`, `frontend/build/`, `backups/`, `uploads/`, `memory/screenshots/`, `.pytest_cache/`, and large binary/archive files.
  - Streamlined `AGENTS.md`, `.cursorrules`, and `.windsurfrules` into compact, modular-shortcut references (<1.4 KB each) while keeping mandatory pre-push workflow rules intact.
- **Tests (`backend/tests/test_overdue_plan_restart_and_responsive.py`)**:
  - Added offline tests verifying overdue paid plan-date restart vs keep-existing behavior + cancel-snapshot preservation, responsive CSS/UI guards, and AI token optimization rules; **59/59** offline unit tests passing across all 11 suites and **12/12** modified `.jsx` files verified with `@babel/parser`.

---

## 2026-12-15

### V9.73 — Multi-Gateway Enablement, Operator Invoice Gateway Selection & Admin WhatsApp Stats Simplification

- **Admin WhatsApp Stats Card Removal (`frontend/src/pages/admin/WhatsAppStats.jsx`)**:
  - Removed the **Last 7 Days Activity** card section (`ActivityDayCards`) and the **By Category** breakdown listing card while keeping summary metrics, Automated vs Manual Breakdown, Message Logs table + category filters, and Webhook Events intact.
- **Enable All / Multiple Payment Gateways Together (`backend/models.py`, `backend/services/payment_gateway_service.py`, `backend/routers/admin_modules/settings_comms.py`, `backend/routers/admin_modules/whatsapp_config_gateways.py`, `frontend/src/pages/admin/Settings.jsx`, `frontend/src/components/admin/settings/GeneralTab.jsx`, `frontend/src/components/admin/settings/GatewaysTab.jsx`)**:
  - Added `enabled_payment_gateways` in `GlobalSettingsUpdate` / `/admin/settings` along with `normalize_enabled_gateways()` and `list_platform_payment_gateways()` so Admin can enable multiple or all gateways together (**Enable All Gateways** button + multi-select toggle pills) alongside a default fallback gateway.
  - Updated `POST /admin/payment-gateways` to key operator-specific gateway records by `{"operator_id": operator_id, "gateway_type": gw_type}` (allowing Razorpay, Cashfree, and PhonePe simultaneously per operator) and added `PATCH /admin/payment-gateways/{gateway_id}/toggle` + clickable active/inactive toggle in `GatewaysTab.jsx`.
- **Operator Payment Gateway Selection for Invoice Payments (`backend/services/invoice_view_service.py`, `backend/routers/operator_modules/staff_gateway.py`, `backend/routers/operator_modules/invoices_payments.py`, `backend/routers/public.py`, `frontend/src/pages/operator/Settings.jsx`, `frontend/src/pages/operator/Invoices.jsx`, `frontend/src/components/operator/invoices/InvoiceActionDialogs.jsx`)**:
  - Added `preferred_payment_gateway` on `InvoiceCustomization` / `invoice_settings`, `list_operator_payment_gateways()`, `GET /operator/payment-gateway` (`gateways[]` + `preferred_payment_gateway`), and `PUT /operator/payment-gateway/preference`.
  - Updated `POST /operator/invoices/{invoice_id}/payment-link` and `/public/invoice/{invoice_ref}*` endpoints (`create-payment-order`, `verify-payment`, and `available_gateways`) to honor the operator's preferred gateway or per-link selected gateway.
  - Added the **Payment Gateway for Invoice Payments** selector in Operator `Settings.jsx` and a **Select Payment Gateway** modal on `Invoices.jsx` when generating payment links with multiple active gateways.
- **Tests (`backend/tests/test_multi_gateway_and_admin_stats.py`)**:
  - Added offline tests covering Admin WA stats card removal, enabling all gateways together, assigning multiple gateways to one operator + toggle, and operator preferred/per-link invoice gateway selection; **56/56** offline unit tests passing and **7/7** modified `.jsx` files verified with `@babel/parser`.

---

## 2026-12-14

### V9.72 — Daily WhatsApp Partial Payment Reporting + Security Hardening (SEC-12, SEC-13)

- **Daily Operator WhatsApp Report Partial Payments (`backend/services/cron_service.py`)**:
  - Added `_parse_iso_utc()` and `_calc_collected_since()` and updated `run_daily_operator_report()` to aggregate payments collected today across both `paid` and `partial` invoices (handling partial payments in `payments_received`, multi-installment invoices completed today, legacy `amount_paid` partial invoices, and partial-then-gateway-paid balances) so `collected_today` reflects all partial and full collections.
- **30-Minute Impersonation Token TTL (`SEC-12`, `backend/utils.py`, `backend/dependencies.py`, `backend/routers/admin_modules/operators.py`)**:
  - Added `IMPERSONATION_TOKEN_TTL_MINUTES = 30` and `iat` claim enforcement in `create_token()`; capped `impersonate_operator` JWT and `access_token` cookie `max_age` to `1800`s (`30` mins, returning `expires_in: 1800`); validated maximum impersonation lifetime and active impersonating admin status in `get_current_user()`.
- **Non-Root Backend Docker Container (`SEC-13`, `backend/Dockerfile`, `docker/init-env.sh`)**:
  - Created non-root `appuser` (`10001:10001`), set ownership of `/app`, `/app/uploads`, `/app/backups`, and `/uploads`, used `COPY --chown=appuser:appuser`, switched runtime execution to `USER appuser`, and added backup volume ownership setup in `docker/init-env.sh`.
- **Tests (`backend/tests/test_daily_report_sec12_sec13.py`)**:
  - Added offline tests covering partial/multi-installment collection aggregation in `run_daily_operator_report`, 30-minute impersonation token TTL & forged-token rejection (`SEC-12`), and non-root `Dockerfile` / `init-env.sh` assertions (`SEC-13`); **54/54** offline unit tests passing.

---

## 2026-12-13

### V9.71 — Architecture & Performance Optimization, RBAC/Tenant Cleanup & Auto-Seed Hardening (SEC-03, FLOW-05/06, PERF-01/02/03, ARCH-01/02)

- **Auto-Remove `POST /api/seed` Once Admin Exists (`SEC-03`, `backend/server.py`)**:
  - Added `_remove_seed_route()` and `ensure_seed_route_state()` invoked during `startup_event()`, at the start of `seed_data()` (blocking out-of-band seeded DBs with HTTP `404`), and right after initial seeding completes so `/api/seed` is automatically unregistered once any non-deleted admin exists.
- **Complete Tenant Purge & System Reset Cleanup (`FLOW-05`, `backend/routers/admin_modules/operators.py`, `backend/routers/admin_modules/dashboard_audit_cron_reset.py`)**:
  - Updated `delete_operator` to also remove `whatsapp_web_templates`, `support_tickets`, `support_replies`, `background_jobs`, and `deleted_subscribers`.
  - Updated `execute_system_reset` to also clear `support_replies`, `whatsapp_web_templates`, `whatsapp_message_logs`, `background_jobs`, `pending_registrations`, and `password_recovery` while keeping admin settings/templates/plans/backups intact.
- **Frontend Route RBAC, Read-Only Support Access & Logout Race Fix (`FLOW-06`, `frontend/src/App.js`, `frontend/src/components/Layout.jsx`, `backend/routers/operator_modules/addons_checkout.py`, `backend/routers/support.py`)**:
  - Restricted `/operator/subscription` in `App.js` and `OperatorSidebar` (`operatorOnly: true`) and switched operator addon/checkout/subscription/renew endpoints to `require_operator_no_staff`.
  - Preserved full `/operator/support` ticket access for read-only operators and added a quick **Support** button in the read-only banner; updated `handleLogout` in both sidebars to `await logout()` before navigation.
- **Polling Removal, Cached Feature Flags & N+1 Fix (`PERF-01` & `PERF-02`, `frontend/src/App.js`, `backend/routers/support.py`)**:
  - Removed window focus and 60s `verifySession` polling intervals in `App.js`, added single-flight `loggingOutRef` 401 handling, and added 5-minute `featuresCacheRef` caching for `/operator/features`.
  - Replaced per-ticket `db.operators.find_one(...)` queries in `admin_list_tickets` with a single batched `$in` lookup.
- **Compound MongoDB & 90-Day TTL Indexes (`PERF-03`, `backend/database.py`, `backend/audit.py`, `backend/services/whatsapp_service.py`, `backend/routers/backup.py`)**:
  - Expanded `ensure_indexes()` (startup + post-restore) with compound query indexes on `invoices`, `subscribers`, `deleted_subscribers`, `audit_logs`, and `whatsapp_message_logs`, plus 90-day TTL indexes on BSON `ttl_indexed_at` datetimes (with backup JSON roundtrip support).
- **Persist Background Runner History (`ARCH-01`, `backend/services/background_runner.py`, `backend/routers/backup.py`, `backend/routers/admin_modules/dashboard_audit_cron_reset.py`)**:
  - Persisted thread background task state (`runner="thread"`, never `"pending"`) into `db.background_jobs` and added `get_background_run_status_async()` / `list_background_runs_async()` with MongoDB fallback across restarts while preserving synchronous `get_background_run_status()`.
- **Modularize Backend & Frontend Monoliths (`ARCH-02`)**:
  - Split `backend/routers/operator.py` into 9 modules under `backend/routers/operator_modules/` and `backend/routers/admin.py` into 6 modules under `backend/routers/admin_modules/` wired via `ModuleFacadeProxy` (`backend/routers/_module_proxy.py`), preserving all routes and monkeypatch behavior.
  - Extracted `frontend/src/pages/admin/Settings.jsx` into 8 tab components under `frontend/src/components/admin/settings/` and `frontend/src/pages/operator/Invoices.jsx` into 5 UI components under `frontend/src/components/operator/invoices/`.
- **Tests (`backend/tests/test_sec03_arch01_arch02.py`, `backend/tests/test_flows_05_06.py`, `backend/tests/test_perf_01_02_03.py`)**:
  - Verified **51/51** offline unit tests passing across all 8 offline test suites + `py_compile` + `@babel/parser` JSX syntax verification across all split/edited `.jsx` files.

---

### V9.70 — Suspended Subscriber Archive & Delete + Invoice Status Label + Security Hardening (SEC-06, SEC-07)

- **Show `(Suspended)` Status in Invoice Subscriber Selector (`backend/routers/operator.py`, `frontend/src/pages/operator/Invoices.jsx`)**:
  - Added `"status": 1` to the `GET /api/operator/subscribers/search` projection.
  - Updated `SearchableSubscriberSelect` in `Invoices.jsx` (`isSubscriberSuspended()` / `formatSubscriberName()`) to render `(Suspended)` after suspended/inactive subscriber names in both the search dropdown list and selected field label.
- **Suspended-Only Subscriber Delete & Operator Deleted Users Archive (`backend/routers/operator.py`, `backend/routers/backup.py`, `backend/routers/admin.py`, `frontend/src/pages/operator/Subscribers.jsx`)**:
  - Updated `DELETE /api/operator/subscribers/{subscriber_id}` (`require_operator_no_staff`) so non-staff operators can delete a subscriber **only** when their status is suspended (`"inactive"` / `"suspended"`), archiving the full record (`deleted_at`, `deleted_by_*`, `previous_status`) into `deleted_subscribers` and removing it from `subscribers` (with audit log).
  - Added `GET /api/operator/subscribers/deleted` (mounted before `/subscribers/{subscriber_id}`) returning the operator's archived deleted users sorted newest-first with optional search filtering.
  - Included `deleted_subscribers` in backup `COLLECTIONS`, admin operator deletion cleanup, and system reset cleanup.
  - Updated `Subscribers.jsx` to show the **Delete** menu item for non-staff operators only on suspended subscribers, and added the **Deleted Users** button beside **Bulk Upload** to load and browse archived deleted users directly on the page (with search, 15/page pagination, previous plans, and deletion timestamp/actor).
- **Security Hardening (`SEC-06` & `SEC-07`, `backend/server.py`, `backend/config.py`, `backend/services/env_service.py`, `backend/routers/backup.py`)**:
  - Enforced `API_DOCS_ENABLED` (`docs_url`, `redoc_url`, `openapi_url`), request body size caps (`MAX_UPLOAD_SIZE = 50 MB` on `multipart/form-data`, `MAX_JSON_SIZE = 10 MB` on other payloads returning `413`), and sliding-window rate limiting (`RATE_LIMIT_ENABLED`, `RATE_LIMIT_REQUESTS_PER_MINUTE`, stricter `min(20, ...)` limit on `/api/auth/*`, exempting `/api/health`, `/api/webhooks/*`, `/api/uploads/*`, and `OPTIONS` returning `429` + `Retry-After`) in `server.py`.
  - Removed hardcoded weak fallback secret literals across `config.py`, `backup.py`, and `env_service.py`; enforced strong non-default `JWT_SECRET` & `BACKUP_PASSWORD` in production and unified `get_backup_password()`.
- **Tests (`backend/tests/test_sec06_sec07_and_subscriber_features.py`, `backend/tests/test_overdue_pagination_sorting.py`)**:
  - Added offline tests covering `SEC-06` middleware enforcement, `SEC-07` secret validation, suspended search status, and suspended subscriber archival/listing; **38/38** offline unit tests passing.

---

## 2026-12-11

### V9.69 — Paid Invoice Cancel & Revert + Flow Cleanup (FLOW-02, FLOW-03, FLOW-04)

- **Cancel Paid Invoices & Revert All Changes (`backend/routers/operator.py`, `frontend/src/pages/operator/Invoices.jsx`)**:
  - Allowed operators (`PUT /api/operator/invoices/{invoice_id}/status`) to cancel already-`paid` invoices while keeping other non-cancel transitions out of `paid` blocked (`403`).
  - Snapshots pre-cancel payment state into `cancelled_payment_snapshot` and `audit_logs`, resets `amount_paid = 0.0`, `payments_received = []`, `paid_at = None`, `payment_mode = None`, `payment_id = None`, and `payment_link = None`, and invokes `revert_invoice_changes_on_cancel()` to revert subscriber plan expiries/start dates/added plans and un-consolidate any older rolled-up invoices.
  - Added **Cancel Paid Invoice** (`cancel-invoice-${invoice.id}`) action and confirmation dialog (`confirm-cancel-invoice-btn`) in `Invoices.jsx` detailing payment, plan, and consolidation reverts and refreshing both invoices and dashboard stats.
- **Remove Dead Gateway Stub & Zombie WebJS Code (`FLOW-02`, `backend/routers/operator.py`, `backend/config.py`, `frontend/src/pages/operator/Settings.jsx`)**:
  - Removed unreachable dead lines in `configure_payment_gateway`, deleted all decommissioned `/whatsapp-webjs/*` proxy endpoints and `WHATSAPP_WEBJS_URL`, and removed unused `waWebStatus`/QR polling code & imports from Operator `Settings.jsx` (keeping editable **WhatsApp Web** templates intact).
- **Backup & Restore Integrity (`FLOW-03`, `backend/database.py`, `backend/server.py`, `backend/routers/backup.py`)**:
  - Added `whatsapp_web_templates` to `COLLECTIONS` in `backup.py`, extracted `ensure_indexes(target_db)` into `database.py`, and called it at startup and after `_do_restore()` to rebuild `whatsapp_message_logs.message_id` and `webhook_events.received_at` indexes.
- **Unbounded Cron Cursor Streaming (`FLOW-04`, `backend/services/cron_service.py`)**:
  - Replaced bounded `.to_list(500|1000|5000)` batch loops with `_stream_cursor()` (`batch_size(500)` + `async for`) across auto-invoice generation, overdue/scheduled reminders, subscription expiry, wallet balance checks, and daily operator reports.
- **Tests (`backend/tests/test_flows_02_03_04.py`, `backend/tests/test_overdue_pagination_sorting.py`)**:
  - Added `test_operator_can_cancel_paid_invoice_and_revert_all_changes` and `test_flows_02_03_04.py` covering `FLOW-02`, `FLOW-03`, and `FLOW-04` (>1,000 subscribers/operators); **35/35** offline unit tests passing.

---

### V9.68 — Security Hardening (SEC-04, SEC-08, SEC-10) & Pre-Push Backlog Tracking

- **Disable Legacy OTP-Bypass Registration (`SEC-04`, `backend/routers/auth.py`)**:
  - Replaced `POST /api/auth/register` with a `410 Gone` handler (`include_in_schema=False`) directing clients to email OTP verification (`/api/auth/register-init` and `/api/auth/verify-otp`).
- **Atomic Wallet Balance & Top-Up Verification (`SEC-08`, `backend/routers/wallet.py`)**:
  - Updated `get_or_create_wallet`, `credit_wallet`, and `deduct_wallet` to use atomic MongoDB `find_one_and_update` + `$inc` + `{"balance": {"$gte": amount}}` overdraft preconditions and optional `idempotency_key` tracking.
  - Converted operator `wallet_suspended` / `is_read_only` toggles on low balance (< ₹50) and top-up/admin-credit recovery (≥ ₹50) to atomic conditional updates.
  - Updated `verify_topup_payment` to atomically claim `checkout_orders` (`status != "paid"` → `"paid"`) before crediting the wallet and awarding idempotent referral rewards.
- **Sanitized Support Payloads (`SEC-10`, `backend/models.py`, `backend/routers/support.py`)**:
  - Added `SupportTicketCreate`, `SupportTicketReplyCreate`, and `SupportTicketStatusUpdate` (`SanitizedModel` subclasses) across operator and admin support ticket endpoints while preserving `HTTP 400` validation responses.
- **Codebase Audit Backlog & Pre-Push Rules (`memory/PENDING_TASKS.md`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`, `memory/agent-handoff.md`, `memory/ROADMAP.md`, `README.md`)**:
  - Created `memory/PENDING_TASKS.md` capturing the full platform Code Map, security audit, broken-flow list, and P1/P2 improvements, and wired pre-push rules to review open items before pushing.
- **Tests (`backend/tests/test_security_sec04_sec08_sec10.py`, `backend/tests/test_overdue_pagination_sorting.py`)**:
  - Added offline unit tests covering `SEC-04`, concurrent wallet race/overdraft checks and idempotent top-up verification (`SEC-08`), and support `SanitizedModel` sanitization (`SEC-10`); 31 offline unit tests passing.

---

### V9.67 (Stable) — Simplify Invoices Page UI (Flat View Default & Remove WA Templates Button)

- **Operator Invoices Page UI Cleanup (`frontend/src/pages/operator/Invoices.jsx`)**:
  - Removed the **WA Templates** header button and modal from the Invoices page; WhatsApp Web message templates remain customizable from **Settings → WhatsApp Web** (`frontend/src/pages/operator/Settings.jsx`) and continue to apply automatically when clicking **Send via WhatsApp Web**.
  - Removed the `Flat` / `By Subscriber` view selector (`view-mode-toggle`) and grouped subscriber view (`groupedBySubscriber`), keeping the **Flat** invoice table view as the sole default view with search, status filter, amount sorting, and 15/page pagination.

---

### V9.66 — Fix WhatsApp Web Emoji Encoding & Add Customizable WhatsApp Web Templates

- **Fix Emojis Showing as `` in "Send via WhatsApp Web" (`frontend/src/lib/whatsappWeb.js`, `frontend/src/pages/operator/Invoices.jsx`)**:
  - Replaced `https://wa.me/...` (whose server redirect corrupts 4-byte UTF-8 emojis into `` / `U+FFFD` on WhatsApp Web) with `buildWhatsAppWebUrl()` opening `https://web.whatsapp.com/send?phone=...&text=...` directly on desktop and `https://api.whatsapp.com/send?phone=...&text=...` on mobile.
  - Added `normalizeWhatsAppText()` to strip unpaired UTF-16 surrogates / `U+FFFD` and NFC-normalize valid emojis prior to `encodeURIComponent`.
- **Customizable Operator WhatsApp Web Templates (`backend/models.py`, `backend/routers/operator.py`, `frontend/src/components/WhatsAppWebTemplatesEditor.jsx`, `frontend/src/pages/operator/Settings.jsx`, `frontend/src/pages/operator/Invoices.jsx`)**:
  - Added `WhatsAppWebTemplateConfig` and `GET` / `PUT /api/operator/whatsapp-web-templates` persisting per-operator `pending_template`, `overdue_template`, and `paid_template` messages in `whatsapp_web_templates`.
  - Added reusable `<WhatsAppWebTemplatesEditor />` (with clickable placeholder chips, per-template Reset Default, and live preview) accessible both from the **WhatsApp Web** tab in **Operator Settings** (`Settings.jsx`) and via the **WA Templates** button/modal on **Operator Invoices** (`Invoices.jsx`).
- **Unit & Runtime Tests**: Added `test_whatsapp_web_templates_get_and_update_preserves_emojis` in `backend/tests/test_overdue_pagination_sorting.py` (27/27 offline tests passing) and verified ESM `renderWhatsAppWebMessage` + `buildWhatsAppWebUrl` emoji URL roundtrip in Node.

---

### V9.65 — Cashfree Payment Gateway Integration & Optional Subscriber Hardware IDs

- **Cashfree Payment Gateway (`backend/services/cashfree_service.py`, `backend/services/payment_gateway_service.py`, `backend/routers/wallet.py`, `backend/routers/operator.py`, `backend/routers/public.py`, `backend/routers/webhooks.py`, `backend/routers/admin.py`)**:
  - Added `CashfreeService` (Cashfree PG API `2023-08-01`) supporting order creation, order/payment status verification (`verify_order_paid`), payment link creation (`create_payment_link`), HMAC webhook signature verification (`verify_webhook_signature`), QR code generation, and automatic Sandbox (`cfsk_ma_test_...`) vs Production environment selection.
  - Added `payment_gateway_service.py` (`get_platform_payment_gateway`, `get_operator_payment_gateway`) to resolve active `razorpay` or `cashfree` gateway configs uniformly across platform checkout, wallet topups, SaaS renewal links, invoice payment links, and public invoice payments.
  - Added `POST /api/webhooks/cashfree` verifying `x-webhook-signature` + `x-webhook-timestamp` and marking paid invoices.
- **Cashfree Frontend Checkout (`frontend/src/lib/cashfree.js`, `frontend/src/lib/paymentCheckout.js`, `frontend/src/pages/PublicInvoice.jsx`, `frontend/src/pages/operator/Wallet.jsx`, `frontend/src/pages/operator/Subscription.jsx`, `frontend/src/pages/admin/Settings.jsx`)**:
  - Added Cashfree JS SDK v3 loader (`https://sdk.cashfree.com/js/v3/cashfree.js`) and shared `openGatewayCheckout()` helper supporting both Cashfree modal checkout and Razorpay across Public Invoice, Wallet topups, and Subscription/Addon checkout.
- **Optional Subscriber Hardware IDs (`backend/models.py`, `backend/routers/operator.py`, `backend/services/job_queue_service.py`, `frontend/src/pages/operator/Subscribers.jsx`)**:
  - Added optional `cable_hardware_id` and `internet_hardware_id` fields (defaulting to `None` / `null`, coercing empty strings to `null`) to `SubscriberCreate` and `SubscriberResponse`, subscriber CRUD/search/sample CSV, bulk upload, and the Add/Edit Subscriber modal & table.
- **Unit Tests**: Added `test_cashfree_gateway_wallet_topup_public_invoice_link_and_webhook` and `test_subscriber_optional_hardware_ids_default_null_and_crud` in `backend/tests/test_overdue_pagination_sorting.py` (26/26 offline tests passing).

---

### V9.64 — Sorting for Plans & SaaS Plans Lists

- **Operator Plans Sorting (`frontend/src/pages/operator/Plans.jsx`)**:
  - Made all columns in the Operator Plans table sortable via clickable headers: **Plan Name**, **Price**, **Base Validity** (chronological by months: Monthly → Yearly), **Available Tenures** (count), **Tax** (`0` when `tax_type === "none"`), and **Status**.
  - Added a synchronized **Sort** dropdown (`PLAN_SORT_OPTIONS`) next to search (`Name`, `Price`, `Validity`, `Tax %` ascending/descending) resetting pagination to page 1.
- **Admin SaaS Plans Sorting (`frontend/src/pages/admin/SaaSPlans.jsx`)**:
  - Added a **Sort** dropdown (`SAAS_PLAN_SORT_OPTIONS`) in the SaaS Plans header to sort plan cards by **Name**, **Monthly Price**, or **Per Invoice Price** ascending/descending, resetting pagination to page 1.
- **Natural String Sorting (`frontend/src/components/ListControls.jsx`)**:
  - Updated `sortItemsByField` string comparisons to use case-insensitive natural ordering (`localeCompare(..., undefined, { numeric: true, sensitivity: "base" })`).

---

## 2026-12-10

### V9.63 — Remind All Status Filter, Remove Subscriber Migrate Button & 3-Month Audit Log Cleanup

- **Payment Reminders ("Remind All") Status Selection (`backend/routers/operator.py`, `frontend/src/pages/operator/Invoices.jsx`)**:
  - Added **Pending**, **Partial**, and **Overdue** checkboxes to the **Remind All** modal on `frontend/src/pages/operator/Invoices.jsx` with live recalculation of selected invoice count, skipped no-phone count, wallet fee (`₹0.50`/message), balance after deduction, and validation guards.
  - Added `RemindAllRequest` and status validation/filtering on `GET /api/operator/invoices/remind-all/preview` and `POST /api/operator/invoices/remind-all` so only reminders matching the chosen invoice statuses are cost-checked, dispatched in the background, and billed to the wallet.
- **Subscribers Page Cleanup (`frontend/src/pages/operator/Subscribers.jsx`)**:
  - Removed the `Migrate to Expiry Billing` button and its `handleMigrateToExpiry` handler from the Subscribers page.
- **Audit Log 3-Month Auto-Deletion & Page Notices (`backend/services/cron_service.py`, `backend/server.py`, `frontend/src/pages/admin/AuditLogs.jsx`, `frontend/src/pages/operator/AuditLogs.jsx`)**:
  - Extracted shared `_delete_docs_older_than_months()` and added `cleanup_old_audit_logs()` (`AUDIT_LOG_RETENTION_MONTHS = 3`) and `run_daily_audit_log_cleanup()`.
  - Wired audit log cleanup into app startup via `spawn_background_thread` and scheduled the daily `daily_audit_log_cleanup` job at `03:25` IST in `backend/server.py`.
  - Added a 3-month auto-deletion info notice banner on both Admin and Operator Audit Logs pages.
- **Unit Tests**: Added `test_remind_all_status_filtering_and_partial_selection` and `test_cleanup_old_audit_logs_deletes_older_than_3_months` in `backend/tests/test_overdue_pagination_sorting.py` (24/24 offline tests passing).

---

### V9.62 — 3-Month WhatsApp Log Auto-Cleanup, Background Stats Refresh & Invoices Remind All

- **WhatsApp 3-Month Log Auto-Deletion (`backend/services/cron_service.py`, `backend/server.py`, `frontend/src/pages/admin/WhatsAppStats.jsx`, `frontend/src/pages/operator/WhatsAppStats.jsx`)**:
  - Added `cleanup_old_whatsapp_logs()` (`WHATSAPP_LOG_RETENTION_MONTHS = 3`) and `run_daily_whatsapp_log_cleanup()` using `relativedelta(months=3)` to delete `whatsapp_message_logs` older than 3 months and invalidate cached WhatsApp stats when rows are purged.
  - Wired cleanup into app startup via `spawn_background_thread` and scheduled the daily `daily_whatsapp_log_cleanup` job (`03:15` IST) in `backend/server.py`.
  - Added a 3-month auto-deletion info notice banner to both Admin and Operator WhatsApp Stats pages.
- **Background WhatsApp Stats Refresh (`backend/services/whatsapp_service.py`, `backend/routers/admin.py`, `backend/routers/operator.py`, `frontend/src/pages/admin/WhatsAppStats.jsx`, `frontend/src/pages/operator/WhatsAppStats.jsx`)**:
  - Extracted shared `compute_whatsapp_stats()`, `refresh_whatsapp_stats_cache()`, and `get_whatsapp_stats_with_cache()` and updated `GET /api/admin/whatsapp-stats` and `GET /api/operator/whatsapp-stats` with `refresh` and `background_only` query parameters.
  - Updated Admin & Operator WhatsApp Stats pages so background polling (`?background_only=true` every 60s) silently updates the server cache in a daemon thread without changing visible UI state or flashing loading spinners, filter typing does not trigger automatic main-thread queries, and clicking **Refresh** loads fresh numbers cleanly.
- **Invoices Page "Remind All" Button & Wallet-Checked Background Dispatch (`backend/routers/operator.py`, `frontend/src/pages/operator/Invoices.jsx`)**:
  - Removed the `Bulk Upload` button, unused bulk upload handlers, and bulk dialog from `frontend/src/pages/operator/Invoices.jsx`, replacing it with **Remind All**.
  - Added `GET /api/operator/invoices/remind-all/preview` and `POST /api/operator/invoices/remind-all` (`WHATSAPP_SEND_COST = 0.5` = ₹0.50 per message, matching manual WhatsApp sends): previews eligible `pending`, `partial`, and `overdue` invoices with subscriber WhatsApp numbers, skipped count, total deduction, and operator wallet balance, and dispatches `_run_remind_all_worker` on `spawn_background_thread(..., prevent_overlap=True)` to send reminders, log messages (`trigger="remind_all"`), and deduct wallet per send.
- **Unit Tests**: Added `test_cleanup_old_whatsapp_logs_deletes_older_than_3_months`, `test_whatsapp_stats_background_only_vs_manual_refresh`, and `test_remind_all_preview_and_background_execution_deducts_wallet` in `backend/tests/test_overdue_pagination_sorting.py` (22/22 offline tests passing).

---

## 2026-12-08

### V9.61 — WhatsApp Stats Daily Activity Cards

- **WhatsApp Stats UI (`frontend/src/pages/admin/WhatsAppStats.jsx`, `frontend/src/pages/operator/WhatsAppStats.jsx`)**:
  - Replaced `MiniBarChart` under **Last 7 Days Activity** on both Admin and Operator WhatsApp Stats pages with responsive daily activity cards (`ActivityDayCards`).
  - Each day card shows `dd/mm`, weekday, total messages sent/failed, and individual `Sent` / `Failed` counts alongside a 7-day totals summary bar (`7-Day Total`, `Sent`, `Failed`).

---

## 2026-12-08

### V9.60 — Subscriber Modal Fixes, Tenure-Scoped Discounts & Partial Payment Template Persistence

- **Edit Subscriber Modal Plan Deletion & Placeholder Fixes (`frontend/src/pages/operator/Subscribers.jsx`)**:
  - Replaced array-index plan row keys (`key={`plan-row-${index}`}`) and `openPlanCombo` index tracking with stable per-row `_rowKey` identifiers (`createPlanRow()`) so deleting a plan row no longer shifts state or Radix `<Select>` / `<Popover>` values onto remaining plans.
  - Stored zero/empty discounts as `""` so `placeholder="0"` displays properly and users can edit/clear discounts without sticky zeroes; added `plan.plan_name` fallback on the Plan combobox, normalized `YYYY-MM-DD` date values (`toDateInputValue()`), ensured Tenure `<Select>` options always include the active validity, pre-populated `openEditDialog` immediately (with `activeEditIdRef` guard), and reset modal state cleanly on close/cancel.
- **Tenure-Scoped Subscriber Plan Discounts (`backend/models.py`, `backend/services/invoice_helpers.py`, `backend/services/cron_service.py`, `backend/routers/operator.py`, `backend/services/job_queue_service.py`, `frontend/src/pages/operator/Subscribers.jsx`)**:
  - Added `discount_validity: Optional[str]` on `SubscriberPlan` to bind each plan discount to the tenure it was configured for.
  - Added `get_applicable_plan_discount()` in `backend/services/invoice_helpers.py` and wired it into `_create_auto_invoice` and `_create_first_invoice` (`CronJobService`) so a discount set on one tenure (e.g. ₹500 on `yearly`) is never applied to a different invoice tenure (e.g. `monthly`), clamping discounts cleanly to `[0, base_amount]`.
  - Updated `sync_subscriber_plans_from_invoice()` to preserve/backfill `discount_validity` before updating `selected_validity`, persisted `discount_validity` on subscriber create/update/bulk upload, and cleared stale cross-tenure discounts when switching plans or tenures in the Subscriber modal.
- **WhatsApp Partial Payment Template Assignment Fix (`backend/models.py`, `backend/routers/admin.py`)**:
  - Added `partial_payment_template: Optional[str]` to `WhatsAppTemplateSettings` (`backend/models.py`) and wired it into `GET` and `PUT /api/admin/whatsapp-template-settings` (`backend/routers/admin.py`) so assigned Partial Payment templates persist instead of reverting to "— Not Assigned —".
- **Unit Tests**: Added `test_subscriber_discount_scoped_by_tenure_in_sync_and_cron` and `test_whatsapp_template_settings_persists_partial_payment_template` in `backend/tests/test_overdue_pagination_sorting.py` (19/19 offline tests passing).

---

## 2026-12-04

### V9.59 — Operator & Admin Audit Logs Filtering

- **Operator Audit Logs Backend Filtering**: Updated `GET /api/operator/audit-logs` (`backend/routers/operator.py`) to accept optional `search`, `action`, `role`, `module`, `date_from`, and `date_to` query filters (matching `user_name`, `action`, `module`, `ip_address`, case-insensitive action/role/module filtering, and inclusive `date_to` end-of-day range up to `T23:59:59.999999`).
- **Admin Audit Logs Filter Fix**: Updated `GET /api/admin/audit-logs` (`backend/routers/admin.py`) so `module` filters work even when combined with `search`, included `action` in `search`, made `date_to` inclusive up to `T23:59:59.999999`, and expanded action/role/module dropdown options in `frontend/src/pages/admin/AuditLogs.jsx`.
- **Operator Audit Logs Filter Bar**: Updated `frontend/src/pages/operator/AuditLogs.jsx` with a full filter bar (search input, Action / Role / Module selects with dynamic option discovery, From/To date range inputs, Apply Filters, Clear with active filter count badge, Refresh, and 15/page pagination).
- **Unit Tests**: Added `test_operator_and_admin_audit_logs_filters` in `backend/tests/test_overdue_pagination_sorting.py` (17/17 offline unit tests passing).

---

## 2026-12-04

### V9.58 — Overdue Invoice Editing & Background Worker Threads

- **Edit Overdue Invoices**:
  - Updated `PUT /api/operator/invoices/{invoice_id}` (`backend/routers/operator.py`) to accept both `pending` and `overdue` invoices, removed a stray undefined `if status == "cancelled":` block inside `update_invoice`, and recalculated status via `is_due_date_passed(data.due_date)` (extending an overdue invoice's due date to today or future automatically resets status to `pending`).
  - Enabled **Edit Invoice** in the action menu for `overdue` invoices alongside `pending` in `frontend/src/pages/operator/Invoices.jsx`.
- **Daemon Background Thread Runner**:
  - Added thread/event-loop-isolated `database._ScopedDBProxy` (`ContextVar` + `create_isolated_db()` in `backend/database.py`) and `spawn_background_thread()` (`backend/services/background_runner.py`) with overlap protection and in-memory run status tracking so background work executes on dedicated daemon threads with isolated Motor clients rather than blocking Uvicorn's main event loop thread.
- **Cron Jobs & Announcements in Background Threads**:
  - Updated all 6 manual cron trigger endpoints in `backend/routers/admin.py` (`generate-invoices`, `send-reminders`, `process-scheduled-reminders`, `check-expiry`, `check-wallet`, `send-operator-report`) to return immediately (`status: "started"`, `queued: true`, `run_id`), execute on background daemon threads, and added `GET /api/admin/cron/runs/{run_id}`.
  - Updated scheduled APScheduler cron jobs (`daily_backup`, `daily_invoices`, `daily_reminders`, `daily_expiry`, `daily_overdue_check`, `daily_wallet_check`, `daily_operator_report`, and 30s `process_background_jobs`) in `backend/server.py` to dispatch onto daemon worker threads.
  - Updated `POST /api/operator/announcements` (`backend/routers/operator.py`) to count recipients synchronously, defer fetching up to 10,000 subscribers and sending WhatsApp/email notifications to a daemon worker thread with bounded concurrency (`asyncio.Semaphore(10)`) and batch `insert_many` queueing.
  - Updated UI handlers in `frontend/src/pages/admin/Settings.jsx` and `frontend/src/pages/operator/Announcements.jsx` to surface immediate background status toasts without locking the screen.
- **Backup, PDF & Invoice WhatsApp Offloading**:
  - Updated `POST /api/admin/backup/create`, `POST /api/admin/backup/restore/{backup_id}`, and `POST /api/admin/backup/purge-old` (`backend/routers/backup.py`) to run via `spawn_background_thread` with gzip/JSON disk I/O offloaded to `asyncio.to_thread`, added `GET /api/admin/backup/runs/{run_id}`, and updated `frontend/src/pages/admin/Backup.jsx` & `Settings.jsx`.
  - Offloaded ReportLab PDF rendering and QR code generation to `asyncio.to_thread` in `GET /api/operator/invoices/{invoice_id}/pdf` (`backend/routers/operator.py`) and `GET /api/public/invoice/{invoice_ref}/pdf` (`backend/routers/public.py`).
  - Moved post-action WhatsApp notifications in `create_invoice` (`POST /api/operator/invoices`) and `update_invoice_status` (`paid` & `partial` in `PUT /api/operator/invoices/{invoice_id}/status`) onto daemon worker threads.
- **Unit Tests**: Expanded `backend/tests/test_overdue_pagination_sorting.py` to 16 passing offline tests (covering overdue invoice edit + status recalculation, background cron trigger dispatch, background announcement delivery, background backup/purge, thread-offloaded PDF rendering, and background payment-paid WhatsApp send).

---

## 2026-12-04

### V9.57 (Stable) — Include Overdue & Partial Balances in Total Pending Value

- **Shared Pending Amount Helper**: Added `get_invoice_pending_amount()` in `backend/services/invoice_helpers.py` returning the remaining unpaid balance (`final_amount - amount_paid` for `pending`/`overdue`, and `final_amount - get_invoice_collected_amount()` for `partial`; `0.0` for `paid`, `cancelled`, and `consolidated`).
- **Operator Dashboard KPIs**: Updated `GET /api/operator/dashboard` (`backend/routers/operator.py`) so both `total_pending_value` (removed the 5000-doc cap) and `total_value_pending_this_month` include `pending`, `overdue`, and unpaid remaining balances from `partial` invoices.
- **Unit Tests**: Added `test_operator_dashboard_pending_value_includes_overdue_and_partial` in `backend/tests/test_overdue_pagination_sorting.py` (11/11 offline unit tests passing).

---

## 2026-12-04

### V9.56 — VPS Reboot Auto-Start & Latest Image Loader Script

- **Auto-Start & Image Updater (`vps-restart.sh`)**: Added bash script at repo root to automatically start the eBill stack on server boot/restart and ensure the latest pre-built Docker images are loaded and running:
  - Waits for Docker daemon readiness (`docker info`, starting `docker` service if needed) and registry DNS/network connectivity before pulling.
  - Auto-detects the deployment directory (`SCRIPT_DIR`, `/root/ebill`, `/root/ShubhApp`, `/opt/ebill`), Compose file (`docker-compose.prod.yml` preferred, fallback to `docker-compose.ghcr.yml`), and env file (`.env.production` preferred, fallback to `.env`), with `--dir`, `--compose`, and `--env-file` overrides.
  - Pulls latest images (`docker compose pull`, falling back cleanly to cached local images if offline on cold boot unless `--require-pull` is set), runs `up -d --remove-orphans` to recreate containers cleanly, waits for the `backend` health check (up to 90s), prunes dangling images, and logs output to `/var/log/ebill-restart.log`.
  - Built-in boot registration via `sudo bash vps-restart.sh --install` (creates & enables `/etc/systemd/system/ebill-autostart.service` ordered after `network-online.target` and `docker.service`, with `@reboot` cron fallback if `systemd` is unavailable) plus `--uninstall`, `--status`, and `--no-pull` flags.

---

## 2026-12-04

### V9.55 (Stable) — Operator Audit Logs Serialization & Legacy Data Fix

- **Operator Audit Logs Fix**: Fixed `GET /api/operator/audit-logs` (`backend/routers/operator.py`) to coerce non-dict/string `old_value` and `new_value` fields (such as support ticket IDs logged by admin actions in `backend/routers/support.py` and `admin.py`), safely parse `Z`-suffixed or missing `created_at` timestamps, fill safe defaults for missing user metadata, and skip unrecoverable legacy documents instead of raising Pydantic `ValidationError` (HTTP 500).
- **Dict Audit Payloads**: Updated `log_audit` calls in `backend/routers/support.py` and `backend/routers/admin.py` to pass structured dicts (`{"ticket_id": ...}`, `{"operator_id": ...}`) instead of raw ID strings.
- **Frontend Response Hardening**: Updated `frontend/src/pages/operator/AuditLogs.jsx` to safely accept both array and `{ logs }` payload formats.
- **Unit Test**: Added `test_operator_audit_logs_handles_string_values_and_legacy_docs` in `backend/tests/test_overdue_pagination_sorting.py` (10/10 offline unit tests passing).

---

## 2026-12-04

### V9.54 — Pagination (15/page), Amount Column Sorting & Automatic Overdue Invoice Status

- **Unified Pagination (15 per page)**: Added `frontend/src/components/ListControls.jsx` (`DEFAULT_PAGE_SIZE = 15`, `PaginationControls`, `paginateItems`) and applied consistent 15-item pagination across all admin and operator lists, tables, and grids:
  - **Admin**: `Dashboard.jsx` (Recent Payments), `Operators.jsx`, `SaaSPlans.jsx`, `DiscountCodes.jsx`, `Wallets.jsx` (wallets & transactions), `Reports.jsx` (Revenue by Operator & Recent Subscriptions), `Settings.jsx` (Payment Gateways & Backups), `Support.jsx`, `AuditLogs.jsx`, `Backup.jsx`, `ErrorLogs.jsx`, `WhatsAppStats.jsx` (Message Logs, Webhook Events & Error Logs), `WhatsAppTemplates.jsx`.
  - **Operator**: `Subscribers.jsx`, `Plans.jsx`, `Invoices.jsx` (Flat & By Subscriber views), `Payments.jsx`, `Reports.jsx`, `SubscriberLedgerPage.jsx` (Invoice History & All Payments), `SubscriberLedger.jsx`, `Wallet.jsx`, `Subscription.jsx` (Payment History), `Addons.jsx`, `Staff.jsx`, `Announcements.jsx`, `AuditLogs.jsx`, `WhatsAppStats.jsx`, `Support.jsx`.
  - Updated backend default limits to `15` in `backend/routers/admin.py`, `backend/routers/operator.py`, `backend/routers/backup.py`, `backend/routers/wallet.py`, and `backend/routers/support.py`.
- **Amount Column Sorting**: Added `SortableAmountHead` and `sortItemsByField` (client-side + server-side `sort_by` / `sort_order`) wherever amounts are displayed:
  - **Admin**: `Dashboard.jsx` (`Base`, `GST`, `Total`), `DiscountCodes.jsx` (`Discount`), `Wallets.jsx` (`Balance`, `Amount`, `Balance After`), `Reports.jsx` (`Revenue`, `Tax`, and server-sorted `Base`, `Discount`, `GST`, `Total` via `GET /api/admin/reports/saas-subscriptions`).
  - **Operator**: `Plans.jsx` (`Price`), `Invoices.jsx` (`Amount` in Flat & Grouped views + `Outstanding` / `Paid` group sorting), `Payments.jsx` (`Invoice Amt`, `Paid Amt` via `GET /api/operator/payments`), `Reports.jsx` (`Amount`, `Tax` via `GET /api/operator/reports/invoices`), `SubscriberLedgerPage.jsx` & `SubscriberLedger.jsx` (`Amount`), `Wallet.jsx` (`Amount`, `Balance` via `GET /api/operator/wallet/transactions`), `Subscription.jsx` (`Amount`).
- **Automatic Overdue Invoice Status Transition**:
  - Added `is_due_date_passed()` and `sync_overdue_invoices()` in `backend/services/invoice_helpers.py` using IST calendar-day comparison (pending invoices transition to `overdue` once their IST due date has passed; `partial`, `paid`, `cancelled`, and `consolidated` invoices are preserved).
  - Registered `run_daily_overdue_check` (`daily_overdue_check` at `00:10` IST) and startup sync in `backend/server.py` and `backend/services/cron_service.py`, plus real-time sync in dashboard, invoices, reports, ledger, public invoice view (`invoice_view_service.py`), invoice create/update (`operator.py`), and bulk invoice upload (`job_queue_service.py`).
  - Enabled `Generate Payment Link` and `Mark as Paid` / `Record More Payment` actions for `overdue` invoices in `frontend/src/pages/operator/Invoices.jsx`.
- **Unit Tests**: Added `backend/tests/test_overdue_pagination_sorting.py` covering IST due-date checks, `sync_overdue_invoices`, `run_daily_overdue_check`, and 15-per-page pagination + amount sorting across payments, SaaS subscriptions, and wallet transactions.

---

## 2026-12-03

### V9.53 — Payment Totals Parity, Partial Filter, Cancel Revert & Edit Form Fix

- **Dashboard & Payments Total Collected Parity**: Shared `get_invoice_collected_amount()` and `build_payment_records()` in `backend/services/invoice_helpers.py` used by both `GET /api/operator/dashboard` and `GET /api/operator/payments`. Both now count `paid` invoices by `final_amount` (even when `paid_at` is missing) and `partial` invoices strictly by amount received (`payments_received` / `amount_paid`). Removed the 1000-doc truncation on dashboard revenue and added server-computed `total_collected`, `unique_subscribers`, and `top_mode` in `/operator/payments`, consumed by `Payments.jsx` and formatted consistently in `Dashboard.jsx`.
- **Invoices Partial Status Filter**: Added `Partial` (`value="partial"`) to the status filter dropdown in `frontend/src/pages/operator/Invoices.jsx` and fixed `groupedBySubscriber` to account for partial `amount_paid` and exclude `consolidated` invoices from outstanding totals.
- **Revert Changes on Invoice Cancellation**: Added `sync_subscriber_plans_from_invoice()` and `revert_invoice_changes_on_cancel()` in `backend/services/invoice_helpers.py`, wired into `create_invoice`, `update_invoice`, `update_invoice_status`, and `cron_service.py`. Cancelling an invoice now reverts `subscriber.plans[]` expiry/start/status (or removes newly added plans) using stored `plan_sync_snapshot` + remaining active invoices, and un-consolidates any older invoices rolled into the cancelled invoice.
- **Invoice Edit Form Pre-fill / Placeholder Fix**: Fixed `SearchableSubscriberSelect` (direct lookup via `GET /operator/subscribers/{id}` + `subscribers` prop + `fallbackName`), `PlanCombobox` (`fallbackLabel`), `handleEditInvoice` date parsing / custom-item detection / tenure inference / legacy empty `line_items` fallback, and sent `selected_validity` in `handleSubmit`.

---

## 2026-12-03

### V9.52 — Merge 9.48–9.50 Features & Fixes into Live (V9.51)

Merged the diverged `9.48`, `9.49`, and `9.50` GitHub feature/bugfix branches into `live` (V9.51), preserving `docker-compose.prod.yml` (`127.0.0.1:27017:27017`).

#### 1. Partial Payment WhatsApp Template & Announcement Subscriber Picker (from `9.50`)
- **WhatsApp Template Type `partial_payment`**: Added `partial_payment` category, preset template, and variables (`amount_paid`, `amount_paid_raw`, `balance_due`, `balance_due_raw`) in `backend/services/whatsapp_service.py`, `frontend/src/pages/admin/WhatsAppTemplates.jsx`, and `frontend/src/pages/admin/Settings.jsx`.
- **Backend Trigger**: `update_invoice_status` (`backend/routers/operator.py`) sends a `partial_payment` WhatsApp notification and logs to `whatsapp_message_logs` when an invoice is marked `partial`.
- **Announcement Subscriber Picker**: Added `SubscriberPicker` multi-select component with debounced search and select-all/clear-all in `frontend/src/pages/operator/Announcements.jsx`.

#### 2. Payments Tab, Date Formatting & Invoice Fixes (from `9.49`)
- **Payments Tab (`/operator/payments`)**: Added `frontend/src/pages/operator/Payments.jsx`, sidebar navigation in `Layout.jsx`/`App.js`, and `GET /api/operator/payments` in `backend/routers/operator.py` with search, XLSX/CSV export (`xlsx`), and print support.
- **Date Format (`dd/mm/yyyy`)**: Added `frontend/src/utils/dateFormat.js` (`formatDate`, `formatDateTime`, `formatDateShort`) and applied across admin and operator pages.
- **Invoice Edit & Legacy Parsing Fixes**: Fixed stale subscriber selection in `SearchableSubscriberSelect` (`Invoices.jsx`) and hardened `_parse_invoice_document()` (`backend/routers/operator.py`) for legacy invoices missing amount fields.

#### 3. Bug Fixes (from `9.48`)
- **Dashboard Pending Value**: `total_pending_value` now counts only `"pending"` invoices (excluding `"overdue"`).
- **Cron Non-Deleted Operators Filter**: `check_overdue_invoices` in `backend/services/cron_service.py` filters out deleted operators.
- **Announcement Template Variables**: Added `ANNOUNCEMENT_TYPE_TEMPLATES` & `ANNOUNCEMENT_VARIABLE_OPTIONS` in `WhatsAppTemplates.jsx`.
- **Impersonated Audit Logs**: `GET /api/operator/audit-logs` now permits admin users impersonating an operator.
- **Background Announcement Notifications**: Extracted `_send_announcement_notifications()` into FastAPI `BackgroundTasks`.

#### 4. CI/CD Docker Build Compatibility
- Updated `frontend/Dockerfile` (`npm ci ... || npm install ...`) so Docker builds succeed cleanly when `package.json` adds `xlsx` ahead of `package-lock.json`.

---



## 2026-09-29

### V9.51 — Revert MongoDB host port back to 27017

Reverted MongoDB host port from `27018` back to `127.0.0.1:27017:27017`. Stop the native MongoDB service on the VPS before deploying to free up port 27017:
```bash
sudo systemctl stop mongod
sudo systemctl disable mongod
```
Then re-deploy. SSH tunnel command: `ssh -L 27017:127.0.0.1:27017 root@45.196.196.21 -N`

**Files changed:**
- `docker-compose.prod.yml` — MongoDB port `27018` → `27017`

---



## 2026-09-29

### V9.50 — Fix MongoDB port conflict on VPS (27017 already in use by native MongoDB)

Port 27017 on the VPS host was already allocated by a native (non-Docker) MongoDB installation. Docker could not bind `127.0.0.1:27017:27017`.

**Fix:** Changed host-side port to `27018`. Container still runs MongoDB internally on 27017; host exposes it on `127.0.0.1:27018`.

**Updated SSH tunnel command:**
```
ssh -L 27018:127.0.0.1:27018 root@45.196.196.21 -N
```
**Updated Compass connection string:**
```
mongodb://admin:<password>@localhost:27018/saas_db?authSource=admin
```

**Files changed:**
- `docker-compose.prod.yml` — MongoDB host port `27017` → `27018`

---



## 2026-09-29

### V9.49 — Expose MongoDB on VPS loopback for SSH tunnel access (Compass)

Changed MongoDB service in `docker-compose.prod.yml` from `expose` (Docker-internal only) to `ports: 127.0.0.1:27017:27017` (VPS loopback only). This allows MongoDB Compass (or any Mongo client) on a developer laptop to connect securely via an SSH tunnel without exposing port 27017 to the open internet.

**How to connect from laptop:**
1. Open SSH tunnel: `ssh -L 27017:127.0.0.1:27017 root@45.196.196.21 -N`
2. Open MongoDB Compass and use: `mongodb://admin:<password>@localhost:27017/saas_db?authSource=admin`

**Files changed:**
- `docker-compose.prod.yml` — MongoDB `expose` → `ports: 127.0.0.1:27017:27017`

---



## 2026-07-23

### V9.48 — Fix Subscriber ID Migration script database connection and console encoding

Fixes database connection inside Docker containers and encoding errors in Windows shells for `backend/scripts/migrate_subscriber_ids.py`.

* **DB Connection Fix**: Updated the script to import database configuration and initialization (`db`, `client`, etc.) directly from `database.py`. This ensures it automatically respects `MONGO_URI` and any Docker/production config.
* **Console Encoding Fix**: Replaced Unicode symbols (`→`, `✅`, `❌`) with ASCII characters (`->`, `[OK]`, `[ERROR]`) to prevent `UnicodeEncodeError` when running on Windows CMD/PowerShell or other shells with limited encoding support.

---

## 2026-07-14

### V9.47 — Migrate existing subscriber UUIDs → EB-format IDs

Added safe, idempotent migration that converts old UUID-format subscriber IDs to the new short EB-format (e.g. `EB4K7X2M9Q`).

**Collections updated:**
- `subscribers.id`
- `invoices.subscriber_id`

**Two ways to run the migration:**

#### Option A — Admin API (easiest, works on running production)
```bash
# 1. Preview first (no changes made)
curl -H "Authorization: Bearer <admin_token>" \
  https://app.e-bill.in/api/admin/migrate-subscriber-ids/preview

# 2. Run live migration
curl -X POST -H "Authorization: Bearer <admin_token>" \
  https://app.e-bill.in/api/admin/migrate-subscriber-ids
```

#### Option B — Docker exec (after deploy)
```bash
docker exec -it ebill-backend-1 python scripts/migrate_subscriber_ids.py --dry-run
docker exec -it ebill-backend-1 python scripts/migrate_subscriber_ids.py
```

**Files added/changed:**
- `backend/routers/admin.py` — `GET /admin/migrate-subscriber-ids/preview` + `POST /admin/migrate-subscriber-ids`
- `backend/scripts/migrate_subscriber_ids.py` — standalone script

**Safety:** Idempotent — re-running only touches subscribers still in UUID format. Existing EB-format IDs are never modified.

---



## 2026-07-14

### V9.19 — Uppercase Customer IDs + Previous Pending display bug fix

#### 1. Subscriber IDs now uppercase
- `generate_subscriber_id` updated: `EB` prefix + 8 `[A-Z0-9]` characters → e.g. `EB4K7X2M9Q`
- File: `backend/utils.py`

#### 2. Public Invoice — Previous Pending items restored (bug fix)
**Bug:** Previous Pending consolidated items also have `is_custom: true` in the backend. The earlier fix incorrectly used `isCustomItem` to suppress dates and links, which also hid Previous Pending dates and invoice links.

**Fix:** Introduced `hideCustomDetails = isCustomItem && !isPreviousPending`. Only truly custom line items (setup fees, equipment, etc.) have dates hidden. Previous Pending items always show "Till <date>" and their invoice number links.

| Item type | Date shown | Invoice links shown |
|-----------|-----------|---------------------|
| Regular plan | ✅ `start → end` | — |
| Previous Pending | ✅ `Till <date>` | ✅ Invoice numbers |
| Custom (is_custom + NOT PP) | ❌ hidden | ❌ hidden |

File: `frontend/src/pages/PublicInvoice.jsx`

---



## 2026-07-14

### V9.18 — Short Subscriber IDs (`eb` + 8 alphanumeric)

**New subscriber ID format:** `eb` + 8 lowercase alphanumeric chars → e.g. `eb4k7x2m9q` (10 chars total)
- Pattern: `^eb[a-z0-9]{8}$`, 36^8 ≈ 2.8 trillion combinations
- Collision-safe: DB uniqueness check with 20 retry attempts
- URL example: `/operator/subscribers/eb4k7x2m9q/ledger`

**Files changed:**
- `backend/utils.py` — new `generate_subscriber_id(db)` async function
- `backend/routers/operator.py` — `create_subscriber` uses `await generate_subscriber_id(db)`
- `backend/services/job_queue_service.py` — bulk upload uses `await generate_subscriber_id(db)`
- `frontend/src/pages/operator/Subscribers.jsx` — Customer ID shown below subscriber name in list
- `frontend/src/pages/PublicInvoice.jsx` — "Customer ID" field added to invoice details grid

**Backward compatible:** Existing subscribers keep their old UUIDs and remain accessible via old URLs. Only new subscribers get short IDs.

---



## 2026-07-14

### V9.17 — Fix: Caddy stays (unhealthy) + Invalid credentials after rename

#### Issue 1: Caddy (unhealthy) — `curl` not in `caddy:2.8-alpine`
`caddy:2.8-alpine` is a minimal Alpine image with no `curl`. All our previous health checks using `["CMD", "curl", ...]` silently failed → container always unhealthy.

**Fix:** Changed Caddy health check to use `wget` (provided by Alpine busybox):
```yaml
test: ["CMD", "wget", "-qO-", "http://localhost:2019/config/"]
```
This hits Caddy's built-in admin API (always returns HTTP 200 when Caddy is running).

**Files:** `docker-compose.prod.yml`, `docker-compose.ghcr.yml`

#### Issue 2: Invalid credentials — MongoDB volume renamed with project
When compose project name changed from `shubhapp` → `ebill`, Docker auto-created new EMPTY volume `ebill_mongo_data`. Existing data stayed in `shubhapp_mongo_data` → zero users → login fails.

**Fix (permanent):** Pinned explicit `name:` to all volumes so they never change with project rename:
```yaml
volumes:
  mongo_data:
    name: ebill_mongo_data   # fixed — won't change if project is renamed
  caddy_data:
    name: ebill_caddy_data
  caddy_config:
    name: ebill_caddy_config
```

**One-time VPS data migration required** — see instructions below.

---



## 2026-07-14

### V9.16 — Fix: VPS Deploy Port 27017 Conflict

**Error:** `Bind for 127.0.0.1:27017 failed: port is already allocated`

**Root cause:** After renaming the deploy folder from `/root/ShubhApp` → `/root/ebill`, the old `shubhapp-mongodb-1` container was still running and bound to host port `127.0.0.1:27017`. The new `ebill-mongodb-1` tried to bind the same port → conflict.

**Fix 1 — Remove MongoDB host port binding (permanent):**
- `docker-compose.prod.yml` — Changed `ports: "127.0.0.1:27017:27017"` → `expose: ["27017"]`
- `docker-compose.ghcr.yml` — Same change
- Backend connects to MongoDB via internal Docker network (`mongodb:27017`) — no host binding needed. DB still accessible via `docker exec ebill-mongodb-1 mongosh`.

**Fix 2 — Deploy script cleans up old-path containers before starting new ones:**
- `.github/workflows/docker-build-push.yml` — Added loop to stop containers from `/root/ShubhApp`, `/root/ShubhApp ` (with space), `/opt/ebill` before starting new ones.

**Immediate manual fix for current VPS (before next deploy):**
```bash
cd /root/ShubhApp
docker compose -f docker-compose.prod.yml --env-file .env.production down
# Then push to live to trigger a fresh deploy to /root/ebill
```

---



## 2026-07-11

### V9.15 — Revert DB default to `saas_db` + Deploy folder renamed to `ebill` + e-bill.in Caddyfile ready

#### 1. DB name reverted to `saas_db`
V9.14 (ebill_db rename) was fully reverted. All files use `saas_db` as default fallback.
To change DB name in future: set `DB_NAME=<name>` in `DOTENV_PRODUCTION` secret — no code changes needed.
Also fixed stray hardcode in `backend/tests/test_whatsapp_headers.py` (`client.ebill_db` → env var).

#### 2. Deploy folder default changed: `ShubhApp` → `ebill`
**Root cause of duplicate folders** (`ShubhApp` + `ShubhApp  ` with trailing space): `DEPLOY_PATH` GitHub secret had trailing whitespace. Default hardcoded path also said `/root/ShubhApp`.

**Files changed:**
- `.github/workflows/docker-build-push.yml` — default `'/root/ShubhApp'` → `'/root/ebill'` (2 lines)
- `.github/workflows/deploy.yml` — default `'/opt/ebill'` → `'/root/ebill'`
- `vps-bootstrap-optionb.sh` — default `'/root/ShubhApp'` → `'/root/ebill'`

**User must also:**
1. Update GitHub Secret `DEPLOY_PATH` to `/root/ebill` (trim any trailing spaces)
2. On VPS: `mv /root/ShubhApp /root/ebill && rm -rf "/root/ShubhApp  "` (adjust for actual folder names)
3. Then trigger a new deploy

#### 3. Caddyfile + docker-compose updated for `e-bill.in` static site hosting
See details below.

---

### V9.14 — ~~Centralize DB Name: `saas_db` → `ebill_db` everywhere~~ (REVERTED in V9.15)

All hardcoded `saas_db` strings removed. Database name is now driven exclusively by the `DB_NAME` environment variable, with `ebill_db` as the default fallback everywhere.

**Files changed (16 total):**

| File | Change |
|------|--------|
| `backend/database.py` | Default fallback `"saas_db"` → `"ebill_db"` (2 places) |
| `backend/config.py` | Default fallback `'saas_db'` → `'ebill_db'` |
| `docker-compose.prod.yml` | `${DB_NAME:-saas_db}` → `${DB_NAME:-ebill_db}` (2 places) |
| `docker-compose.ghcr.yml` | `${DB_NAME:-saas_db}` → `${DB_NAME:-ebill_db}` (2 places) |
| `docker-compose.yml` | `${DB_NAME:-saas_db}` → `${DB_NAME:-ebill_db}` (2 places) |
| `docker/init-env.sh` | Default `saas_db` → `ebill_db` (2 places) |
| `vps-setup.sh` | Prompt default `saas_db` → `ebill_db` |
| `vps-bootstrap-optionb.sh` | Prompt default `saas_db` → `ebill_db` |
| `backend/tests/test_whatsapp_webhook_status.py` | Hardcoded → `os.environ.get("DB_NAME", "ebill_db")` |
| `backend/tests/test_first_invoice_validity.py` | Hardcoded `"saas_db"` → env var |
| `backend/tests/test_invoice_plan_sync_e2e.py` | `os.environ["DB_NAME"] = "saas_db"` → `os.environ.setdefault("DB_NAME", "ebill_db")` |
| `backend/tests/test_announcement_template.py` | Fallback `'saas_db'` → `'ebill_db'` |
| `backend/tests/test_plan_revamp.py` | Fallback `"saas_db"` → `"ebill_db"` (5 places) |
| `backend/tests/test_wallet_deduction.py` | Fallback `'saas_db'` → `'ebill_db'` |
| `DEPLOYMENT.md` | Example `DB_NAME=saas_db` → `DB_NAME=ebill_db` |
| `memory/agent-handoff.md` | Updated note |

**How to change DB name in future:** Only update `DB_NAME=<new_name>` in your `.env.production` / GitHub `DOTENV_PRODUCTION` secret. No code changes needed.

**⚠️ Data Migration Required** (one-time, for existing VPS with data in `saas_db`):
```bash
docker exec shubhapp-mongodb-1 mongodump \
  --username $MONGO_ROOT_USERNAME --password $MONGO_ROOT_PASSWORD \
  --authenticationDatabase admin --db saas_db --out /tmp/db_migrate

docker exec shubhapp-mongodb-1 mongorestore \
  --username $MONGO_ROOT_USERNAME --password $MONGO_ROOT_PASSWORD \
  --authenticationDatabase admin \
  --nsFrom 'saas_db.*' --nsTo 'ebill_db.*' /tmp/db_migrate
```

---



## 2026-07-11

### V9.13 — Fix: Caddy Health Check (unhealthy container after deploy)

**Problem:** After every deployment, `docker ps` showed Caddy container as `(unhealthy)`.

**Root Cause:** The Caddy health check in `docker-compose.prod.yml` and `docker-compose.ghcr.yml` used `curl -f http://localhost/`. The Caddyfile only has a site block for the operator's domain (e.g., `app.e-bill.in`), **not** for `localhost`. So Caddy returns a 404/error for `http://localhost/` → Docker marks it unhealthy.

**Fix:** Changed the Caddy health check to use Caddy's built-in admin API at port `2019`:
```
test: ["CMD", "curl", "-sf", "http://localhost:2019/"]
```
The admin API is always available inside the Caddy container when Caddy is running, regardless of domain/site configuration. This is the correct way to health-check Caddy from within the container.

**Files changed:**
- `docker-compose.prod.yml` — Caddy `healthcheck.test`
- `docker-compose.ghcr.yml` — Caddy `healthcheck.test`

**Immediate fix for running VPS (without redeploying):**
```bash
# SSH into VPS, then:
docker inspect --format='{{.State.Health.Status}}' shubhapp-caddy-1
# Edit docker-compose.prod.yml health check, then:
docker compose -f docker-compose.prod.yml --env-file .env.production up -d caddy
```

---

# Current Version: V9.12

## 2026-05-11

### V9.12 — Feature Pack: Subscriber Expiry Audit, Backup Pagination, Operator WA Stats

#### 1. Subscriber Plan Expiry Audit Trail (Operator)
- **New endpoint** `GET /api/operator/subscribers/{subscriber_id}/expiry-audit` — returns timeline of plan expiry changes derived from the subscriber's invoice line items.
- **Frontend**: Added "Expiry History" option in the subscriber row dropdown (⋮ menu). Opens a timeline dialog showing plan name, service period (start → end), invoice number (badge), invoice status, and timestamp.
- Empty state shown when no invoice-based expiry events found.

#### 2. Backup List Pagination (Admin)
- **Backend**: `GET /api/admin/backup/list` now accepts `page` (default 1) and `per_page` (default 10, max 100) query params. Returns `{ backups, total, page, per_page, total_pages }` instead of a flat array.
- **Frontend** (`admin/Backup.jsx`): Added pagination controls below the backup table (Previous/Next buttons with "Page X of Y"). Total count card updated to reflect `total` from API.

#### 3. Operator WhatsApp Stats Page
- **New endpoints**:
  - `GET /api/operator/whatsapp-stats` — stats filtered by operator's own messages (total, today, this month, sent/failed, success rate, by_category, by_trigger, recent 7-day chart).
  - `GET /api/operator/whatsapp-message-logs` — paginated message logs with filters (status, category, date range, search).
- **New page** `frontend/src/pages/operator/WhatsAppStats.jsx` — stat cards, 7-day bar chart, by-category breakdown, paginated logs table with filters.
- **Navigation**: Added "WA Stats" link to operator sidebar (visible only when `whatsapp_notifications` feature is active).
- **Route**: `/operator/whatsapp-stats` (accessible by operator and staff).



## 2026-04-26

### V9.11 — WhatsApp delivery & read tracking via Cloud API webhook

Surfaces real WhatsApp delivery state in the Admin → WhatsApp Stats → Message Logs → "View Status" modal.

#### Backend
- New webhook endpoint `GET/POST /api/webhooks/whatsapp` (`routers/webhooks.py`).
  - GET: Meta verification handshake (`hub.mode`, `hub.challenge`, `hub.verify_token`) — echoes challenge as `text/plain` only when token matches stored value. Returns 403 otherwise.
  - POST: parses `entry[].changes[].value.statuses[]` and updates the matching `whatsapp_message_logs` doc by `message_id`.
- Forward-only state machine via `_STATUS_RANK` (sent → delivered → read; failed always wins). Never downgrades.
- Sets `delivered_at`, `read_at`, `failed_at` per event. If `read` arrives without prior `delivered`, `delivered_at` is auto-filled.
- Failed events capture Meta error info: `error_code`, `error_title`, combined `error_message` from `errors[].error_data.details`.
- Each status push appends an audit record to `events[]` (status, timestamp, source).
- Orphan events (unknown `message_id`) create a placeholder row with `trigger='webhook_orphan'` so admin still sees them.
- Webhook always returns 200 to prevent Meta retry storms.
- `services/whatsapp_service.log_whatsapp_message` now seeds `delivery_status`, `delivered_at`, `read_at`, `failed_at`, `error_code`, `error_title`, `events[]` on the initial send-time row.
- `WhatsAppConfig` model adds `webhook_verify_token`. `GET /api/admin/whatsapp-config` returns masked `webhook_verify_token_preview`. `PUT` persists it; the raw token is never returned.
- `GET /api/admin/whatsapp-message-logs` accepts `delivery_status` query param (`sent | delivered | read | failed`).

#### Frontend
- WhatsApp Stats → Message Logs:
  - New "Delivery" filter dropdown (4 options: Sent / Delivered / Read / Failed).
  - Status column now renders a `DeliveryStatusBadge` (✓ / ✓✓ grey / ✓✓ blue / Failed) reflecting `delivery_status`.
  - "View Status" modal redesigned with a 3-step delivery timeline (Sent → Delivered → Read) plus an explicit "Failed at delivery" row showing `failed_at`, `error_code`, and `error_title` from Meta.
  - Modal explains "Awaiting delivery confirmation" when no webhook callbacks yet received.
- Admin → Settings → Platform WhatsApp Config: new "Webhook Verify Token" input (password-masked, current value shown as preview). Help text shows the exact webhook URL to paste into Meta.

#### Backend tests (10/10 pass)
- `/app/backend/tests/test_whatsapp_webhook_status.py` covers verify handshake (correct + wrong), config persistence + masking, sent → delivered → read pipeline, no-downgrade rule, failed-with-error-codes, orphan creation, and `delivery_status` query filter.

#### Meta dashboard configuration (manual, one-time)
1. Meta App Dashboard → WhatsApp → Configuration → Webhooks.
2. Set Callback URL: `<REACT_APP_BACKEND_URL>/api/webhooks/whatsapp` (e.g. `https://pending-invoice-calc.preview.emergentagent.com/api/webhooks/whatsapp`).
3. Set Verify Token: arbitrary string — paste the same value in Admin → Settings → Platform WhatsApp Config → Webhook Verify Token, save.
4. Subscribe to the **messages** field on the WhatsApp Business Account.


## 2026-04-25

### V9.10 — Bug fix: First invoice amount on multi-tenure subscribers + workspace cleanup

#### Bug fix — First invoice billed wrong amount for non-default `selected_validity`
For a ₹500/month plan with a yearly subscriber, the first invoice showed ₹500 instead of ₹6000. Two root causes:
1. `routers/operator.py` (~L1325) grouped enriched plan rows by `op_plan.validity` (always 'monthly') instead of the subscriber's effective `selected_validity`. Fixed: group by `ep.selected_validity or op_plan.validity`.
2. `services/cron_service.py` `_create_first_invoice` used `plan["price"]` directly, ignoring tenure. Fixed: scale via `VALIDITY_MONTHS` map (`raw_price / base_months * sel_months`) and persist `selected_validity` on the line item.

Verified end-to-end via `/app/backend/tests/test_first_invoice_validity.py` (5/5 pass): monthly→500, quarterly→1500, half_yearly→3000, yearly→6000, mixed-tenure subscriber → one invoice per effective tenure group.

#### Workspace cleanup (Cat 1, 2, 3)
- Removed 15 root-level temp scripts (`/app/backend_test_v*.py`, `debug_auth.py`, `fix_gst_config.py`, etc.).
- Removed 20 old `iteration_*.json` reports + 14 stale pytest XMLs (kept latest `iteration_21.json` + `first_invoice_validity_results.xml`).
- Removed 10 superseded backend tests in `/app/backend/tests/` (`test_billing_platform.py`, `test_billing_refactor.py`, `test_task5_multi_plan.py`, `test_iteration{5,6,7}_*.py`, `test_new_features_iteration4.py`, `test_p0_features.py`, `test_task6_roles_session.py`, `test_task8_admin_wallet.py`).
- Categories 4/5/6 (backend migrations, shadcn UI, stale docs) preserved per user instruction.


## 2026-04-24

### V9.10: Bulk Upload — Multi-Tenure & Calendar-Month Expiry Support

Updated all three bulk upload modules (plans / subscribers / invoices) and their sample CSV templates to support the multi-tenure plan feature (V8.32) and calendar-month expiry calculation (V8.29).

#### Plans bulk upload (`job_queue_service.py` — `_run_bulk_plans`)
- New column **`available_validities`** — comma-separated list (e.g. `"monthly,quarterly,yearly"`).
- Base `validity` is always auto-included. Invalid tenures produce a row-level error.
- Plan document stored with `available_validities` list.

#### Subscribers bulk upload (`job_queue_service.py` — `_run_bulk_subscribers`)
- New columns **`tenure_1..5`** — selected validity per plan slot (e.g. `yearly`).
- Blank tenure defaults to the plan's base `validity`. Tenure not in `available_validities` → row error.
- Expiry date calculation changed from fixed `+N days` (old `VALIDITY_DAYS_BULK`) to **`start + N calendar months – 1 day`** using `dateutil.relativedelta` — consistent with V8.29.
- Subscriber plan entry stores `selected_validity`.

#### Invoices bulk upload (`job_queue_service.py` — `_run_bulk_invoices`)
- New column **`selected_validity`** (optional).
- When `base_amount` is blank: **auto-calculated** as `plan.price / base_months × selected_months` — consistent with V8.32 price formula.
- `selected_validity` stored in invoice line item.

#### Sample CSV templates (`routers/operator.py`)
| Endpoint | New column(s) | Example |
|---|---|---|
| `GET /plans/sample-csv` | `available_validities` | `"monthly,quarterly,half_yearly,yearly"` |
| `GET /subscribers/sample-csv` | `tenure_1..3` | `yearly`, `quarterly` |
| `GET /invoices/sample-csv` | `selected_validity` | `yearly`, blank = base |

Added `relativedelta` import to `job_queue_service.py`.

**Backend: 19/19 tests passing.**

---

### V8.32: Multi-Tenure Plan Support

Operators can now create one plan with multiple enabled tenures (monthly / quarterly / half-yearly / yearly) and choose the tenant at subscriber assignment or invoice creation time — no need to create separate plans per period.

#### Price formula
`price_for_tenure = plan.price / base_validity_months × selected_tenure_months`
_(plan.validity = base reference; plan.price = price for that base period)_

| Base (monthly ₹500) | Quarterly | Half-Yearly | Yearly |
|---|---|---|---|
| ₹500 | ₹1,500 | ₹3,000 | ₹6,000 |

#### Backend — `models.py`
- `OperatorPlanCreate` + `OperatorPlanResponse`: added `available_validities: List[str]`.
- `SubscriberPlan`: added `selected_validity: Optional[str]`.
- `InvoiceLineItem`: added `selected_validity: Optional[str]`.

#### Backend — `routers/operator.py`
- `create_plan` / `update_plan`: persist `available_validities` (base validity always included).
- `get_plans`: back-fills `available_validities = [validity]` for legacy plans with no field.
- `create_subscriber` / `update_subscriber`: expiry date uses `selected_validity` (falls back to `plan.validity`).
- Helper `_price_for_tenure(base_price, base_validity, selected_validity)` added.

#### Backend — `services/invoice_helpers.py`
- `build_invoice_payload`: when `selected_validity` differs from plan's base validity, auto-scales `base_amount` via `_price_for_tenure`. Stores `selected_validity` in enriched line item.

#### Backend — `services/cron_service.py`
- `_create_invoice_for_plans`: reads `selected_validity` from subscriber plan data; scales price accordingly.
- `_group_by_validity` block: groups by `selected_validity` (not plan validity).

#### Frontend — `Plans.jsx`
- Base Validity dropdown (price reference) + **Available Tenures checkbox grid** (4 tiles with computed prices per tenure).
- Plan table: shows Base Validity column + Available Tenures badges.

#### Frontend — `Subscribers.jsx`
- Plan assignment row: **Tenure dropdown** appears after plan select, listing only `available_validities`. Shows scaled price per tenure. Expiry auto-updates on tenure change.

#### Frontend — `Invoices.jsx`
- Plan line-item: **Tenure dropdown** after plan select. Price (`base_amount`) and `service_end_date` auto-recalc on tenure change.

---



**Backend** — `GET /api/admin/whatsapp-message-logs`:
- `per_page` default changed from 50 → 20; max enforced at 20 via `Query(20, ge=1, le=20)`.

**Frontend** — `frontend/src/pages/admin/WhatsAppStats.jsx`:

1. **Message Logs table**:
   - Removed the "Message ID" column.
   - Added a **"View" column** (last) with an Eye-icon button on every row.
   - Trigger labels updated with new triggers: `auto_invoice_create`, `first_invoice`, `manual_announcement`.

2. **Pagination**: Always visible (moved outside the `logs.length === 0` block). Shows `«`, `<`, numbered page pills (up to 5), `>`, `»` controls and "Page X of Y · Z total".

3. **"Message Status" modal** (new):  Opened by the Eye button. Shows:
   - Status banner: **"Sent & API Accepted"** (green, has message_id) / **"Sent (No Receipt)"** / **"Failed"** (red, shows error).
   - Detail grid: Sent At · Trigger · Recipient Phone · WA ID · Template · Category · Invoice # · Operator ID.
   - Full WhatsApp Message ID block with explanatory note about delivery vs acceptance.

---



#### 1. Complete WhatsApp message logging (all sends now logged)
Three previously un-logged send paths now write to `whatsapp_message_logs`:

| Location | Trigger field | What was missing |
|----------|--------------|-----------------|
| `operator.py` — announcement loop | `manual_announcement` | Result captured + `log_whatsapp_message` added |
| `operator.py` — auto-send on `POST /invoices` | `auto_invoice_create` | `wa_result` captured + log block added |
| `cron_service.py` — fallback `send_text_message` (wallet balance alert) | `cron_wallet` | Log call added after text send |

All log calls are wrapped in `try/except` so a logging failure never disrupts the send path.

#### 2. First-invoice WhatsApp send (`generate_first_invoice: true`)
`CronJobService._create_first_invoice` now sends the invoice notification via WhatsApp **and** logs it (trigger=`first_invoice`) after inserting the invoice — using the same pattern as `_create_invoice_for_plans`. Gracefully skips if WhatsApp is not configured.

**Files changed:**
- `backend/routers/operator.py`
- `backend/services/cron_service.py`

---



#### 1. Remove invoice_value_this_month from Admin Dashboard
- Removed `invoice_value_this_month` field from `GET /api/admin/dashboard` and the corresponding frontend KPI card. The subscriber overview section is back to 4 cards.

#### 2. Calendar-Month Expiry Date Calculation
Replaced fixed-day expiry arithmetic (`start + N days`) with calendar-month arithmetic (`start + N months - 1 day`) everywhere plan expiry dates are computed.

| Validity | Old | New (example start Apr 21) |
|----------|-----|---------------------------|
| Monthly | +30 days = May 21 | +1 month −1 day = **May 20** |
| Quarterly | +90 days = Jul 20 | +3 months −1 day = **Jul 20** |
| Half-Yearly | +180 days = Oct 18 | +6 months −1 day = **Oct 20** |
| Yearly | +365 days = Apr 21 | +12 months −1 day = **Apr 20** |

Edge cases handled correctly via `dateutil.relativedelta` (e.g. Jan 31 + 1 month = Feb 28/29).

**Backend changes:**
- `backend/routers/operator.py`: Added `_VALIDITY_MONTHS` constant + `_calc_plan_expiry(start, validity)` helper. Updated all 4 expiry calculation sites: `create_subscriber`, `update_subscriber`, `migrate_subscribers_to_expiry_dates`, `update_invoice_status` (mark-paid extension).
  - Mark-paid: `new_expiry = base_date + relativedelta(months=N)`, `new_start = base_date + 1 day`
- `backend/services/cron_service.py`: Updated `service_end` in `_create_invoice_for_plan` to use `relativedelta(months=N) - timedelta(days=1)`.

**Frontend changes:**
- `frontend/src/pages/operator/Subscribers.jsx`: `calcExpiry` now uses `Date.UTC + month arithmetic - 1 day` for the "Plan Expires On" preview.

---

## 2026-04-24

### V8.28: Admin Dashboard — Revised Revenue & Invoice Value Metrics

Updated the **"Subscriber Overview"** section of the admin dashboard (`/admin`):

1. **"Invoice Charges / mo"** (renamed from "Approx Revenue / mo") — now calculates the platform's expected monthly invoice-charge revenue as: Σ (operator's `per_invoice_price` × operator's active subscriber count) across all active operators. Tooltip updated accordingly.
2. **"Invoice Value (This Month)"** — new KPI card showing the total `final_amount` of all non-cancelled invoices generated this month across all operators.

**Backend** — `GET /api/admin/dashboard`:
- `approx_monthly_revenue`: replaced plan-price normalization with `per_invoice_price × active_sub_count` aggregation per operator.
- `invoice_value_this_month` (new field): sum of `final_amount` for invoices with `created_at >= start_of_month` and `status != "cancelled"`.

**Frontend** — `frontend/src/pages/admin/Dashboard.jsx`:
- 4th subscriber card title/hint updated to "Invoice Charges / mo".
- 5th card added: "Invoice Value (This Month)" (purple, `FileText` icon).
- Subscriber Overview grid updated to `grid-cols-2 md:grid-cols-3 lg:grid-cols-5`.

---

## 2026-04-23

### V8.27: Admin Dashboard — Subscriber Overview Section

Added a new **"Subscriber Overview"** section to the admin dashboard (`/admin`) sitting right below the existing Operator Overview, with 4 new KPI cards aggregated across all operators:

1. **Total Subscribers** — count of all non-deleted subscribers across the platform
2. **Active Subscribers** — subscribers with `status: "active"`
3. **Suspended Subscribers** — subscribers with `status: "suspended"`
4. **Approx Revenue / mo** — estimated monthly recurring revenue = Σ (active plan prices ÷ validity-in-months) across all active subscribers' active plans. Title tooltip: "Sum of active plan prices, normalized to monthly"

**Backend** — `GET /api/admin/dashboard` response extended with `total_subscribers`, `active_subscribers`, `suspended_subscribers`, `approx_monthly_revenue` (rounded to 2 dp).
**Frontend** — `frontend/src/pages/admin/Dashboard.jsx`: new `subscriberCards` array + new `<section>` rendered in a 2/4-col responsive grid.

Verified: current test data shows 46 active subscribers, ₹18,000/mo approx revenue.

---

## 2026-04-23

### V8.26: Pagination + Spacing Polish on Operator Invoices

- **Pagination** on `/operator/invoices` with fixed page size of **20 items per page**. Works in both view modes:
  - Flat view: 20 invoices per page
  - By Subscriber view: 20 subscriber groups per page (each group's nested invoices not paginated — operators can see all invoices for a given subscriber at once)
- Pagination bar shows `Showing X–Y of N invoices/subscribers` and `Previous / Page i of N / Next` controls. Hides automatically when total items ≤ 20.
- Page resets to 1 when search term, status filter, or view mode changes.
- **Spacing**: bumped the main page container from `space-y-6` → `space-y-8` so the list no longer looks glued to the search/filter bar above.

**Files**
- `frontend/src/pages/operator/Invoices.jsx`: `currentPage` + `PAGE_SIZE=20` state, effect to reset page on filter/view change, inline `PaginationBar` component, paged slice rendered in both flat and grouped branches.

---

## 2026-04-23

### V8.25: Consolidated "By Subscriber" View on Operator Invoices Page

Added a new view toggle on the operator `/operator/invoices` page. Operators can flip between the original **Flat** table (unchanged) and a new **By Subscriber** grouped view where each subscriber with invoices becomes an expandable card.

**What each subscriber card shows**
- Subscriber name
- Validity mix pills (e.g. `Monthly × 6`, `Half-Yearly × 1`, `Custom × 2`)
- Aggregate totals: **Outstanding** (₹), **Paid** (₹), **Invoices** (count)
- Click to expand → nested table with all their invoices (same row actions: Mark as Paid, Download PDF, Send WhatsApp, Edit, Cancel, etc.)

**Why this matters**
After the `plan_expiry_date` billing refactor, each validity (Monthly / Quarterly / Half-Yearly / Yearly) gets its own independent invoice per billing cycle. A subscriber with Monthly + Half-Yearly plans now has multiple concurrent invoices. This view lets operators see at a glance: "Rajesh owes ₹1,050 across 2 invoices (1 Monthly pending + 1 Half-Yearly pending)" instead of hunting through a flat list.

**Extras**
- "Expand all" / "Collapse all" controls
- Groups sorted by outstanding amount desc, then name
- Each line-item pill now shows its validity inferred from its service window (e.g. `Broadband Basic | Monthly`)
- Filters/search work identically in both views (the view toggle is purely a rendering choice)

**Files**
- `frontend/src/pages/operator/Invoices.jsx` — new `viewMode` + `expandedSubscribers` state, `getValidityLabel()`, `groupedBySubscriber` (memoized), `renderInvoiceRow()` extracted helper for reuse, view-aware rendering block.

**Testing**
- Testing agent (iteration 20) verified **9/9 scenarios passing**: toggle, expand/collapse, filter/search integration, regression on row actions, mixed-validity subscriber card.

---


## 2026-04-23

### V8.24: Billing Engine Refactor — `plan_expiry_date` Architecture (COMPLETE)

Switched the entire billing engine from the legacy `billing_date` (day-of-month) approach to an exact `plan_expiry_date` approach. This fixes yearly-plan over-invoicing and makes billing windows precise.

**Backend**
- `backend/models.py`: `SubscriberPlan` gained `plan_start_date` + `plan_expiry_date` (ISO YYYY-MM-DD). `SubscriberCreate` gained `generate_first_invoice: bool`.
- `backend/routers/operator.py`:
  - `create_subscriber` now computes `plan_expiry_date = plan_start_date + validity_days` per plan and (optionally) triggers `_create_first_invoice` immediately.
  - `update_invoice_status` (mark-paid) extends each matching `plans[].plan_expiry_date` by the plan's validity days, using `base_date = max(old_expiry, paid_date)` so early payments don't shorten the cycle.
  - Added `POST /api/operator/subscribers/migrate-to-expiry-dates` — idempotent backfill.
- `backend/services/cron_service.py`:
  - `generate_upcoming_invoices` now queries `plans.plan_expiry_date` within the `days_before` notice window (no more 28-day hardcoded yearly bug). Legacy `billing_date` fallback preserved for unmigrated subscribers.
  - New `_create_first_invoice` helper for on-creation invoicing.
  - Operator query relaxed to `status: {$nin: ['suspended','deleted']}` so legacy docs without a status field are still processed.
- `backend/services/job_queue_service.py`: Bulk CSV upload now parses `plan_start_date_1..5` columns (legacy `billing_date_1..5` still accepted as fallback).
- `backend/seed_test_data.py`: Seeded test operator now always has `status: 'active'`.

**Frontend**
- `frontend/src/pages/operator/Subscribers.jsx`:
  - Plan rows now show **Plan Start Date** input with auto-computed **Plan Expires On** preview (via `calcExpiry(start, validity)`).
  - Added **"Generate First Invoice Now?"** toggle in the Add/Edit Subscriber dialog.
  - Added **"Migrate to Expiry Billing"** action button that calls the migration endpoint.
  - Bulk Upload CSV template and instructions updated to use `plan_start_date_1..5` columns.

**Bug Fixes (during refactor)**
- `_create_first_invoice` was calling a non-existent `self._get_next_invoice_number(...)` — fixed to use `utils.generate_invoice_number_atomic(self.db)`.
- Silent `except Exception` in `create_subscriber` first-invoice branch was masking the above bug — promoted to `logger.error(..., exc_info=True)`.
- Backfilled all legacy operators missing the `status` field (`{status: {$exists: false}}` → `'active'`).

**Tests**
- `/app/backend/tests/test_billing_expiry_refactor.py` — **11/11 passing** (default start/expiry math, explicit start date, first-invoice on/off, mark-paid extension, migration idempotency, sample CSV headers, cron no-error, cron skips far-future, cron creates in notice window).

---

## 2026-04-19

### V8.23: GST Control Settings for SAAS Plans & Wallet Topups

#### New Feature: Configurable GST Charges
- **Admin Settings:** Added toggle controls to enable/disable GST charges independently for:
  - SAAS Plan subscriptions (purchases and renewals)
  - Wallet topups
- **Default Behavior:** Both GST toggles enabled by default (maintains existing behavior)
- **Backend Logic:** Checkout and topup endpoints now check GST enablement settings before calculating GST
- **Flexibility:** Admin can disable GST for specific transaction types while keeping it enabled for others

**Changes:**
- `frontend/src/pages/admin/Settings.jsx`: Added two Switch controls under Platform Settings
  - "Apply GST on SAAS Plans" toggle
  - "Apply GST on Wallet Topups" toggle
- `backend/routers/wallet.py`: Wallet topup endpoint checks `gst_enabled_on_wallet_topup` setting
- `backend/routers/operator.py`: Checkout endpoint checks `gst_enabled_on_saas_plans` setting
- Both settings stored in `global_settings.platform` document

**Use Cases:**
- Disable GST for international operators
- Promotional periods without GST
- Regional tax compliance variations
- Testing without tax calculations

---

### V8.22: Critical Security Enhancement - HttpOnly Cookie Authentication

#### 🔒 Security Fix: localStorage to HttpOnly Cookies Migration
- **CRITICAL SECURITY UPGRADE:** Migrated authentication from localStorage to secure httpOnly cookies
- **XSS Protection:** Auth tokens no longer accessible via JavaScript, preventing XSS token theft
- **CSRF Protection:** Implemented SameSite=lax cookie policy
- **Secure Transport:** Cookies marked as secure (HTTPS-only)

**Backend Changes:**
- `backend/routers/auth.py`:
  - `/auth/login` endpoint now sets httpOnly cookie instead of returning token in body
  - `/auth/verify-otp` (registration) endpoint sets httpOnly cookie
  - Added `/auth/logout` endpoint to properly clear cookies
  - Cookie settings: httpOnly, secure, samesite=lax, 24-hour expiry
- `backend/dependencies.py`:
  - `get_current_user()` now reads from cookie first, fallback to Authorization header
  - Maintains backward compatibility during migration period

**Frontend Changes:**
- `frontend/src/App.js`:
  - Removed all `localStorage.getItem("token")` and `localStorage.setItem("token")` calls
  - Removed token state management
  - All axios requests now use `withCredentials: true` to send cookies
  - Login/register flows updated to work with cookies
  - Logout now calls `/auth/logout` endpoint to clear server-side session

**Security Improvements:**
- ✅ Tokens no longer stored in localStorage (XSS-proof)
- ✅ HttpOnly flag prevents JavaScript access to auth tokens
- ✅ Secure flag ensures cookies only sent over HTTPS
- ✅ SameSite=lax provides CSRF protection
- ✅ Server-side session invalidation on logout

**Migration Notes:**
- Existing users will be logged out once (cookies replace localStorage)
- No action required from end users
- Backend maintains compatibility with Authorization header for API clients

---

### V8.21: Wallet Suspension Threshold Adjustment

#### UI Standardization: Date Pickers
- **Standardized date pickers** across the entire application
- Replaced custom PopoverDatePicker (calendar popup) with standard HTML5 `<Input type="date">`
- **Affected locations:**
  - Operator Invoices page: Due date, service start/end dates, payment confirmation date
  - Operator Reports page: Start date and end date filters
  - Now matches the date picker style used in Admin Payment Reports page
- **Benefits:** Consistent UX, better mobile support, native browser date picker
- **Files:** `frontend/src/pages/operator/Invoices.jsx`, `frontend/src/pages/operator/Reports.jsx`

#### Enhancement: Search Bar on Plans Page
- **Added search functionality** to Plans page
- Search by plan name, description, or price
- Real-time filtering as you type
- Shows appropriate empty state for no results
- **File:** `frontend/src/pages/operator/Plans.jsx`

#### Enhancement: Audit Logs Pagination
- **Reduced pagination limit** from 50 to 20 items per page
- Better performance and faster load times
- **File:** `frontend/src/pages/admin/AuditLogs.jsx`

#### Enhancement: Payment Mode on Invoice Receipt
- **Added payment mode** display to public invoice receipts
- Shows in "Payment Details" section for paid invoices
- **Display format:** Capitalizes and formats payment mode (e.g., "Bank Transfer", "Cash", "Own Upi")
- **Visible only when:** Invoice status is "paid" and payment_mode exists
- **File:** `frontend/src/pages/PublicInvoice.jsx`

#### Bug Fix: System Reset Email Service
- **Issue:** System reset OTP emails failed with "No email delivery provider is configured" even when email settings were configured in Admin UI
- **Root Cause:** `request_system_reset_otp` endpoint was using `get_email_service()` (sync) which only reads from environment variables, ignoring database configuration
- **Fix:** Changed to `get_email_service_async()` which properly loads email settings from database (Admin Settings UI)
- **Impact:** System reset OTP, password reset, and all transactional emails now work with database-configured email settings
- **File:** `backend/routers/admin.py` (Line 1738)
- **Note:** Users must configure email settings in Admin → Settings → Email Settings (SMTP or Resend)

#### UI Enhancement: Login Page Logo
- **Desktop view:** Logo now has a white rounded square background (10% larger than logo size)
- Improves visibility of logo against blue gradient background
- Mobile view unchanged
- File: `frontend/src/pages/Login.jsx`

#### Wallet Balance Thresholds Updated
- **Suspension threshold reduced:** ₹100 → ₹50
  - Operators now suspended when wallet balance drops below ₹50 (was ₹100)
  - Auto-unsuspend when balance reaches ₹50 or above
- **Low balance warning threshold reduced:** ₹500 → ₹100
  - Daily cron now sends WhatsApp low-balance warnings when balance < ₹100 (was < ₹500)
- **Files modified:** 
  - `backend/routers/wallet.py` — suspension/unsuspension logic in `deduct_wallet()`, topup handlers, admin credit endpoints
  - `backend/services/cron_service.py` — daily wallet check cron job, warning message text updated

**New Threshold Summary:**
```
₹50   → Suspension threshold (account read-only mode)
₹100  → Low balance warning (WhatsApp notification sent)
```

### V8.20: Welcome Modal, Operator WA Notifications, Invoice Limit Removal

#### 1. Welcome Modal (Admin → Settings → General)
- **Admin-configurable announcement popup** shown to users on first login (or when version is incremented)
- Settings: `welcome_modal_enabled`, `welcome_modal_title`, `welcome_modal_content`, `welcome_modal_show_for` (all/operators/admins), `welcome_modal_version`
- New endpoint: `GET /admin/welcome-modal` — accessible to all authenticated roles
- Frontend: `WelcomeModal.jsx` component added to Admin and Operator dashboards
- Version-tracked per user in localStorage — increment version to force re-show to all users

#### 2. Cron & WhatsApp Analysis — Fixes
- **Removed dead code:** `send_overdue_reminders` + `run_hourly_reminder_check` were defined but never scheduled; removed to avoid confusion
- **Wallet check WA upgraded to template-based**: Previously used `send_text_message` (only works within 24h conversation window); now uses `operator_low_balance_template` if configured, falls back to text only if no template assigned
- **Expiry check WA added**: `run_daily_expiry_check` now sends WA to operator when trial ends or subscription expires using `operator_account_expiry_template`
- **Renewal reminders added**: 7, 3, 1 day before subscription expiry sends WA using `operator_renewal_template`

#### 3. Remove Invoice Generation Wallet Limit
- Removed the ₹50 minimum wallet balance requirement from manual invoice creation (`POST /operator/invoices`)
- Removed the ₹50 minimum wallet balance check from auto-invoice cron (`generate_upcoming_invoices`)
- Wallet deduction (₹10 per invoice) still happens; only the blocking minimum check is removed

#### 4. Operator WhatsApp Notifications (New Template Categories)
- **4 new WA template types** in `WhatsAppTemplates.jsx`: `operator_low_balance`, `operator_account_expiry`, `operator_renewal`, `operator_daily_report`
- **Operator-specific variable options** in template editor: `operator_name`, `balance`, `expiry_date`, `days_to_expiry`, `report_date`, `total_invoices`, `collected_today`, `pending_count`, `overdue_count`
- **4 new template assignment fields** in Admin Settings → WhatsApp tab (under "Operator Notifications" section)
- **New cron job**: `daily_operator_report` (default 09:30 IST) — sends daily billing summary WA to each operator
- **New cron time setting**: `cron_daily_report_time` (configurable in Admin Settings → General → Cron Schedule Times)
- **`_resolve_operator_variables()`** helper function in cron_service.py maps template variable names to operator context data

## 2026-04-17

### V8.19: Code Review & Cleanup
- **Unused files removed:** Deleted `cron_service_restored.py`, `cron_service_utf8.py` (orphaned duplicates), `test_out.txt`, `diff.txt`, `backend_test.py`, three `feature*_summary.md` files, `announcement_whatsapp_template_guide.md` (duplicate), `CLAUDE.md`, `GEMINI.md`
- **server.py:** Removed duplicate `import logging`; updated module docstring to reflect current architecture
- **README, CHANGELOG, agent-handoff:** Updated to V8.19 with all recent features

### V8.18: WhatsApp Template Testing
- **Test button per template:** Flask icon button on every row in the Templates table opens a "Test Template" dialog
- **Test dialog:** Shows template metadata, per-variable editable fields (pre-filled with sensible defaults), optional header image URL and button URL fields, and a result banner (success/failure with WhatsApp message ID)
- **Backend endpoint:** `POST /admin/whatsapp-test-template` — fetches template from DB, auto-fills missing variable slots, calls WhatsApp Cloud API, logs errors, returns human-readable error messages for common failure cases (phone not in allowed list, template name mismatch, etc.)

### V8.17: Invoice & Wallet Rule Hardening
- **Wallet minimum Rs 50:** Invoice creation (manual and cron auto-generate) now blocked when operator wallet balance < ₹50 (was ₹100). Error message updated. Cron service skips operators with insufficient balance before attempting auto-invoice creation.
- **Generate Payment Link visibility:** Button now requires ALL of: `status === "pending"`, payment_gateway add-on active, operator has payment gateway keys configured (`/operator/payment-gateway → configured: true`), AND `accept_payment_gateway === true` in invoice settings. Previously showed for any non-paid invoice with the add-on.

### V8.16: WhatsApp Stats & Message Logging
- **whatsapp_message_logs collection:** Every WhatsApp send (cron reminders, auto-invoice, manual operator sends) is logged with operator_id, template_name, template_category, recipient_phone, status, message_id, wa_id, invoice reference, and trigger type
- **Stats page `/admin/whatsapp-stats`:** Overview cards (Total, Today, This Month, Success Rate), 7-day bar chart, breakdown by category and trigger, paginated message logs table with filters (status, category, date range, search), and WhatsApp error logs section
- **API endpoints:** `GET /admin/whatsapp-stats`, `GET /admin/whatsapp-message-logs` (paginated + filterable), `DELETE /admin/whatsapp-message-logs`
- **"WA Stats" sidebar link** added to admin navigation

### V8.15: Payment Due Reminders Template Category
- **New template category `payment_due_reminder`:** Separate from `payment_reminder` (before/on due date) — intended for overdue invoices only; shown in red badge
- **Cron logic:** `days_diff < 0` → `payment_due_reminder_template`; `days_diff == 0` → `reminder_template`; `days_diff > 0` → `invoice_template` (previously `days_diff <= 0` used the same template)
- **Template assignment UI:** New "Payment Due Reminders (Overdue)" field in admin Settings → Template Assignment
- **Quick Setup preset** added for payment_due_reminder type

### V8.14: Operator Dashboard & UX Fixes
- **Cancelled invoices card:** Added 5th stat card (Cancelled) to operator dashboard alongside Total, Pending, Overdue, Paid
- **Invoice action menu:** "Send via WhatsApp API" relabelled to "Send via WhatsApp API (Rs 0.5)"; added "Send via WhatsApp Web" button (opens wa.me link, no feature flag required)
- **OperatorResponse model:** Made `owner_name` and `status` Optional with safe defaults to prevent `KeyError` / Pydantic validation errors on older operator documents missing these fields

## 2026-04-15

### V8.13: WhatsApp Template Header Support & Media Handling
- **Dynamic Headers:** Added support for Text and Image headers in WhatsApp templates.
- **Media Parameter Support:** The WhatsApp service now correctly handles header parameters for Image-type templates, preventing the "Format mismatch" error.
- **Variable-to-Header Mapping:** Operators can now map variables like `Company Logo` directly to the template header.
- **Absolute Media URLs:** Implemented automatic resolution of relative file paths (e.g., logos) to absolute URLs required by the WhatsApp API.

### V8.12: WhatsApp Template Variable Resolver
- **Dynamic Variable Mapping:** Implemented `resolve_template_variables` to automatically map placeholders like `{{1}}`, `{{2}}` to database fields (Customer Name, Invoice No, etc.).
- **Admin Variable Selection:** Updated the WhatsApp Template management UI to allow selection of variables for body text.

### V8.11: UPI Payment Message Prefill & Invoice Enhancements
- **UPI Transaction Note (`tn`):** Plan name and service tenure (start–end date) are now automatically prefilled as the payment note when a subscriber pays via any UPI app, giving the operator clear transaction context.
- **Plan Description on Invoice:** The public invoice now shows the plan's description as an italicised sub-line below the service tenure in the line items table.
- **Payment Method Selector:** Replaced individual payment-type toggles with an explicit dropdown in Invoice Customization — options are Both, Gateway Only, UPI Only, or None.
- **UPI App Chooser Modal:** Tapping "Pay with UPI" now opens a modal letting the subscriber choose Google Pay, PhonePe, Paytm, BHIM, or any other app, preventing automatic OS hijacking.
- **Gateway Key Enforcement:** Payment gateway is now only enabled when the operator has their own dedicated keys configured; no platform gateway fallback for subscriber payments.

## 2026-04-14

### V8.10: Direct UPI Payments Integration
- **Direct UPI App Payments (Intent Link):** Added the ability for operators to accept direct peer-to-peer UPI payments without a payment gateway.
- **Business Profile Settings:** Added a new field for `UPI ID` in the operator's business profile.
- **Invoice Preferences:** Operators can now independently toggle "Accept Payment via Gateway" and "Accept Payment via UPI Apps".
- **Dynamic Invoice UI:** The public invoice page dynamically displays "Pay Online" and/or "Pay via UPI App" buttons based on operator settings.

### V8.9: Payment Link Generation & UI Enhancements
- **Manual Payment Links:** Operators can now generate manual payment links for individual invoices via the Invoices page.
- **Dynamic Payment Routing:** Integrated operator-specific gateway credentials for manual payment links to ensure correct fund routing.
- **Invoice UI Update:** Added "Generate Payment Link" action button to the Invoices table for faster operator access.

## 2026-04-03

### V8.8: Bulk Subscriber Upload — Multi-Plan Support
- **Multi-Plan CSV Format:** Bulk subscriber upload now supports up to 5 plans per subscriber via `plan_name_1..5`, `billing_date_1..5`, `discount_1..5` columns (one row per subscriber)
- **Route Ordering Fix:** Moved `sample-csv` and `bulk-upload` routes before `{subscriber_id}` parameterized routes to prevent FastAPI matching `sample-csv` as a subscriber ID (was causing 404)
- **CSV Download Fix:** Fixed silent download failure across Subscribers, Plans, Invoices, and Reports pages — anchor element must be appended to DOM before `.click()`

### V8.7: CSV Download Fix
- Fixed bulk upload sample file download (404) — static routes must precede parameterized routes in FastAPI
- Fixed programmatic CSV/file downloads across all pages (anchor not appended to DOM)

### V8.6: Remove WhatsApp Web Service
- **WhatsApp WebJS Removed:** Removed `whatsapp-service` Docker container from `docker-compose.prod.yml` and GitHub Actions build pipeline
- **Deployment Log Capture:** Added backend and MongoDB log dump to CI/CD script on deployment failure for easier debugging
- Deleted `whatsapp-service/` source directory

## 2026-04-02

### V8.4: Decommission WhatsApp & Automation Enhancements
- **WhatsApp WebJS Decommissioned:** Removed WhatsApp Web UI from operator settings and invoice actions
- **Automated Operator Wallets:** Wallet auto-initialized with SaaS plan `monthly_price` when admin creates an operator
- **Consolidated Payment Gateways:** Unified gateway configs; public invoice payments enforce operator-assigned keys exclusively

### V8.3: Production Deployment Hardening
- Removed `container_name` from `docker-compose.prod.yml` to prevent name conflicts during redeployment
- Added `docker-compose down --remove-orphans` before `up` for clean deploys
- Fixed WhatsApp image tag alignment in CI/CD workflow

## 2026-03-25

### V7.15-10: Docker Infrastructure Optimization
- Reduced `.env` from 40+ to 8-10 core variables
- Fixed MongoDB authentication (`authSource=admin` in URI)
- Dual compose files: `docker-compose.yml` (dev) + `docker-compose.prod.yml` (prod)
- Multi-stage backend Dockerfile with `BUILD_ENV` arg (dev vs prod requirements)
- Environment-aware config (`IS_PRODUCTION`, `LOG_LEVEL`, feature flags)

### V7.15-9: Settings Consolidation
- Removed orphaned "Env Tab"; added Security Tab with JWT + backup password fields
- Added `env_generator.py` for `.env` auto-generation from database
- Caddy proxy with security headers

### V7.15-8: Service Refactor
- Migrated JWT, Razorpay, Resend credentials to database-backed storage
- `env_service.py` with database-first priority
- Async factory functions for all services

### Earlier Versions (V7.14–V7.15-7)
- Single-session JWT enforcement
- Invoice bulk upload with sample CSV/XLSX
- Invoice branding, public links, and public payment verification
- Multi-plan subscribers and multi-line invoices
- Global IST cron scheduling (configurable from admin UI)
- Admin impersonation and return flow
- Email OTP registration + SMTP fallback
- Wallet accounting, referral codes, discount codes
- Support tickets, audit logs, automated backups
- SEO metadata, PWA support (manifest + service worker)
- Staff management with account status toggle
- Operator payment gateway delegation
- Dashboard monthly value statistics
- SMTP fallback tolerates servers without AUTH support


### V8.13: WhatsApp Template Header Support & Media Handling
- **Dynamic Headers:** Added support for Text and Image headers in WhatsApp templates.
- **Media Parameter Support:** The WhatsApp service now correctly handles header parameters for Image-type templates, preventing the "Format mismatch" error.
- **Variable-to-Header Mapping:** Operators can now map variables like `Company Logo` directly to the template header.
- **Absolute Media URLs:** Implemented automatic resolution of relative file paths (e.g., logos) to absolute URLs required by the WhatsApp API.

### V8.12: WhatsApp Template Variable Resolver
- **Dynamic Variable Mapping:** Implemented `resolve_template_variables` to automatically map placeholders like `{{1}}`, `{{2}}` to database fields (Customer Name, Invoice No, etc.).
- **Admin Variable Selection:** Updated the WhatsApp Template management UI to allow selection of variables for body text.

### V8.11: UPI Payment Message Prefill & Invoice Enhancements
- **UPI Transaction Note (`tn`):** Plan name and service tenure (start–end date) are now automatically prefilled as the payment note when a subscriber pays via any UPI app, giving the operator clear transaction context.
- **Plan Description on Invoice:** The public invoice now shows the plan's description as an italicised sub-line below the service tenure in the line items table.
- **Payment Method Selector:** Replaced individual payment-type toggles with an explicit dropdown in Invoice Customization — options are Both, Gateway Only, UPI Only, or None.
- **UPI App Chooser Modal:** Tapping "Pay with UPI" now opens a modal letting the subscriber choose Google Pay, PhonePe, Paytm, BHIM, or any other app, preventing automatic OS hijacking.
- **Gateway Key Enforcement:** Payment gateway is now only enabled when the operator has their own dedicated keys configured; no platform gateway fallback for subscriber payments.

## 2026-04-14

### V8.10: Direct UPI Payments Integration
- **Direct UPI App Payments (Intent Link):** Added the ability for operators to accept direct peer-to-peer UPI payments without a payment gateway. 
- **Business Profile Settings:** Added a new field for `UPI ID` in the operator's business profile.
- **Invoice Preferences:** Operators can now independently toggle "Accept Payment via Gateway" and "Accept Payment via UPI Apps".
- **Dynamic Invoice UI:** The public invoice page dynamically displays "Pay Online" and/or "Pay via UPI App" buttons based on operator settings.

### V8.9: Payment Link Generation & UI Enhancements
- **Manual Payment Links:** Operators can now generate manual payment links for individual invoices via the Invoices page.
- **Dynamic Payment Routing:** Integrated operator-specific gateway credentials for manual payment links to ensure correct fund routing.
- **Invoice UI Update:** Added "Generate Payment Link" action button to the Invoices table for faster operator access.

## 2026-04-03

### V8.8: Bulk Subscriber Upload — Multi-Plan Support
- **Multi-Plan CSV Format:** Bulk subscriber upload now supports up to 5 plans per subscriber via `plan_name_1..5`, `billing_date_1..5`, `discount_1..5` columns (one row per subscriber)
- **Route Ordering Fix:** Moved `sample-csv` and `bulk-upload` routes before `{subscriber_id}` parameterized routes to prevent FastAPI matching `sample-csv` as a subscriber ID (was causing 404)
- **CSV Download Fix:** Fixed silent download failure across Subscribers, Plans, Invoices, and Reports pages — anchor element must be appended to DOM before `.click()`

### V8.7: CSV Download Fix
- Fixed bulk upload sample file download (404) — static routes must precede parameterized routes in FastAPI
- Fixed programmatic CSV/file downloads across all pages (anchor not appended to DOM)

### V8.6: Remove WhatsApp Web Service
- **WhatsApp WebJS Removed:** Removed `whatsapp-service` Docker container from `docker-compose.prod.yml` and GitHub Actions build pipeline
- **Deployment Log Capture:** Added backend and MongoDB log dump to CI/CD script on deployment failure for easier debugging
- Deleted `whatsapp-service/` source directory

## 2026-04-02

### V8.4: Decommission WhatsApp & Automation Enhancements
- **WhatsApp WebJS Decommissioned:** Removed WhatsApp Web UI from operator settings and invoice actions
- **Automated Operator Wallets:** Wallet auto-initialized with SaaS plan `monthly_price` when admin creates an operator
- **Consolidated Payment Gateways:** Unified gateway configs; public invoice payments enforce operator-assigned keys exclusively

### V8.3: Production Deployment Hardening
- Removed `container_name` from `docker-compose.prod.yml` to prevent name conflicts during redeployment
- Added `docker-compose down --remove-orphans` before `up` for clean deploys
- Fixed WhatsApp image tag alignment in CI/CD workflow

## 2026-03-25

### V7.15-10: Docker Infrastructure Optimization
- Reduced `.env` from 40+ to 8-10 core variables
- Fixed MongoDB authentication (`authSource=admin` in URI)
- Dual compose files: `docker-compose.yml` (dev) + `docker-compose.prod.yml` (prod)
- Multi-stage backend Dockerfile with `BUILD_ENV` arg (dev vs prod requirements)
- Environment-aware config (`IS_PRODUCTION`, `LOG_LEVEL`, feature flags)

### V7.15-9: Settings Consolidation
- Removed orphaned "Env Tab"; added Security Tab with JWT + backup password fields
- Added `env_generator.py` for `.env` auto-generation from database
- Caddy proxy with security headers

### V7.15-8: Service Refactor
- Migrated JWT, Razorpay, Resend credentials to database-backed storage
- `env_service.py` with database-first priority
- Async factory functions for all services

### Earlier Versions (V7.14–V7.15-7)
- Single-session JWT enforcement
- Invoice bulk upload with sample CSV/XLSX
- Invoice branding, public links, and public payment verification
- Multi-plan subscribers and multi-line invoices
- Global IST cron scheduling (configurable from admin UI)
- Admin impersonation and return flow
- Email OTP registration + SMTP fallback
- Wallet accounting, referral codes, discount codes
- Support tickets, audit logs, automated backups
- SEO metadata, PWA support (manifest + service worker)
- Staff management with account status toggle
- Operator payment gateway delegation
- Dashboard monthly value statistics
- SMTP fallback tolerates servers without AUTH support
