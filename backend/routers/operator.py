"""Operator router: profile, plans, subscribers, invoices, staff, reports, subscription, checkout, etc."""
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Request
from fastapi.responses import Response
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta, date as date_type
from typing import List, Optional
import asyncio
import os
import csv
import io
import logging
import uuid
from dateutil.relativedelta import relativedelta

from database import db
from models import (
    OperatorResponse, OperatorUpdate, InvoiceCustomization, WhatsAppWebTemplateConfig,
    AnnouncementCreate, OperatorPlanCreate, OperatorPlanResponse,
    SubscriberCreate, SubscriberResponse,
    InvoiceCreate, InvoiceUpdate, InvoiceStatusUpdate, InvoiceResponse, PaymentLinkResponse,
    StaffCreate, StaffUpdate, StaffResponse, AuditLogResponse,
    PaymentGatewayConfig, SendNotificationRequest, BulkNotificationRequest,
)
from utils import generate_id, generate_subscriber_id, hash_password, generate_invoice_number_atomic
from dependencies import (
    require_operator,
    require_operator_no_staff,
    has_staff_permission,
    require_staff_permission,
    require_any_staff_permission,
    check_operator_read_only,
    get_operator_access_state,
)
from audit import log_audit
from sanitization import sanitize_filename, sanitize_text
from services.invoice_view_service import normalize_invoice_settings, build_public_invoice_url, build_public_invoice_path
from services.invoice_helpers import (
    get_platform_whatsapp_config as _get_platform_whatsapp_config,
    get_whatsapp_template_settings as _get_whatsapp_template_settings,
    build_invoice_payload as _build_invoice_payload,
    get_pending_balance_for_subscriber as _get_pending_balance,
    make_previous_pending_line_item as _make_pending_line_item,
    mark_invoices_consolidated as _mark_consolidated,
    get_invoice_collected_amount,
    get_invoice_pending_amount,
    build_payment_records,
    sync_subscriber_plans_from_invoice,
    revert_invoice_changes_on_cancel,
    is_due_date_passed,
    sync_overdue_invoices,
)
from services.background_runner import spawn_background_thread
from routers.wallet import get_or_create_wallet, deduct_wallet

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/operator", tags=["Operator"])
UPLOAD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
os.makedirs(UPLOAD_DIR, exist_ok=True)
WHATSAPP_SEND_COST = 0.5

# ── Expiry-date helpers ────────────────────────────────────────────────────────
# Named validity → number of calendar months to add
_VALIDITY_MONTHS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}

def _calc_plan_expiry(start: date_type, validity: str) -> date_type:
    """Return the plan expiry date: start + N calendar months - 1 day."""
    months = _VALIDITY_MONTHS.get(validity)
    if months:
        return start + relativedelta(months=months) - timedelta(days=1)
    return start + timedelta(days=29)  # safe fallback


def _price_for_tenure(base_price: float, base_validity: str, selected_validity: str) -> float:
    """Normalise base_price to monthly rate, then scale to selected_validity months.

    Example: base_price=1400 (quarterly) → monthly_rate=467 → yearly=5600.
    """
    base_m = _VALIDITY_MONTHS.get(base_validity, 1)
    sel_m = _VALIDITY_MONTHS.get(selected_validity, base_m)
    if base_m == 0:
        return round(base_price, 2)
    return round(base_price / base_m * sel_m, 2)


# ── Addon helper ──────────────────────────────────────────────────────────────

async def _has_addon(operator_id: str, addon_code: str) -> bool:
    """Check if operator has an addon via their SaaS plan or purchased addons."""
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        return False
    if addon_code in operator.get("active_addons", []):
        return True
    plan_id = operator.get("saas_plan_id")
    if plan_id:
        plan = await db.saas_plans.find_one({"id": plan_id, "deleted_at": None}, {"_id": 0})
        if plan and addon_code in plan.get("included_addons", []):
            return True
    return False


# ─── Subscriber plan sync (from invoice line items) ───────────────────────────
def _to_ymd(value) -> Optional[str]:
    """Coerce a date/datetime/ISO-string to a YYYY-MM-DD string."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().strftime("%Y-%m-%d")
    if isinstance(value, date_type):
        return value.strftime("%Y-%m-%d")
    s = str(value)
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date().strftime("%Y-%m-%d")
    except ValueError:
        return s[:10] if len(s) >= 10 else None


async def _sync_subscriber_plans_from_invoice(
    subscriber_id: str,
    line_items: list,
    force: bool = False,
    invoice_id: Optional[str] = None,
    removed_plan_ids: Optional[list] = None,
) -> None:
    """Delegate to shared helper in services.invoice_helpers."""
    await sync_subscriber_plans_from_invoice(
        db,
        subscriber_id,
        line_items,
        force=force,
        invoice_id=invoice_id,
        removed_plan_ids=removed_plan_ids,
    )


# ─── Profile ─────────────────────────────────────────────────────────────────

def _parse_operator(o: dict) -> OperatorResponse:
    return OperatorResponse(**{
        **o,
        "created_at": datetime.fromisoformat(o["created_at"]),
        "trial_ends_at": datetime.fromisoformat(o["trial_ends_at"]) if o.get("trial_ends_at") else None,
        "subscription_ends_at": datetime.fromisoformat(o["subscription_ends_at"]) if o.get("subscription_ends_at") else None,
    })

# ─── Mount Domain Sub-Routers (ordered to preserve static route precedence) ─
from routers.operator_modules import settings_profile as _mod_settings_profile
from routers.operator_modules import announcements_dashboard as _mod_announcements_dashboard
from routers.operator_modules import addons_checkout as _mod_addons_checkout
from routers.operator_modules import plans as _mod_plans
from routers.operator_modules import subscribers as _mod_subscribers
from routers.operator_modules import invoices_remind_all as _mod_invoices_remind_all
from routers.operator_modules import invoices_payments as _mod_invoices_payments
from routers.operator_modules import staff_gateway as _mod_staff_gateway
from routers.operator_modules import reports_audit_whatsapp as _mod_reports_audit_whatsapp
from routers.operator_modules import expenses as _mod_expenses

router.include_router(_mod_settings_profile.router)
router.include_router(_mod_announcements_dashboard.router)
router.include_router(_mod_addons_checkout.router)
router.include_router(_mod_plans.router)
router.include_router(_mod_subscribers.router)
router.include_router(_mod_invoices_remind_all.router)
router.include_router(_mod_invoices_payments.router)
router.include_router(_mod_staff_gateway.router)
router.include_router(_mod_reports_audit_whatsapp.router)
router.include_router(_mod_expenses.router)

# Re-export sub-module handlers/helpers so facade imports & test monkeypatches resolve identically
from routers.operator_modules.settings_profile import (get_operator_features, get_operator_profile, update_operator_profile, get_invoice_settings, update_invoice_settings, get_whatsapp_web_templates, update_whatsapp_web_templates, upload_invoice_logo, get_theme_settings, update_theme_settings)
from routers.operator_modules.announcements_dashboard import (_send_announcement_notifications, create_announcement, get_announcements, get_operator_dashboard)
from routers.operator_modules.addons_checkout import (get_addon_store, validate_coupon, create_checkout_order, verify_checkout_payment, get_operator_subscription, get_operator_payment_history, renew_operator_subscription)
from routers.operator_modules.plans import (create_operator_plan, get_operator_plans, get_plans_sample_csv, bulk_upload_plans, update_operator_plan, delete_operator_plan)
from routers.operator_modules.subscribers import (create_subscriber, get_subscribers, search_subscribers, get_subscribers_sample_csv, migrate_subscribers_to_expiry_dates, bulk_upload_subscribers, get_deleted_subscribers, get_subscriber, update_subscriber, delete_subscriber, suspend_subscriber, activate_subscriber, get_subscriber_expiry_audit, get_subscriber_ledger)
from routers.operator_modules.invoices_remind_all import (REMIND_ALL_ELIGIBLE_STATUSES, RemindAllRequest, get_invoices_sample_csv, bulk_upload_invoices, _normalize_remind_all_statuses, _collect_remind_all_candidates, _run_remind_all_worker, preview_remind_all_invoices, remind_all_invoices)
from routers.operator_modules.invoices_payments import (PAYMENT_MODES, _parse_invoice_document, create_invoice, get_invoices, get_received_payments, update_invoice, update_invoice_status, create_payment_link, get_invoice_pdf)
from routers.operator_modules.staff_gateway import (create_staff, update_staff, get_staff, delete_staff, configure_payment_gateway, get_payment_gateway, update_payment_gateway_preference)
from routers.operator_modules.reports_audit_whatsapp import (get_revenue_report, get_gst_summary, get_pending_overdue_report, get_report_invoices, get_profit_loss_report, _coerce_audit_dict, _coerce_audit_dt, get_operator_audit_logs, get_operator_whatsapp_stats, get_operator_whatsapp_message_logs, send_whatsapp_notification, send_bulk_notification, get_job_status)
from routers.operator_modules.expenses import (get_expenses, create_expense, update_expense, delete_expense)
