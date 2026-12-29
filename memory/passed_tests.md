# Passed Tests Log — E-Bill Platform

> **Rule:** Whenever tests pass cleanly, remove the passed test file/code from the repository (`backend/tests/`) and log each passed suite below with the **Date** (`YYYY-MM-DD`) and a **Short Description**. Live/E2E integration scripts that have not been run/passed remain in `backend/tests/` (see `memory/PENDING_TESTS.md`).

## 2026-12-29

| Date | Test Suite / Check | Tests | Short Description |
|------|-------------------|------:|-------------------|
| 2026-12-29 | `test_billing_cycle_dates.py` | 2 | Verified renewal auto-invoice tenure starts the day after previous `plan_expiry_date` (`2026-01-10`–`2026-02-09` -> `2026-02-10`–`2026-03-09` -> `2026-03-10`–`2026-04-09`), cancel revert restores prior cycle cleanly, and monthly estimates projection preserves billing anchor day without 1-day backward drift; plus `compileall` and `@babel/parser` checks. |

## 2026-12-28

| Date | Test Suite / Check | Tests | Short Description |
|------|-------------------|------:|-------------------|
| 2026-12-28 | `test_staff_rbac_and_demo.py` | 2 | Verified strict staff `view_*` vs `manage_*` RBAC across operator & wallet endpoints, sanitized staff dashboard (`total_revenue`, monthly snapshots, estimates, trial/plan limits, and salaries hidden), payment gateway key redaction, `demo@demo.in` / `Demo1234` seeding (`create_demo_account.py`), dual-login without session kickout, `is_demo` responses, and `403 "Edits not possible in Demo Account"` blocking across all write routes without mutating DB; plus `compileall` and `@babel/parser` checks across modified files. |

## 2026-12-27

| Date | Test Suite / Check | Tests | Short Description |
|------|-------------------|------:|-------------------|
| 2026-12-27 | `test_ledger_and_invoice_plan_confirm.py` | 3 | Verified `sync_subscriber_plan` confirmation flag in `update_invoice`, ledger `total_invoiced` excluding `consolidated` & `cancelled` invoices so `Total Invoiced == Total Paid + Pending + Overdue`, `SubscriberLedgerPage.jsx` `<OperatorLayout>` + `<Tabs>` + `.kpi-card` UI alignment, plus `py_compile` & `@babel/parser` across all 3 `.jsx` files. |

## 2026-12-17

| Date | Test Suite / Check | Tests | Short Description |
|------|-------------------|------:|-------------------|
| 2026-12-17 | `test_announcement_template.py` | 2 | Verified modernized offline announcement WhatsApp template variable resolution (`announcement_title`, `announcement_text`, `operator_*`, `customer_name`) and template settings lookup. |
| 2026-12-17 | `test_daily_report_sec12_sec13.py` | 3 | Verified daily operator WhatsApp report includes partial & multi-installment collections, `SEC-12` 30-min impersonation token/cookie TTL, and `SEC-13` non-root backend Dockerfile/init-env config. |
| 2026-12-17 | `test_dashboard_monthly_estimates.py` | 3 | Verified daily `00:15 IST` `run_daily_monthly_estimates` cache population, cache-hit dashboard reads (`monthly_estimates`), GST/discount/expiry projection rules, hidden revenue toggle, yesterday-night UI notice, and `SEC-01`/`SEC-02` remaining open. |
| 2026-12-17 | `test_flows_02_03_04.py` | 3 | Verified `FLOW-02` WebJS/stub cleanup, `FLOW-03` `whatsapp_web_templates` backup & index rebuild on restore, and `FLOW-04` >1,000-record cursor streaming in cron jobs. |
| 2026-12-17 | `test_flows_05_06.py` | 3 | Verified `FLOW-05` complete tenant purge / system reset cleanup and `FLOW-06` RBAC alignment allowing read-only operators to keep Support access. |
| 2026-12-17 | `test_invoice_plan_sync.py` | 6 | Verified modernized offline `_sync_subscriber_plans_from_invoice` adding plans, extending expiry forward, skipping earlier/custom line items, multi-item sync, and `_to_ymd` date coercion. |
| 2026-12-17 | `test_invoice_totals_and_cancel.py` | 3 | Verified dashboard/payments partial collection parity (`get_invoice_collected_amount`) and cancelling paid invoices (reverting payment, plan expiry/additions, and consolidations). |
| 2026-12-17 | `test_multi_gateway_and_admin_stats.py` | 2 | Verified Admin `WhatsAppStats.jsx` card cleanup, multi-gateway enablement (`Enable All Gateways`), per-operator multi-gateway toggle, and operator invoice gateway selection. |
| 2026-12-17 | `test_overdue_pagination_sorting.py` | 25 | Verified IST due-date overdue sync/cron, 15/page pagination & amount/plan sorting, pending/overdue dashboard totals, audit log filters & retention, WA stats cache refresh, Remind All cost/status filtering, Cashfree integration, subscriber hardware IDs, and WhatsApp Web emoji/template fixes. |
| 2026-12-17 | `test_overdue_plan_restart_and_responsive.py` | 3 | Verified optional plan start/end date restart when marking overdue invoices paid, responsive layout/dialog/tab overflow guards, and AI token optimization rules. |
| 2026-12-17 | `test_perf_01_02_03.py` | 3 | Verified `PERF-01` polling removal & feature caching, `PERF-02` single-batch `$in` operator lookup in support tickets, and `PERF-03` compound/TTL MongoDB indexes & backup datetime roundtrip. |
| 2026-12-17 | `test_sec03_arch01_arch02.py` | 8 | Verified `SEC-03` automatic `/api/seed` route removal, `ARCH-01` persistent `background_jobs` history, `ARCH-02` modularized routers/UI, `WHATSAPP_SEND_COST` fix, and AST undefined-global check across all 15 router modules. |
| 2026-12-17 | `test_sec06_sec07_and_subscriber_features.py` | 3 | Verified `SEC-06` size/rate/docs guards, `SEC-07` secret strength & `get_backup_password()`, `(Suspended)` search labels, and suspended-subscriber deletion archiving (`deleted_subscribers`). |
| 2026-12-17 | `test_security_sec04_sec08_sec10.py` | 4 | Verified `SEC-04` `/api/auth/register` `410 Gone`, `SEC-08` concurrent atomic `$inc` wallet operations & idempotent topups, and `SEC-10` `SanitizedModel` support payload validation. |
| 2026-12-17 | `test_wallet_deduction.py` | 1 | Verified modernized offline atomic `credit_wallet`, `deduct_wallet` (`$inc`), `wallet_transactions` audit entry, `<₹50` low-balance suspension flag, and HTTP `400` overdraft protection. |
| 2026-12-17 | `test_whatsapp_headers.py` | 1 | Verified modernized offline `company_logo` header variable resolution, `_ensure_absolute_url`, and empty-logo fallback handling. |
| 2026-12-17 | `test_whatsapp_variable_resolver.py` | 17 | Verified modernized offline `resolve_template_variables(db, ...)` for customer, invoice, amount/zero-amount, due date, days overdue, single/multi plan names & tenures, payment link, and passthrough variables. |
| 2026-12-17 | `py_compile` & `@babel/parser` checks | — | Verified `82 / 82` backend `.py` files compile cleanly and `84 / 84` frontend `.js`/`.jsx` files parse without syntax errors. |
| 2026-12-17 | `Payments.jsx` JSX & layout parity check | 1 | Verified `Payments.jsx` parses cleanly via `@babel/parser` and matches shared Operator UI layout (`OperatorLayout title="Payments"`, `space-y-6 animate-fade-in`, `kpi-card card-hover`, `overflow-x-auto`, `PaginationControls`). |
| 2026-12-17 | `test_feat08_expenses_profits.py` | 3 | Verified `FEAT-08` `manage_expenses` RBAC (staff blocked from viewing/adding salaries, deleting, and Profit & Loss), idempotent monthly auto-salary sync + `is_manual_override=True` preservation, tenure-scaled plan `buying_cost` invoice line-item snapshot, Dashboard monthly `$group` expense cards, dual Collected & Billed Profit & Loss excl. GST, plus `AST_CHECK_OK` (12 modules), `py_compile` (67 files), and `@babel/parser` (85 JS/JSX files). |
| 2026-12-17 | `test_buying_cost_privacy.py` | 1 | Verified `buying_cost` removed from `Plans.jsx` table list, hidden from staff UI dialog, stripped from staff API responses (`plans`, `invoices`, `reports/invoices`, subscriber ledger) and `public.py`, while preserved on DB updates when staff edits a plan; plus `py_compile` & `@babel/parser`. |

**Total Offline Unit Tests Passed & Archived on 2026-12-17:** **90 / 90** (`6` deprecation/key-length warnings, `0` failures).
