# E-Bill Platform — Roadmap

## Completed (as of V9.94)

- [x] Simplified the Operator Dashboard **Invoice Revenue (Collected)** toggle button to an icon-only `Eye`/`EyeOff` control and removed the trailing Rupee badge (`Dashboard.jsx`) (`V9.94`)

- [x] Applied custom spreadsheet UI color palette (`#0a4d7a` primary default, `#0d65a0` hover, `#073554` pressed, `#e6f0f7` subtle tint, `#f8fafc`/`#ffffff`/`#e2e8f0` surfaces, `#0f172a`/`#475569` typography) across `index.css`, `button.jsx`, `ThemeContext.jsx`, `Layout.jsx`, Auth, Public Invoice, and Operator/Admin views (`V9.93`)

- [x] Reverted `V9.91` (`#2563EB` primary theme changes, `b3763a5`) back to `V9.90` Swiss & High-Contrast styling (`V9.92`)

- [x] Completed UI/UX Polish Phase 3 & Phase 4 across Operator pages (`Dashboard`, `Payments`, `Expenses`, `Reports`, `Subscribers`, `Staff`, `Support`, `Wallet`, `Subscription`, `Announcements`, `AuditLogs`, `WhatsAppStats`, `Settings`, `invoices/*`) and Admin pages/components (`Dashboard`, `Operators`, `SaaSPlans`, `Support`, `Reports`, `AuditLogs`, `ErrorLogs`, `WhatsAppStats`, `WhatsAppTemplates`, `LandingPage`, `EmailTab`, `GeneralTab`, `WelcomeModal`) aligned with `design_guidelines.json` (`V9.90`)

- [x] Applied UI/UX Polish Phase 1 & Phase 2 (`index.css`, `Layout.jsx`, `Login.jsx`, `Register.jsx`, `PublicInvoice.jsx`, `ForgotPassword.jsx`) aligned with `design_guidelines.json` Swiss & High-Contrast palette, `AppBanners` extraction, `tabular-nums`, `:focus-visible`, and `aria-label` improvements (`V9.89`)

- [x] Displayed `subscriber_name` alongside mobile number (`recipient_phone`) in Admin and Operator `WhatsAppStats.jsx` message logs & detail modals, backed by batched `enrich_whatsapp_log_subscriber_names()` (`whatsapp_service.py`), `subscriber_name` search filtering, and `subscriber_id`/`subscriber_name` logging across manual/remind-all/cron sends (`V9.88`)

- [x] Fixed Edit Subscriber modal existing value loading (`Subscribers.jsx`: `isEdit` mode avoiding fake `todayStr()` start dates, stable `_rowKey` across fresh fetch, date/validity normalization, `plan_name` & `VALIDITY_OPTIONS` fallbacks), unbounded `get_operator_plans` (`plans.py`), and explicit `plan_expiry_date` preservation in `update_subscriber` (`subscribers.py`) (`V9.87`)

- [x] Fixed off-by-one renewal billing tenure calculation (`plan_expiry_date + 1 day`) across auto-invoice generation (`cron_service.py`), monthly estimates projection (`monthly_estimates_service.py`), legacy cancel-revert fallback (`invoice_helpers.py`), and frontend month-clamped invoice/subscriber date helpers (`Invoices.jsx`, `Subscribers.jsx`) (`V9.86`)

- [x] Normalized VPS deploy folder from legacy `/root/ShubhApp` (`'ShubhApp  '`) to `/root/ebill` across `.github/workflows/docker-build-push.yml`, `.github/workflows/deploy.yml`, `vps-restart.sh`, and docs, with automatic container stop, backup preservation, and stale folder cleanup (`V9.85`)

- [x] Strict Staff RBAC & Read-Only Demo Account (`demo@demo.in` / `Demo1234`): enforced `view_*`/`manage_*` and `require_operator_no_staff` across backend endpoints, `ProtectedRoute`, `OperatorSidebar`, and Operator pages; sanitized staff dashboard (`Dashboard.jsx`, `announcements_dashboard.py`); added `is_demo` write-blocker (`403 "Edits not possible in Demo Account"`), cron exclusion, UI banner, and idempotent `backend/scripts/create_demo_account.py` seeder with simulated sample data (`V9.84`)

- [x] Invoice subscriber base-plan confirmation dialog when changing plans (`sync_subscriber_plan` in `models.py`/`invoices_payments.py`, `Invoices.jsx`, `InvoiceActionDialogs.jsx`), `SubscriberLedgerPage.jsx` `<OperatorLayout>` UI alignment, and ledger `total_invoiced` excluding `consolidated` & `cancelled` invoices (`subscribers.py`)

- [x] Removed `buying_cost` display from Plan list (`Plans.jsx`) and redacted `buying_cost` from all Staff & Public plan/invoice APIs (`plans.py`, `invoices_payments.py`, `subscribers.py`, `reports_audit_whatsapp.py`, `public.py`); added `INFRA-01` (Private GitHub Repo deployment update) to `memory/PENDING_TASKS.md`

- [x] **FEAT-08**: Operator & Staff Expenses (`daily_expense`, `material_cost`, `salary` behind `manage_expenses` permission with staff blocked from salaries/deletes/P&L), Staff Salary auto monthly accrual (`expense_service.py` + `00:20 IST` cron), Plan optional `buying_cost` with line-item snapshots, Dashboard `$group` expense cards, and Profit & Loss Reports showing both Collected & Billed revenue excl. GST (`Expenses.jsx`, `Reports.jsx`)

- [x] Documented and finalized **FEAT-08** Expenses, Auto Monthly Staff Salaries, Plan Buying Cost & Profit/Loss Reports specification in `memory/PENDING_TASKS.md`

- [x] Fixed GitHub Actions Docker Hub `429 Too Many Requests` during `setup-buildx-action` by authenticating before Buildx setup + 3-attempt BuildKit pre-pull retry (`.github/workflows/docker-build-push.yml`)

- [x] Operator Payments UI consistency alignment (`Payments.jsx` matching sibling header bar, `kpi-card`, spacing, and table styles) and weekly-only `PENDING_TASKS.md` reminder workflow (`AGENTS.md`, `.cursorrules`, `.windsurfrules`, `memory/PENDING_TASKS.md`, `memory/agent-handoff.md`)

- [x] Daily `00:15 IST` cached Operator Monthly Estimates (`monthly_estimates_service.py`, `cron_service.py`, `operator_monthly_estimates_cache`, `"based on active users till yesterday night"` notice in `Dashboard.jsx`), modernized offline pytest suites (**90/90** passing), and automated `memory/passed_tests.md` cleanup workflow (`AGENTS.md`, `.cursorrules`, `.windsurfrules`)

- [x] Operator Dashboard **Monthly Estimates** section projecting next 3 calendar months of upcoming auto-generated invoice value (`_compute_monthly_estimates` in `announcements_dashboard.py`) and default-hidden **Invoice Revenue (Collected)** with right-side **Show Value** toggle (`Dashboard.jsx`)

- [x] Fixed `WHATSAPP_SEND_COST` f-string reference in `/api/operator/send-notification` (`reports_audit_whatsapp.py`) and added full AST undefined-global validation across all 15 split router sub-modules (`test_sec03_arch01_arch02.py`)

- [x] Full-app responsive overflow fixes (`Layout.jsx`, `tabs.jsx`, `dialog.jsx`, `card.jsx`, toolbars & tables), optional plan start/end date restart when marking overdue invoices paid (`Invoices.jsx`, `invoices_payments.py`), and AI token/context optimization (`.claudeignore`, `.cursorignore`, `AGENTS.md`, `.cursorrules`, `.windsurfrules`)

- [x] Admin WhatsApp stats simplified (removed 7-day activity & By Category cards in `admin/WhatsAppStats.jsx`), multi-gateway enablement (`enabled_payment_gateways`, per-operator multi-gateway keys & toggle), and operator payment gateway selector for invoice payments (`operator/Settings.jsx`, `Invoices.jsx`, `public.py`)

- [x] Daily operator WhatsApp report `collected_today` includes partial payments (`payments_received` + multi-installment + legacy `amount_paid`) alongside fully paid invoices (`cron_service.py`)
- [x] Security hardening (`SEC-12`, `SEC-13`): capped admin impersonation JWT & cookie lifetime to 30 minutes (`utils.py`, `dependencies.py`, `operators.py`) and configured non-root `appuser` (`10001:10001`) in `backend/Dockerfile` & `docker/init-env.sh`

- [x] Auto-remove `POST /api/seed` once any non-deleted admin exists (`SEC-03` in `server.py`), persist background thread run history to `db.background_jobs` (`ARCH-01`), and modularize `operator.py`, `admin.py`, `Settings.jsx`, and `Invoices.jsx` (`ARCH-02`)
- [x] Tenant purge & reset cleanup (`FLOW-05`), route RBAC alignment with preserved read-only Support access & clean async logout (`FLOW-06`), `PERF-01`/`PERF-02`/`PERF-03` polling removal, batched `$in` lookups, and compound + 90-day TTL MongoDB indexes
- [x] Suspended-only subscriber deletion archiving into per-operator `deleted_subscribers`, **Deleted Users** list view beside **Bulk Upload** (`Subscribers.jsx`), and `(Suspended)` label in invoice creation subscriber selector (`Invoices.jsx`)
- [x] Security hardening (`SEC-06`, `SEC-07`): enforced `API_DOCS_ENABLED`, request size caps (`MAX_JSON_SIZE`/`MAX_UPLOAD_SIZE`), and sliding-window rate limiting in `server.py`; removed weak hardcoded fallback secrets & unified `get_backup_password()`
- [x] Cancel already-`paid` invoices with full payment snapshot & reset, subscriber plan expiry/addition revert, and un-consolidation (`operator.py`, `Invoices.jsx`)
- [x] Technical flow fixes (`FLOW-02`, `FLOW-03`, `FLOW-04`): removed dead gateway stub & zombie WebJS routes/UI polling, added `whatsapp_web_templates` to backups + `ensure_indexes()` rebuild after restore, and switched all cron batch queries to unbounded cursor streaming (`_stream_cursor`)
- [x] Security hardening (`SEC-04`, `SEC-08`, `SEC-10`): disabled OTP-bypass `/api/auth/register` (`410 Gone`), atomic `$inc` wallet operations & idempotent top-up claiming, and `SanitizedModel` schemas on support endpoints
- [x] Added [memory/PENDING_TASKS.md](PENDING_TASKS.md) codebase audit, Code Map & mandatory pre-push review workflow (`AGENTS.md`, `.cursorrules`, `.windsurfrules`)
- [x] Simplified Operator Invoices UI (`Invoices.jsx`): removed Flat / By Subscriber view switcher (Flat table default) and removed inline **WA Templates** button (managed via Settings → WhatsApp Web)
- [x] Fixed UTF-8 emoji corruption (``) in "Send via WhatsApp Web" (`whatsappWeb.js`: direct `web.whatsapp.com/send` / `api.whatsapp.com/send`) + editable per-operator WhatsApp Web templates (`Settings.jsx`, `WhatsAppWebTemplatesEditor.jsx`)
- [x] Cashfree Payment Gateway integration (`cashfree_service.py`, `payment_gateway_service.py`, `paymentCheckout.js`, `/webhooks/cashfree`) across SaaS checkout, wallet topups, payment links, and public invoices
- [x] Optional Subscriber hardware IDs (`cable_hardware_id`, `internet_hardware_id`, default `null`) across models, API, bulk CSV, and `Subscribers.jsx`
- [x] Sorting controls on Operator Plans (`Plans.jsx`: all columns + synced Sort selector) & Admin SaaS Plans (`SaaSPlans.jsx`: Name, Monthly Price, Per Invoice Price) with natural string ordering (`ListControls.jsx`)
- [x] **Remind All** status filter (`pending`, `partial`, `overdue` selection) with live count/cost preview and background dispatch (`Invoices.jsx`)
- [x] Removed `Migrate to Expiry Billing` button from Subscribers page (`Subscribers.jsx`)
- [x] Auto-delete Audit Logs older than 3 months (`cleanup_old_audit_logs()` + daily cron) with retention banner on Admin & Operator Audit Logs pages
- [x] Auto-delete WhatsApp message logs older than 3 months (`cleanup_old_whatsapp_logs()` + daily cron) with Stats page retention notice
- [x] Background WhatsApp stats cache refresh (`?background_only=true`) with manual **Refresh** UI updates (`WhatsAppStats.jsx` Admin & Operator)
- [x] Operator Invoices **Remind All** button (replacing `Bulk Upload`) with wallet cost preview (`₹0.50`/msg) & background reminder/deduction dispatch
- [x] WhatsApp Stats 7-day daily activity cards replacing bar charts (`WhatsAppStats.jsx` Admin & Operator)
- [x] Edit Subscriber modal stable `_rowKey` plan row deletion & placeholder fixes (`Subscribers.jsx`)
- [x] Tenure-scoped subscriber plan discounts (`discount_validity` + `get_applicable_plan_discount()`)
- [x] WhatsApp `partial_payment_template` persistence across `/admin/whatsapp-template-settings`

- [x] Operator & Admin Audit Logs filtering (`search`, `action`, `role`, `module`, `date_from`, `date_to`) with unified 15/page pagination

- [x] Editable overdue invoices (`pending` & `overdue` edit support with automatic due-date status recalculation)
- [x] Background daemon-thread execution (`background_runner.py`) for scheduled & manual cron jobs, announcements, backups/restore/purge, PDF generation, and invoice/payment WhatsApp sends

- [x] Dashboard pending value (`Total Pending Value` & `Pending This Month`) includes `pending`, `overdue`, and unpaid `partial` invoice balances

- [x] VPS reboot auto-start & latest Docker image loader (`vps-restart.sh` with `systemd`/`@reboot` installer)

- [x] Unified 15-per-page pagination across all admin and operator lists & grids (`ListControls.jsx` + backend defaults)
- [x] Amount column sorting across all financial/amount lists (client-side & server-side)
- [x] Automatic `pending` → `overdue` invoice status transition on due date expiry (cron + startup + real-time sync)
- [x] Multi-tenant auth (admin / operator / staff) with single-session JWT
- [x] Email OTP registration and password recovery
- [x] Multi-plan subscribers (up to 5 plans per subscriber)
- [x] Multi-line invoices with branding and public links
- [x] Bulk upload: subscribers (multi-plan), plans, invoices
- [x] Wallet management with GST-exclusive crediting
- [x] Razorpay payment gateway per operator
- [x] Admin impersonation and return flow
- [x] Scheduled jobs (IST, admin-configurable): backup, expiry, invoices, reminders, wallet check
- [x] Support tickets, audit logs, automated backups
- [x] Maintenance mode, cache management
- [x] Referral codes, discount codes
- [x] Installable PWA
- [x] Staff management with restricted permissions
- [x] Docker CI/CD (GitHub Actions → Docker Hub → production)
- [x] WhatsApp WebJS decommissioned (V8.6)

---

## Planned

> **Security, Flow & Technical Debt Backlog:** See [`memory/PENDING_TASKS.md`](PENDING_TASKS.md) for the complete prioritized audit (`SEC-*`, `FLOW-*`, `PERF-*`, `ARCH-*`, `FEAT-*`) and the fast navigation Code Map. Always review `memory/PENDING_TASKS.md` and ask the user whether to fix any open item before pushing to Git.

### P1 — High Priority
- [ ] **Payment Receipts** — Generate and deliver payment confirmation receipts to subscribers
- [ ] **Email Announcements** — Bulk email delivery to subscriber segments

### P2 — Medium Priority
- [ ] **GST Reconciliation** — Tax reporting and reconciliation exports
- [ ] **Advanced Analytics** — Richer dashboards, churn analysis, revenue trends
- [ ] **Import/Export Polish** — Better error reporting in bulk uploads, download results

### P3 — Deferred
- [ ] **WhatsApp Business API** — Template-based notifications (infrastructure exists in `whatsapp_service.py`)
- [ ] **Payment Receipt PDF** — Branded PDF receipts on payment confirmation
