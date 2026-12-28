"""Operator reports, audit logs, WhatsApp stats/logs, and notifications."""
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

from models import (
    OperatorResponse, OperatorUpdate, InvoiceCustomization, WhatsAppWebTemplateConfig,
    AnnouncementCreate, OperatorPlanCreate, OperatorPlanResponse,
    SubscriberCreate, SubscriberResponse,
    InvoiceCreate, InvoiceUpdate, InvoiceStatusUpdate, InvoiceResponse, PaymentLinkResponse,
    StaffCreate, StaffUpdate, StaffResponse, AuditLogResponse,
    PaymentGatewayConfig, SendNotificationRequest, BulkNotificationRequest,
)
from sanitization import sanitize_filename, sanitize_text
from services.invoice_view_service import normalize_invoice_settings, build_public_invoice_url, build_public_invoice_path
from routers._module_proxy import ModuleFacadeProxy

logger = logging.getLogger(__name__)
router = APIRouter()
_op = ModuleFacadeProxy("routers.operator")

# ─── Reports ─────────────────────────────────────────────────────────────────

@router.get("/reports/revenue")
async def get_revenue_report(
    start_date: Optional[str] = None, end_date: Optional[str] = None,
    current_user: dict = Depends(_op.require_staff_permission("view_reports"))
):
    start_date = sanitize_text(start_date) if start_date else start_date
    end_date = sanitize_text(end_date) if end_date else end_date
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator reports")
    query = {"operator_id": current_user["operator_id"], "status": "paid", "deleted_at": None}
    if start_date:
        query["created_at"] = {"$gte": start_date}
    if end_date:
        query.setdefault("created_at", {})["$lte"] = end_date
    invoices = await _op.db.invoices.find(query, {"_id": 0}).to_list(10000)
    return {
        "total_invoices": len(invoices),
        "total_revenue": round(sum(inv.get("final_amount", 0) for inv in invoices), 2),
        "total_base_amount": round(sum(inv.get("base_amount", 0) for inv in invoices), 2),
        "total_tax": round(sum(inv.get("tax_amount", 0) for inv in invoices), 2),
        "total_discount": round(sum(inv.get("discount", 0) for inv in invoices), 2),
    }


@router.get("/reports/gst-summary")
async def get_gst_summary(
    start_date: Optional[str] = None, end_date: Optional[str] = None,
    current_user: dict = Depends(_op.require_staff_permission("view_reports"))
):
    start_date = sanitize_text(start_date) if start_date else start_date
    end_date = sanitize_text(end_date) if end_date else end_date
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator reports")
    await _op.sync_overdue_invoices(_op.db, operator_id=current_user["operator_id"])
    query = {"operator_id": current_user["operator_id"], "deleted_at": None}
    if start_date:
        query["created_at"] = {"$gte": start_date}
    if end_date:
        query.setdefault("created_at", {})["$lte"] = end_date
    invoices = await _op.db.invoices.find(query, {"_id": 0}).to_list(10000)
    total_taxable = sum(inv.get("base_amount", 0) - inv.get("discount", 0) for inv in invoices)
    total_gst = sum(inv.get("tax_amount", 0) for inv in invoices)
    return {
        "total_taxable_amount": round(total_taxable, 2), "total_gst_collected": round(total_gst, 2),
        "cgst": round(total_gst / 2, 2), "sgst": round(total_gst / 2, 2)
    }


@router.get("/reports/pending-overdue")
async def get_pending_overdue_report(current_user: dict = Depends(_op.require_staff_permission("view_reports"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator reports")
    await _op.sync_overdue_invoices(_op.db, operator_id=current_user["operator_id"])
    pending = await _op.db.invoices.find(
        {"operator_id": current_user["operator_id"], "status": "pending", "deleted_at": None}, {"_id": 0}
    ).to_list(1000)
    overdue = await _op.db.invoices.find(
        {"operator_id": current_user["operator_id"], "status": "overdue", "deleted_at": None}, {"_id": 0}
    ).to_list(1000)
    return {
        "pending_count": len(pending), "pending_amount": round(sum(inv.get("final_amount", 0) for inv in pending), 2),
        "overdue_count": len(overdue), "overdue_amount": round(sum(inv.get("final_amount", 0) for inv in overdue), 2)
    }


@router.get("/reports/invoices")
async def get_report_invoices(
    page: int = Query(1, ge=1),
    limit: int = Query(15, ge=1, le=100),
    status: Optional[str] = None,
    search: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    sort_by: Optional[str] = "created_at",
    sort_order: Optional[str] = "desc",
    current_user: dict = Depends(_op.require_staff_permission("view_reports")),
):
    """Get paginated invoice list with filters for reports."""
    status = sanitize_text(status) if status else status
    search = sanitize_text(search) if search else search
    start_date = sanitize_text(start_date) if start_date else start_date
    end_date = sanitize_text(end_date) if end_date else end_date
    sort_by = sanitize_text(sort_by) if sort_by else sort_by
    sort_order = sanitize_text(sort_order) if sort_order else sort_order
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator reports")
    await _op.sync_overdue_invoices(_op.db, operator_id=current_user["operator_id"])
    query = {"operator_id": current_user["operator_id"], "deleted_at": None}

    # Status filter
    if status and status != "all":
        query["status"] = status

    # Date range filter on created_at
    if start_date or end_date:
        date_filter = {}
        if start_date:
            date_filter["$gte"] = start_date
        if end_date:
            date_filter["$lte"] = end_date + "T23:59:59"
        query["created_at"] = date_filter

    # Text search on invoice_number or subscriber_name
    if search and search.strip():
        search_regex = {"$regex": search.strip(), "$options": "i"}
        query["$or"] = [
            {"invoice_number": search_regex},
            {"subscriber_name": search_regex},
        ]

    # Sort
    sort_dir = -1 if sort_order == "desc" else 1
    valid_sort_fields = {"created_at", "final_amount", "tax_amount", "due_date", "invoice_number", "status"}
    sort_field = sort_by if sort_by in valid_sort_fields else "created_at"

    # Count total
    total = await _op.db.invoices.count_documents(query)

    # Paginate
    skip = (page - 1) * limit
    invoices = await _op.db.invoices.find(query, {"_id": 0}).sort(
        sort_field, sort_dir
    ).skip(skip).limit(limit).to_list(limit)

    if current_user.get("role") == "staff":
        for inv in invoices:
            for item in (inv.get("line_items") or []):
                item.pop("buying_cost", None)

    return {
        "invoices": invoices,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": max(1, -(-total // limit)),  # ceil division
    }


def _calc_invoice_buying_cost(inv: dict, plan_map: dict[str, dict]) -> float:
    """Compute buying cost (COGS) from line-item snapshots, falling back to plan buying_cost."""
    total_cost = 0.0
    for item in (inv.get("line_items") or []):
        if item.get("is_custom"):
            continue
        snap = item.get("buying_cost")
        if snap is not None:
            total_cost += float(snap or 0.0)
            continue
        plan_id = item.get("plan_id")
        plan = plan_map.get(plan_id) if plan_id else None
        if plan and plan.get("buying_cost") is not None:
            base_cost = float(plan.get("buying_cost") or 0.0)
            base_val = plan.get("validity", "monthly")
            sel_val = item.get("selected_validity") or base_val
            total_cost += _op._price_for_tenure(base_cost, base_val, sel_val)
    return round(total_cost, 2)


@router.get("/reports/profit-loss")
async def get_profit_loss_report(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: dict = Depends(_op.require_operator),
):
    """Comprehensive Profit & Loss report (Collected & Billed excl. GST, COGS, and Operating Expenses)."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator reports")
    if current_user["role"] == "staff":
        raise HTTPException(status_code=403, detail="Staff users cannot view salary and profit/loss reports")

    operator_id = current_user["operator_id"]
    from services.expense_service import (
        aggregate_expenses_by_category,
        ensure_operator_monthly_salaries,
        ist_today,
    )

    today_ist = ist_today()
    start_clean = sanitize_text(start_date).strip()[:10] if start_date else today_ist.replace(day=1).isoformat()
    end_clean = sanitize_text(end_date).strip()[:10] if end_date else today_ist.isoformat()
    end_ts_bound = f"{end_clean}T23:59:59.999999"

    # Ensure active monthly staff salaries exist if current month overlaps requested window
    cur_month = today_ist.strftime("%Y-%m")
    if start_clean[:7] <= cur_month <= end_clean[:7]:
        await ensure_operator_monthly_salaries(_op.db, operator_id, target_month=cur_month)

    plan_docs = await _op.db.operator_plans.find(
        {"operator_id": operator_id, "deleted_at": None},
        {"_id": 0, "id": 1, "buying_cost": 1, "validity": 1},
    ).to_list(None)
    plan_map = {p["id"]: p for p in plan_docs if p.get("id")}

    all_invoices = await _op.db.invoices.find(
        {
            "operator_id": operator_id,
            "deleted_at": None,
            "status": {"$nin": ["cancelled", "consolidated"]},
        },
        {
            "_id": 0,
            "id": 1,
            "status": 1,
            "created_at": 1,
            "paid_at": 1,
            "updated_at": 1,
            "final_amount": 1,
            "tax_amount": 1,
            "amount_paid": 1,
            "payments_received": 1,
            "line_items": 1,
        },
    ).to_list(None)

    billed_gross = 0.0
    billed_tax = 0.0
    billed_buying_cost = 0.0
    billed_count = 0

    collected_gross = 0.0
    collected_tax = 0.0
    collected_buying_cost = 0.0
    collected_count = 0

    for inv in all_invoices:
        inv_final = float(inv.get("final_amount") or 0.0)
        inv_tax = float(inv.get("tax_amount") or 0.0)
        inv_buying = _calc_invoice_buying_cost(inv, plan_map)

        created_ts = str(inv.get("created_at") or "")
        if start_clean <= created_ts[:10] <= end_clean:
            billed_gross += inv_final
            billed_tax += inv_tax
            billed_buying_cost += inv_buying
            billed_count += 1

        # Collected basis (actual receipts inside window from paid / partial invoices)
        status = inv.get("status")
        if status in ("paid", "partial"):
            collected_in_window = 0.0
            pr = inv.get("payments_received") or []
            if status == "partial" and pr:
                for rec in pr:
                    rec_ts = str(rec.get("date") or "")[:10]
                    if start_clean <= rec_ts <= end_clean:
                        collected_in_window += float(rec.get("amount") or 0.0)
            else:
                paid_ts = str(inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at") or "")[:10]
                if start_clean <= paid_ts <= end_clean:
                    collected_in_window = inv_final if status == "paid" else float(inv.get("amount_paid") or 0.0)

            if collected_in_window > 0 and inv_final > 0:
                ratio = min(1.0, collected_in_window / inv_final)
                collected_gross += collected_in_window
                collected_tax += inv_tax * ratio
                collected_buying_cost += inv_buying * ratio
                collected_count += 1

    billed_gross = round(billed_gross, 2)
    billed_tax = round(billed_tax, 2)
    billed_net_revenue = round(max(0.0, billed_gross - billed_tax), 2)
    billed_buying_cost = round(billed_buying_cost, 2)

    collected_gross = round(collected_gross, 2)
    collected_tax = round(collected_tax, 2)
    collected_net_revenue = round(max(0.0, collected_gross - collected_tax), 2)
    collected_buying_cost = round(collected_buying_cost, 2)

    expense_summary = await aggregate_expenses_by_category(
        _op.db,
        operator_id,
        start_date=start_clean,
        end_date=end_clean,
        include_salary=True,
    )
    total_operating_expenses = expense_summary["total"]

    collected_gross_profit = round(collected_net_revenue - collected_buying_cost, 2)
    collected_net_profit = round(collected_gross_profit - total_operating_expenses, 2)
    collected_margin_pct = round((collected_net_profit / collected_net_revenue * 100), 2) if collected_net_revenue > 0 else 0.0

    billed_gross_profit = round(billed_net_revenue - billed_buying_cost, 2)
    billed_net_profit = round(billed_gross_profit - total_operating_expenses, 2)
    billed_margin_pct = round((billed_net_profit / billed_net_revenue * 100), 2) if billed_net_revenue > 0 else 0.0

    expense_cursor = _op.db.operator_expenses.find(
        {
            "operator_id": operator_id,
            "deleted_at": None,
            "expense_date": {"$gte": start_clean, "$lte": end_clean},
        },
        {"_id": 0},
    )
    if hasattr(expense_cursor, "sort"):
        expense_cursor = expense_cursor.sort([("expense_date", -1), ("created_at", -1)])
    expense_items = await expense_cursor.to_list(1000)

    return {
        "start_date": start_clean,
        "end_date": end_clean,
        "collected": {
            "invoice_count": collected_count,
            "gross_revenue": collected_gross,
            "tax_collected": collected_tax,
            "net_revenue_excl_gst": collected_net_revenue,
            "plan_buying_cost": collected_buying_cost,
            "gross_profit": collected_gross_profit,
            "net_profit": collected_net_profit,
            "net_margin_pct": collected_margin_pct,
        },
        "billed": {
            "invoice_count": billed_count,
            "gross_revenue": billed_gross,
            "tax_billed": billed_tax,
            "net_revenue_excl_gst": billed_net_revenue,
            "plan_buying_cost": billed_buying_cost,
            "gross_profit": billed_gross_profit,
            "net_profit": billed_net_profit,
            "net_margin_pct": billed_margin_pct,
        },
        "expenses": {
            "daily_expense": expense_summary["daily_expense"],
            "material_cost": expense_summary["material_cost"],
            "salary": expense_summary["salary"],
            "total_operating_expenses": total_operating_expenses,
            "items": expense_items,
        },
    }


# ─── Audit Logs ────────────────────────────────────────────────────────────

def _coerce_audit_dict(value):
    if value is None or isinstance(value, dict):
        return value
    return {"value": value}


def _coerce_audit_dt(value) -> datetime:
    if isinstance(value, datetime):
        return value
    if value:
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except Exception:
            pass
    return datetime.now(timezone.utc)


@router.get("/audit-logs", response_model=List[AuditLogResponse])
async def get_operator_audit_logs(
    skip: int = 0,
    limit: int = 50,
    search: Optional[str] = None,
    action: Optional[str] = None,
    role: Optional[str] = None,
    module: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    if current_user["role"] == "admin" and not current_user.get("impersonated_by"):
        raise HTTPException(status_code=400, detail="Use admin audit logs endpoint")
    if not await _op._has_addon(current_user["operator_id"], "audit_log"):
        raise HTTPException(status_code=403, detail="Audit Logs add-on is not enabled for your plan.")

    import re
    search = sanitize_text(search).strip() if search else None
    action = sanitize_text(action).strip() if action else None
    role = sanitize_text(role).strip() if role else None
    module = sanitize_text(module).strip() if module else None
    date_from = sanitize_text(date_from).strip() if date_from else None
    date_to = sanitize_text(date_to).strip() if date_to else None

    query: dict = {"operator_id": current_user["operator_id"]}
    if search:
        esc = re.escape(search)
        query["$or"] = [
            {"user_name": {"$regex": esc, "$options": "i"}},
            {"action": {"$regex": esc, "$options": "i"}},
            {"module": {"$regex": esc, "$options": "i"}},
            {"ip_address": {"$regex": esc, "$options": "i"}},
        ]
    if action:
        query["action"] = {"$regex": f"^{re.escape(action)}$", "$options": "i"}
    if role:
        query["role"] = {"$regex": f"^{re.escape(role)}$", "$options": "i"}
    if module:
        query["module"] = {"$regex": re.escape(module), "$options": "i"}
    if date_from or date_to:
        date_q: dict = {}
        if date_from:
            date_q["$gte"] = date_from
        if date_to:
            date_q["$lte"] = date_to + "T23:59:59.999999"
        query["created_at"] = date_q

    logs = await _op.db.audit_logs.find(
        query, {"_id": 0}
    ).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    result = []
    for log in logs:
        try:
            normalized = {
                "id": str(log.get("id") or _op.generate_id()),
                "user_id": str(log.get("user_id") or ""),
                "user_name": str(log.get("user_name") or "System"),
                "role": str(log.get("role") or "system"),
                "action": str(log.get("action") or "unknown"),
                "module": str(log.get("module") or "system"),
                "old_value": _op._coerce_audit_dict(log.get("old_value")),
                "new_value": _op._coerce_audit_dict(log.get("new_value")),
                "ip_address": log.get("ip_address"),
                "operator_id": log.get("operator_id"),
                "created_at": _op._coerce_audit_dt(log.get("created_at")),
            }
            result.append(AuditLogResponse(**normalized))
        except Exception as exc:
            logger.warning("Skipping malformed operator audit log %s: %s", log.get("id"), exc)
    return result


# ─── Operator WhatsApp Stats ──────────────────────────────────────────────────

@router.get("/whatsapp-stats")
async def get_operator_whatsapp_stats(
    refresh: bool = False,
    background_only: bool = False,
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    """Get aggregated WhatsApp message sending statistics for this operator's subscribers."""
    from services.whatsapp_service import get_whatsapp_stats_with_cache

    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Use admin WhatsApp stats endpoint")
    operator_id = current_user["operator_id"]
    return await get_whatsapp_stats_with_cache(
        _op.db,
        operator_id=operator_id,
        refresh=refresh,
        background_only=background_only,
    )


@router.get("/whatsapp-message-logs")
async def get_operator_whatsapp_message_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(15, ge=1, le=50),
    status: Optional[str] = None,
    delivery_status: Optional[str] = None,
    template_category: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    """Get paginated WhatsApp message logs for this operator's subscribers."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Use admin WhatsApp logs endpoint")
    operator_id = current_user["operator_id"]
    query: dict = {"operator_id": operator_id}
    if status:
        query["status"] = status
    if delivery_status:
        query["delivery_status"] = delivery_status
    if template_category:
        query["template_category"] = template_category
    if search:
        query["$or"] = [
            {"recipient_phone": {"$regex": search, "$options": "i"}},
            {"template_name": {"$regex": search, "$options": "i"}},
            {"invoice_number": {"$regex": search, "$options": "i"}},
        ]
    if date_from or date_to:
        date_filter: dict = {}
        if date_from:
            date_filter["$gte"] = date_from
        if date_to:
            date_filter["$lte"] = date_to + "T23:59:59"
        query["created_at"] = date_filter

    total = await _op.db.whatsapp_message_logs.count_documents(query)
    skip = (page - 1) * per_page
    logs = await _op.db.whatsapp_message_logs.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(per_page).to_list(per_page)

    # Enrich logs that are missing subscriber_name — look up via invoice's subscriber_id
    sub_cache: dict = {}
    for log in logs:
        if log.get("subscriber_name"):
            continue
        # Try subscriber_id on the log first, then via invoice
        sid = log.get("subscriber_id")
        if not sid and log.get("invoice_id"):
            inv = await _op.db.invoices.find_one({"id": log["invoice_id"]}, {"subscriber_id": 1, "subscriber_name": 1, "_id": 0})
            if inv:
                sid = inv.get("subscriber_id")
                if not sid:
                    log["subscriber_name"] = inv.get("subscriber_name", "")
                    continue
        if sid:
            if sid not in sub_cache:
                sub = await _op.db.subscribers.find_one({"id": sid, "deleted_at": None}, {"name": 1, "_id": 0})
                sub_cache[sid] = sub.get("name", "") if sub else ""
            log["subscriber_name"] = sub_cache[sid]

    return {
        "logs": logs,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
    }


# ─── WhatsApp Notifications (uses platform global WhatsApp config) ────────────

@router.post("/send-notification")
async def send_whatsapp_notification(data: SendNotificationRequest, request: Request, current_user: dict = Depends(_op.require_staff_permission("manage_invoices"))):
    from services.whatsapp_service import WhatsAppService, resolve_template_variables
    from services.invoice_view_service import build_public_invoice_url
    
    # Check wallet balance before sending (Rs 0.5 per message)
    wallet = await _op.get_or_create_wallet(current_user["operator_id"])
    current_balance = wallet.get("balance", 0)
    
    if current_balance < _op.WHATSAPP_SEND_COST:
        raise HTTPException(
            status_code=402,  # Payment Required
            detail=f"Insufficient wallet balance. Required: ₹{_op.WHATSAPP_SEND_COST}, Available: ₹{current_balance:.2f}. Please top up your wallet."
        )
    
    wa_config = await _op._get_platform_whatsapp_config()
    if not wa_config:
        raise HTTPException(status_code=400, detail="WhatsApp not configured. Please contact admin.")
    invoice = await _op.db.invoices.find_one(
        {"id": data.invoice_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    subscriber = await _op.db.subscribers.find_one({"id": invoice["subscriber_id"], "deleted_at": None}, {"_id": 0})
    if not subscriber:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    if not subscriber.get("whatsapp_number"):
        raise HTTPException(status_code=400, detail="Subscriber has no WhatsApp number configured.")

    # Build public invoice URL from request origin
    invoice_public_url = build_public_invoice_url(request, invoice) or ""
    # Inject into invoice dict so variable resolver can access it
    invoice["invoice_public_url"] = invoice_public_url

    try:
        template_settings = await _op._get_whatsapp_template_settings()
        wa_service = WhatsAppService(wa_config["phone_number_id"], wa_config["access_token"])
        result = None

        def _get_header_and_btn(tmpl_doc, body_vars):
            """Return (header_params, header_type, btn_params) based on template config."""
            hdr_type = (tmpl_doc or {}).get("header_type", "none")
            # For image headers: use the fixed URL stored in template (header_image_url)
            # This is set by admin; it's the actual image URL sent in every message.
            hdr_params = None
            if hdr_type == "image":
                fixed_url = (tmpl_doc or {}).get("header_image_url", "") or ""
                if fixed_url:
                    hdr_params = [fixed_url]
                # if no fixed URL, will be resolved from header_variable later

            # Button URL
            btn_url_var = (tmpl_doc or {}).get("button_url_variable", "invoice_public_url")
            if btn_url_var == "invoice_number":
                btn_url = invoice.get("invoice_number", "")
            else:
                btn_url = invoice_public_url

            btn_params = None
            if (tmpl_doc or {}).get("has_payment_button") and btn_url:
                btn_params = [{"sub_type": "url", "parameters": [{"type": "text", "text": btn_url}]}]

            return hdr_params, hdr_type, btn_params

        if data.notification_type == "reminder":
            template_name = template_settings.get("reminder_template") or "payment_reminder"
            tmpl_doc = await _op.db.whatsapp_templates.find_one(
                {"template_name": template_name, "deleted_at": None}, {"_id": 0}
            )
            body_vars = (tmpl_doc or {}).get("body_variables") or []
            hdr_params, hdr_type, btn_params = _get_header_and_btn(tmpl_doc, body_vars)

            # If image header but no fixed URL, try resolving from header_variable
            if hdr_type == "image" and not hdr_params and (tmpl_doc or {}).get("header_variable"):
                res_hdr = await resolve_template_variables(
                    _op.db, [], invoice, subscriber,
                    header_variable=(tmpl_doc or {}).get("header_variable")
                )
                hdr_params = [res_hdr["header"]] if res_hdr.get("header") else None

            res = await resolve_template_variables(_op.db, body_vars, invoice, subscriber)
            variables = res["body"]

            if body_vars:
                result = await wa_service.send_template_message(
                    recipient_phone=subscriber["whatsapp_number"],
                    template_name=template_name,
                    language_code=(tmpl_doc or {}).get("language_code", "en"),
                    variables=variables,
                    header_params=hdr_params,
                    header_type=hdr_type,
                    button_params=btn_params,
                )
            else:
                due_date = datetime.fromisoformat(invoice["due_date"].replace('Z', '+00:00'))
                days_overdue = max(0, (datetime.now(timezone.utc) - due_date).days)
                result = await wa_service.send_payment_reminder(
                    recipient_phone=subscriber["whatsapp_number"],
                    customer_name=subscriber["name"],
                    invoice_number=invoice["invoice_number"],
                    amount_due=f"₹{invoice['final_amount']:,.2f}",
                    days_overdue=str(days_overdue),
                    payment_link=invoice_public_url or invoice.get("payment_link"),
                    template_name_override=template_name,
                    header_params=hdr_params,
                    header_type=hdr_type,
                )
        else:
            template_name = template_settings.get("invoice_template") or "invoice_notification"
            tmpl_doc = await _op.db.whatsapp_templates.find_one(
                {"template_name": template_name, "deleted_at": None}, {"_id": 0}
            )
            body_vars = (tmpl_doc or {}).get("body_variables") or []
            hdr_params, hdr_type, btn_params = _get_header_and_btn(tmpl_doc, body_vars)

            # If image header but no fixed URL, try resolving from header_variable
            if hdr_type == "image" and not hdr_params and (tmpl_doc or {}).get("header_variable"):
                res_hdr = await resolve_template_variables(
                    _op.db, [], invoice, subscriber,
                    header_variable=(tmpl_doc or {}).get("header_variable")
                )
                hdr_params = [res_hdr["header"]] if res_hdr.get("header") else None

            res = await resolve_template_variables(_op.db, body_vars, invoice, subscriber)
            variables = res["body"]

            if body_vars:
                result = await wa_service.send_template_message(
                    recipient_phone=subscriber["whatsapp_number"],
                    template_name=template_name,
                    language_code=(tmpl_doc or {}).get("language_code", "en"),
                    variables=variables,
                    header_params=hdr_params,
                    header_type=hdr_type,
                    button_params=btn_params,
                )
            else:
                result = await wa_service.send_invoice_notification(
                    recipient_phone=subscriber["whatsapp_number"],
                    customer_name=subscriber["name"],
                    invoice_number=invoice["invoice_number"],
                    amount=f"₹{invoice['final_amount']:,.2f}",
                    due_date=datetime.fromisoformat(invoice["due_date"].replace('Z', '+00:00')).strftime("%d %b %Y"),
                    payment_link=invoice_public_url or invoice.get("payment_link"),
                    template_name_override=template_name,
                    header_params=hdr_params,
                    header_type=hdr_type,
                )

        msg_id = None
        recipient_wa_id = None
        if result and "messages" in result and len(result["messages"]) > 0:
            msg_id = result["messages"][0].get("id")
        if result and "contacts" in result and len(result["contacts"]) > 0:
            recipient_wa_id = result["contacts"][0].get("wa_id")
        
        # Log the message send
        try:
            from services.whatsapp_service import log_whatsapp_message
            await log_whatsapp_message(
                _op.db,
                operator_id=current_user["operator_id"],
                template_name=template_name,
                template_category=data.notification_type,
                recipient_phone=subscriber["whatsapp_number"],
                status="sent",
                message_id=msg_id or "",
                wa_id=recipient_wa_id or "",
                invoice_id=invoice["id"],
                invoice_number=invoice["invoice_number"],
                trigger="manual",
            )
        except Exception as log_e:
            logger.warning(f"WhatsApp message log failed: {log_e}")

        # Deduct wallet balance after successful send
        new_balance, became_suspended = await _op.deduct_wallet(
            current_user["operator_id"],
            _op.WHATSAPP_SEND_COST,
            f"WhatsApp message sent to {subscriber['name']} (Invoice: {invoice['invoice_number']})",
            reference_id=invoice["id"]
        )
        logger.info(f"Wallet deducted ₹{_op.WHATSAPP_SEND_COST} for WhatsApp send. New balance: ₹{new_balance}")
        
        return {
            "success": True,
            "message_id": msg_id,
            "recipient_wa_id": recipient_wa_id,
            "detail": f"Message sent to {recipient_wa_id or subscriber.get('whatsapp_number', '')}",
            "wallet_balance": new_balance,
        }
    except Exception as e:
        logger.error(f"WhatsApp notification failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to send notification: {e}")


@router.post("/bulk-notification")
async def send_bulk_notification(data: BulkNotificationRequest, current_user: dict = Depends(_op.require_operator_no_staff)):
    """Send bulk WhatsApp notifications (background job)."""
    from services.job_queue_service import JobQueueService

    job_id = await JobQueueService.enqueue_job(
        job_type="bulk_notification",
        operator_id=current_user["operator_id"],
        user_id=current_user["id"],
        payload={
            "subscriber_ids": data.subscriber_ids,
            "message_template": getattr(data, "message_template", "invoice_notification"),
        }
    )

    return {
        "job_id": job_id,
        "message": "Notification job queued. Poll /api/operator/jobs/{job_id} to check status.",
        "status_url": f"/api/operator/jobs/{job_id}"
    }


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str, current_user: dict = Depends(_op.require_operator)):
    """Get status of a background job."""
    from services.job_queue_service import JobQueueService
    from models import BackgroundJobResponse

    job = await JobQueueService.get_job(job_id, current_user["operator_id"])
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return BackgroundJobResponse(**job)


# ─── Reminder Settings (moved to global admin) ──────────────────────────────
# GET /reminder-settings and PUT /reminder-settings are now admin-only endpoints
# located in admin.py. Operators are subject to the platform-wide reminder config.

