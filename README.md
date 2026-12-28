# E-Bill — Multi-Tenant ISP & Cable Billing Platform

**Version:** V9.84 (Latest Stable: V9.67) | **Branch:** `live` → auto-deploys to production

## Stack

| Layer | Tech |
|-------|------|
| Frontend | React + Tailwind + shadcn/ui |
| Backend | FastAPI + Motor + MongoDB |
| Reverse Proxy | Caddy (auto HTTPS) |
| Infra | Docker Compose (dev + prod) |
| CI/CD | GitHub Actions → Docker Hub → SSH deploy |

## CI/CD Flow

```
git push origin live
  → GitHub Actions builds backend + frontend images
  → Pushes to Docker Hub
  → SSHs into /root/ShubhApp on production server
  → docker-compose pull + up -d
```

## Roles

| Role | Capabilities |
|------|-------------|
| Admin | Operators, SaaS plans, wallets, gateways, reports, impersonation, WA stats |
| Operator | Subscribers, plans, invoices, staff, settings, subscription |
| Staff | Role-scoped operator modules enforced per granted `view_*` / `manage_*` / `manage_expenses` / `view_reports` permissions (no financial/salary/settings/delete access) |
| Demo (`demo@demo.in`) | Read-only sample operator (`Demo1234`, seeded via `backend/scripts/create_demo_account.py`): simulated dataset, zero external WA/gateway calls, all edit calls blocked with `"Edits not possible in Demo Account"` |

## Key Features

### Billing & Invoicing
- Multi-plan subscribers — up to 5 plans per subscriber (with optional `cable_hardware_id` and `internet_hardware_id` fields, defaulting to `null`)
- Multi-line invoices with operator branding, overdue invoice editing, and public payment links
- Automatic `pending` → `overdue` invoice status transition when IST due date passes (cron + real-time sync)
- Dashboard `Total Pending Value` and `Pending This Month` include `pending`, `overdue`, and remaining unpaid balances of `partial` invoices
- Unified 15-per-page pagination across all admin/operator lists and sorting on amount columns and plans lists (Operator Plans & Admin SaaS Plans)
- Payments tab (`/operator/payments`) with search, amount sorting, XLSX/CSV export, and printable report
- Consistent `dd/mm/yyyy` date formatting across admin and operator dashboards
- Bulk upload: subscribers (multi-plan CSV), plans (invoice bulk-remind available via **Remind All**)
- **Remind All** on Operator Invoices page: lets operators select any combination of `pending`, `partial`, and `overdue` invoices, previews count & total wallet cost (`₹0.50`/msg), and sends WhatsApp payment reminders in a background worker thread with per-send wallet deduction
- Auto invoice generation via scheduled cron (blocked if wallet < ₹50) with tenure-scoped subscriber plan discounts (`discount_validity`)
- Invoice creation subscriber search labels suspended customers clearly with `(Suspended)`
- Suspended subscribers can be deleted by non-staff operators (`DELETE /api/operator/subscribers/{id}`), archiving their record to `deleted_subscribers` and loading the archived list in-page via **Deleted Users** beside **Bulk Upload**
- Cancelled invoice tracking in operator dashboard, including paid-invoice cancellation with full payment, subscriber plan expiry, and consolidated invoice revert

### Payments
- Razorpay and Cashfree (PG API `2023-08-01` + JS SDK v3) payment gateway support for platform/SaaS checkouts, wallet topups, operator invoice payment links, webhooks, and public subscriber invoices
- Direct UPI payments via intent links (Google Pay, PhonePe, Paytm, BHIM)
- Payment link generation — visible only for pending invoices with gateway configured and accepted in invoice settings
- UPI transaction note auto-prefilled with plan + tenure

### WhatsApp
- WhatsApp Cloud API integration (Meta Business)
- Template categories: Invoice Notification, Payment Reminder, **Payment Due Reminders** (overdue), **Partial Payment** (`partial_payment`), Payment Confirmation, Announcement, Custom
- Overdue invoices use a dedicated `payment_due_reminder` template (separate from on-due-date reminders); partial payments trigger `partial_payment` notifications
- Announcement **SubscriberPicker** for targeted multi-select or send-to-all delivery
- Template assignment per category in admin settings
- **Template testing:** Send test messages to any phone number directly from the template list
- **WA Stats page:** Message logs (auto-deleted after 3 months), background stats cache refresh with manual **Refresh** UI update, delivery stats, 7-day daily activity cards, error logs
- **WhatsApp Web Send & Templates:** Direct `web.whatsapp.com/send` / `api.whatsapp.com/send` deep links preserving UTF-8 emojis without `` corruption, plus editable **Pending**, **Overdue**, and **Paid** message templates in **Operator Settings → WhatsApp Web**
- All sends logged to `whatsapp_message_logs` collection (operator, template, status, message ID)

### Auth & Access
- JWT with single active session enforcement per user
- Email OTP registration and password recovery (Resend + SMTP fallback)
- Admin impersonation with return flow

### Admin
- Wallet management with GST-exclusive crediting (auto-init on operator create)
- WhatsApp Stats & Reports dashboard
- Support tickets, filterable audit logs (Admin & Operator: search, action, role, module, date range; auto-deleted daily after 3 months with retention notice banner), automated backups
- Maintenance mode, cache management
- Discount codes, referral codes

### Infrastructure
- Installable PWA (manifest + service worker)
- Admin-configurable scheduled jobs (IST timezone) executed on isolated background worker threads
- Thread-offloaded background execution for manual cron triggers, announcements, backups/restore/purge, PDF generation, and invoice/payment WhatsApp sends (`background_runner.py`)
- DB-backed env settings (`env_service.py`)
- Server reboot auto-start & latest image updater (`vps-restart.sh`)

## Scheduled Jobs (IST)

| Job | Time |
|-----|------|
| Auto Backup | 03:00 |
| Expiry Check | 00:05 |
| Overdue Check | 00:10 |
| Invoice Generation | 08:00 |
| Reminder Processing | 10:00 |
| WhatsApp Log Cleanup (3m) | 03:15 |
| Audit Log Cleanup (3m) | 03:25 |
| Wallet Check | 09:00 |

## Dev Quick Start

```bash
cp .env.development .env
docker-compose up -d --build
# Frontend:  http://localhost:3000
# Backend:   http://localhost:8000/docs
```

## Production Setup

```bash
# /root/ShubhApp/.env.production must contain:
# DOMAIN, MONGO_ROOT_USERNAME, MONGO_ROOT_PASSWORD, JWT_SECRET,
# REACT_APP_BACKEND_URL, CORS_ORIGINS, BACKUP_PASSWORD

docker-compose -f docker-compose.prod.yml --env-file .env.production up -d

# Enable automatic start + latest image pull on server reboot (one-time setup):
sudo bash vps-restart.sh --install

# Manually pull latest images and start/restart the app:
sudo bash vps-restart.sh
```

> **MongoDB Auth Note:** Credentials in `.env.production` must match what MongoDB was
> first initialized with. A mismatch requires a volume reset: `docker-compose down -v`

## Project Structure

```
backend/                  FastAPI app (routers, services, models)
frontend/                 React app (CRA + craco)
docker/                   Init scripts
.github/workflows/        GitHub Actions CI/CD
memory/                   Project docs (changelog, roadmap, PRD, agent-handoff, PENDING_TASKS.md)
Caddyfile                 Reverse proxy config
docker-compose.yml        Local dev
docker-compose.prod.yml   Production
vps-restart.sh            VPS reboot auto-start & latest image loader
```

## Key Business Rules

- Invoice generation blocked when operator wallet balance < **₹50**
- WhatsApp API send costs **₹0.50** per message (deducted from operator wallet)
- Payment link button visible for **pending** and **overdue** invoices with gateway keys configured
- Pending invoices automatically transition to **overdue** once their due date passes (IST calendar date)
- Overdue reminders use `payment_due_reminder` template; on-due-date uses `payment_reminder`
