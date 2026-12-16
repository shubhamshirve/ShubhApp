# Pending Tests & Validation

## Recently Verified (V9.54–V9.75+)

- [x] `test_dashboard_monthly_estimates.py` & all 11 prior offline suites — **62 offline unit tests passed** (covering operator dashboard next 3-month `monthly_estimates` projection, GST/discount/expiry auto-invoice rules, suspended-subscriber exclusion, UI `showRevenue` default-hidden masking & `Show Value` toggle, `monthly-estimates-section` cards, and `SEC-01`/`SEC-02` remaining unchecked in `memory/PENDING_TASKS.md`; plus `py_compile` & `@babel/parser` JSX verification)
- [x] `test_sec03_arch01_arch02.py` & all 10 other offline suites — **60 offline unit tests passed** (covering `reports_audit_whatsapp.py` `_op.WHATSAPP_SEND_COST` fix in `/api/operator/send-notification`, full AST undefined-global check across all 15 split backend sub-modules, plus `py_compile`)

- [x] `test_overdue_plan_restart_and_responsive.py` & all 10 prior offline suites — **59 offline unit tests passed** (covering overdue mark-paid optional plan start/end date restart with subscriber sync, app-wide responsive shell/tabs/dialog/toolbar overflow guards, AI token/context optimization rules & ignore exclusions, `py_compile`, and `@babel/parser` JSX syntax verification across all 12 modified `.jsx` files)
- [x] `test_multi_gateway_and_admin_stats.py` & all 9 prior offline suites — **56 offline unit tests passed** (covering Admin `WhatsAppStats.jsx` 7-day & By Category card removal, multi-gateway enablement & `Enable All Gateways` settings, per-operator multi-gateway storage + toggle endpoint, operator `preferred_payment_gateway` selection + per-link override across `Invoices.jsx` / `Settings.jsx` / `public.py`, plus `@babel/parser` JSX syntax verification across all 7 modified `.jsx` files)
- [x] `test_daily_report_sec12_sec13.py` & all 8 prior offline suites — **54 offline unit tests passed** (including partial & multi-installment payments in `run_daily_operator_report()`, `SEC-12` 30-minute impersonation JWT/cookie TTL enforcement + active admin validation, and `SEC-13` non-root `appuser` backend Dockerfile & `init-env.sh` backup volume ownership)
- [x] `test_sec03_arch01_arch02.py`, `test_perf_01_02_03.py`, `test_flows_05_06.py`, `test_sec06_sec07_and_subscriber_features.py`, `test_flows_02_03_04.py`, `test_security_sec04_sec08_sec10.py`, `test_overdue_pagination_sorting.py`, `test_invoice_totals_and_cancel.py` — 51 offline unit tests passed (including `SEC-03` automatic `/api/seed` route removal on startup / out-of-band admin / post-seed, `ARCH-01` `db.background_jobs` persistence across restarts while preserving sync callers & avoiding `"pending"`, and `ARCH-02` modularized routers & components with verified `@babel/parser` JSX syntax across all 15 split/edited `.jsx` files and `py_compile` across all modified/split `.py` modules)

- [x] `test_perf_01_02_03.py`, `test_flows_05_06.py`, `test_sec06_sec07_and_subscriber_features.py`, `test_flows_02_03_04.py`, `test_security_sec04_sec08_sec10.py`, `test_overdue_pagination_sorting.py`, `test_invoice_totals_and_cancel.py` — 44 offline unit tests passed (including `PERF-01` removal of focus/60s polling + cached features + 401 handler, `PERF-02` single batch `$in` operator lookup in `admin_list_tickets`, and `PERF-03` compound & 90-day TTL indexes + datetime backup/restore roundtrip)
- [x] `test_flows_05_06.py`, `test_sec06_sec07_and_subscriber_features.py`, `test_flows_02_03_04.py`, `test_security_sec04_sec08_sec10.py`, `test_overdue_pagination_sorting.py`, `test_invoice_totals_and_cancel.py` — 41 offline unit tests passed (including `FLOW-05` complete tenant delete & system reset cleanup, `FLOW-06` staff blocked on subscription/checkout endpoints while read-only operators retain full Support ticket access)
- [x] `test_sec06_sec07_and_subscriber_features.py`, `test_flows_02_03_04.py`, `test_security_sec04_sec08_sec10.py`, `test_overdue_pagination_sorting.py`, `test_invoice_totals_and_cancel.py` — 38 offline unit tests passed (including `SEC-06` size/rate/docs guards, `SEC-07` strong secret validation & unified `get_backup_password()`, suspended subscriber `(Suspended)` search status, and suspended subscriber archival to `deleted_subscribers` + `/subscribers/deleted`)
- [x] `test_flows_02_03_04.py`, `test_security_sec04_sec08_sec10.py`, `test_overdue_pagination_sorting.py`, `test_invoice_totals_and_cancel.py` — 35 offline unit tests passed (including paid invoice cancellation & full payment/plan/consolidation revert, `FLOW-02` WebJS & dead gateway stub removal, `FLOW-03` `whatsapp_web_templates` backup + post-restore index rebuild, and `FLOW-04` >1,000 subscriber/operator cron cursor streaming)
- [x] `test_security_sec04_sec08_sec10.py` & `test_overdue_pagination_sorting.py` & `test_invoice_totals_and_cancel.py` — 31 offline unit tests passed (including `SEC-04` `/api/auth/register` returning `410` + hidden schema, `SEC-08` concurrent atomic `$inc` wallet credits/deductions + overdraft guard + idempotent `verify_topup_payment` race protection, and `SEC-10` `SanitizedModel` support payload validation preserving `400` responses)
- [x] `test_overdue_pagination_sorting.py` & `test_invoice_totals_and_cancel.py` — 27 offline unit tests passed (IST due-date check, `sync_overdue_invoices`, `run_daily_overdue_check`, 15/page limits and amount sorting, operator audit log coercion + admin/operator audit log filtering, dashboard `total_pending_value` / `total_value_pending_this_month`, overdue invoice editing, background-thread cron triggers/announcements/backups/WhatsApp sends, off-main-thread PDF rendering, tenure-scoped subscriber plan discounts, `partial_payment_template` persistence, 3-month WhatsApp log retention cleanup, background vs manual WhatsApp stats refresh, `Remind All` cost preview/wallet deduction + status selection filtering, 3-month audit log cleanup, Cashfree gateway integration across wallet/public/links/webhooks, optional subscriber `cable_hardware_id` / `internet_hardware_id`, and `whatsapp-web-templates` API persistence preserving emojis)
- [x] `py_compile` passed across all modified backend Python modules (`models.py`, `database.py`, `background_runner.py`, `cashfree_service.py`, `payment_gateway_service.py`, `invoice_helpers.py`, `cron_service.py`, `job_queue_service.py`, `admin.py`, `wallet.py`, `operator.py`, `backup.py`, `public.py`, `webhooks.py`, `server.py`)
- [x] `@babel/parser` JS/JSX syntax verification passed across all modified frontend files (`whatsappWeb.js`, `WhatsAppWebTemplatesEditor.jsx`, `cashfree.js`, `paymentCheckout.js`, `ListControls.jsx`, `Plans.jsx`, `SaaSPlans.jsx`, `PublicInvoice.jsx`, `Wallet.jsx`, `Subscription.jsx`, `WhatsAppStats.jsx` admin & operator, `Subscribers.jsx`, `AuditLogs.jsx` admin & operator, `Backup.jsx`, `Settings.jsx`, `Invoices.jsx`, `Announcements.jsx`) + Node ESM emoji URL roundtrip check (`npm run build` requires installing `xlsx` via `npm install` in frontend environment)

## Recently Verified (V8.6–V8.8)

- [x] WhatsApp service removed from docker-compose and CI/CD — confirmed not starting
- [x] CSV sample download works (Subscribers, Plans, Invoices, Reports) — anchor DOM fix
- [x] Bulk subscriber upload with multiple plans (up to 5) — new CSV format
- [x] Route ordering fix — `sample-csv` no longer returns 404
- [x] Local docker-compose up — all containers healthy (backend, frontend, mongodb, caddy)
- [x] MongoDB auth error diagnosed — SCRAM storedKey mismatch on production (resolved with volume reset)

## Outstanding Validations

### Production Environment
- [ ] Verify `vps-restart.sh --install` and cold-reboot auto-start + latest image pull on Linux VPS
- [ ] Social preview / Open Graph tags render correctly on production HTTPS
- [ ] PWA install prompt appears on production (manifest + service worker)
- [ ] SMTP test mail delivers in live environment
- [ ] SMTP fallback triggers when Resend fails
- [ ] Scheduler jobs persist and fire after server restart
- [ ] Payment gateway delegation — operator key used on public payment page
- [ ] Browser cache clear works from admin and operator settings

### Feature Regression
- [ ] Admin impersonation and return flow
- [ ] Single-session enforcement across devices (new login invalidates old token)
- [ ] Bulk subscriber upload: duplicate phone skipped, limit check enforced
- [ ] Bulk invoice upload: correct subscriber + plan lookup
- [ ] Wallet auto-initialization on operator creation by admin
- [ ] Referral code auto-generation for new operators
- [ ] Backup list refresh after auto-backup cron completes
- [ ] Cron schedule changes take effect immediately (live reschedule)
