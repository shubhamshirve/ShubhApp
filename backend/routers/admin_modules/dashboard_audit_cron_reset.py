"""Admin dashboard, audit logs, reports, cron triggers, error logs, and system reset."""
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Request, Response
from datetime import datetime, timezone, timedelta
from typing import List, Optional
import os
import uuid

from models import (
    SaaSPlanCreate, SaaSPlanResponse,
    OperatorResponse, OperatorUpdate, AdminOperatorCreate, ExtendSubscriptionRequest,
    GlobalSettingsUpdate, AdminPaymentGatewayConfig,
    AddonCreate, AuditLogResponse,
    WhatsAppConfig, WhatsAppTemplateSettings, WhatsAppTestMessage,
    WhatsAppTemplateTestRequest, SystemResetOTPRequest,
    DiscountCodeCreate, DiscountCodeResponse,
    WhatsAppTemplateCreate, WhatsAppTemplateUpdate,
    ReminderSettingsUpdate, EmailSettingsUpdate, EmailTestRequest,
    SecuritySettingsUpdate, SecuritySettingsResponse,
    EnvSettingsUpdate, AdminEnvSettingsResponse,
)
from sanitization import SanitizedModel, sanitize_filename
from services.scheduler_settings import DEFAULT_CRON_SCHEDULES, merge_cron_schedule_settings, split_cron_time
from services.email_service import EmailServiceError, get_email_providers_async
from routers._module_proxy import ModuleFacadeProxy

router = APIRouter()
_adm = ModuleFacadeProxy("routers.admin")

# ─── Dashboard ───────────────────────────────────────────────────────────────

@router.get("/dashboard")
async def get_admin_dashboard(current_user: dict = Depends(_adm.require_admin)):
    total_operators = await _adm.db.operators.count_documents({"deleted_at": None})
    active_operators = await _adm.db.operators.count_documents({"status": "active", "deleted_at": None})
    trial_operators = await _adm.db.operators.count_documents({"status": "trial", "deleted_at": None})
    suspended_operators = await _adm.db.operators.count_documents({"status": "suspended", "deleted_at": None})
    read_only_operators = await _adm.db.operators.count_documents({"is_read_only": True, "deleted_at": None})

    # ── Subscriber-level stats across all operators ──
    total_subscribers = await _adm.db.subscribers.count_documents({"deleted_at": None})
    active_subscribers = await _adm.db.subscribers.count_documents({"status": "active", "deleted_at": None})
    suspended_subscribers = await _adm.db.subscribers.count_documents({"status": "suspended", "deleted_at": None})

    # ── Approx monthly invoice-charge revenue across the platform ──
    # = Σ (operator's per_invoice_price × operator's active subscriber count)
    saas_plan_charge_map: dict[str, float] = {}
    async for p in _adm.db.saas_plans.find({"deleted_at": None}, {"_id": 0, "id": 1, "per_invoice_price": 1}):
        saas_plan_charge_map[p["id"]] = float(p.get("per_invoice_price") or 10.0)
    approx_monthly_revenue = 0.0
    async for op in _adm.db.operators.find(
        {"status": "active", "deleted_at": None}, {"_id": 0, "id": 1, "saas_plan_id": 1}
    ):
        charge = saas_plan_charge_map.get(op.get("saas_plan_id") or "", 10.0)
        op_active_subs = await _adm.db.subscribers.count_documents(
            {"operator_id": op["id"], "status": "active", "deleted_at": None}
        )
        approx_monthly_revenue += charge * op_active_subs

    now = datetime.now(timezone.utc)
    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    expiring_date = (now + timedelta(days=7)).isoformat()
    expiring_operators = await _adm.db.operators.count_documents({
        "subscription_ends_at": {"$lte": expiring_date, "$gte": now.isoformat()}, "deleted_at": None
    })

    all_payments = await _adm.db.saas_payments.find({"status": "completed", "deleted_at": None}, {"_id": 0}).to_list(10000)
    month_payments = [p for p in all_payments if p.get("created_at", "") >= start_of_month.isoformat()]

    saas_revenue_this_month = sum(p.get("base_amount", 0) for p in month_payments if p.get("item_type") == "subscription")
    addon_revenue_this_month = sum(p.get("base_amount", 0) for p in month_payments if p.get("item_type") == "addon")
    gst_collected_this_month = sum(p.get("gst_amount", 0) for p in month_payments)
    total_saas_revenue = sum(p.get("base_amount", 0) for p in all_payments if p.get("item_type") == "subscription")
    total_addon_revenue = sum(p.get("base_amount", 0) for p in all_payments if p.get("item_type") == "addon")
    total_gst_collected = sum(p.get("gst_amount", 0) for p in all_payments)

    recent_raw = sorted(all_payments, key=lambda x: x.get("created_at", ""), reverse=True)[:10]
    op_ids = list({p["operator_id"] for p in recent_raw})
    ops = await _adm.db.operators.find({"id": {"$in": op_ids}}, {"_id": 0, "id": 1, "company_name": 1}).to_list(100)
    op_map = {o["id"]: o.get("company_name", "Unknown") for o in ops}
    recent_payments = [
        {
            "id": p.get("id"), "operator_name": op_map.get(p.get("operator_id", ""), "Unknown"),
            "item_type": p.get("item_type"), "item_code": p.get("item_code", ""),
            "base_amount": p.get("base_amount", 0), "gst_amount": p.get("gst_amount", 0),
            "total_amount": p.get("total_amount", 0), "created_at": p.get("created_at"),
        }
        for p in recent_raw
    ]

    return {
        "total_operators": total_operators, "active_operators": active_operators,
        "trial_operators": trial_operators, "suspended_operators": suspended_operators,
        "read_only_operators": read_only_operators, "expiring_operators": expiring_operators,
        "total_subscribers": total_subscribers,
        "active_subscribers": active_subscribers,
        "suspended_subscribers": suspended_subscribers,
        "approx_monthly_revenue": round(approx_monthly_revenue, 2),
        "saas_revenue_this_month": round(saas_revenue_this_month, 2),
        "addon_revenue_this_month": round(addon_revenue_this_month, 2),
        "gst_collected_this_month": round(gst_collected_this_month, 2),
        "total_saas_revenue": round(total_saas_revenue, 2),
        "total_addon_revenue": round(total_addon_revenue, 2),
        "total_gst_collected": round(total_gst_collected, 2),
        "recent_payments": recent_payments,
    }


# ─── Audit Logs ──────────────────────────────────────────────────────────────

@router.get("/audit-logs")
async def get_all_audit_logs(
    skip: int = 0,
    limit: int = 15,
    search: Optional[str] = None,
    action: Optional[str] = None,
    role: Optional[str] = None,
    module: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: dict = Depends(_adm.require_admin),
):
    query: dict = {}
    # Text search across user_name, action, module, ip_address
    if search:
        query["$or"] = [
            {"user_name":  {"$regex": search, "$options": "i"}},
            {"action":     {"$regex": search, "$options": "i"}},
            {"module":     {"$regex": search, "$options": "i"}},
            {"ip_address": {"$regex": search, "$options": "i"}},
        ]
    if action:
        query["action"] = action
    if role:
        query["role"] = role
    if module:
        query["module"] = {"$regex": module, "$options": "i"}
    if date_from or date_to:
        date_q: dict = {}
        if date_from:
            date_q["$gte"] = date_from
        if date_to:
            # include the full end day
            date_q["$lte"] = date_to + "T23:59:59.999999"
        query["created_at"] = date_q

    total = await _adm.db.audit_logs.count_documents(query)
    logs = await _adm.db.audit_logs.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    result = []
    for log in logs:
        try:
            if isinstance(log.get("old_value"), str):
                log["old_value"] = {"value": log["old_value"]}
            if isinstance(log.get("new_value"), str):
                log["new_value"] = {"value": log["new_value"]}
            log["created_at"] = datetime.fromisoformat(log["created_at"])
            serialized = AuditLogResponse(**log).model_dump()
            serialized["created_at"] = serialized["created_at"].isoformat()
            result.append(serialized)
        except Exception:
            continue
    return {"logs": result, "total": total}


# ─── Reports ─────────────────────────────────────────────────────────────────

@router.get("/reports/payments")
async def get_admin_payment_reports(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: dict = Depends(_adm.require_admin)
):
    query = {"status": "paid", "deleted_at": None}
    if start_date:
        query["created_at"] = {"$gte": start_date}
    if end_date:
        query.setdefault("created_at", {})["$lte"] = end_date

    invoices = await _adm.db.invoices.find(query, {"_id": 0}).to_list(10000)
    operator_revenue = {}
    total_revenue = total_tax = 0

    for inv in invoices:
        op_id = inv.get("operator_id")
        if op_id not in operator_revenue:
            operator_revenue[op_id] = {"count": 0, "revenue": 0, "tax": 0}
        operator_revenue[op_id]["count"] += 1
        operator_revenue[op_id]["revenue"] += inv.get("final_amount", 0)
        operator_revenue[op_id]["tax"] += inv.get("tax_amount", 0)
        total_revenue += inv.get("final_amount", 0)
        total_tax += inv.get("tax_amount", 0)

    for op_id in operator_revenue:
        operator = await _adm.db.operators.find_one({"id": op_id}, {"_id": 0, "company_name": 1})
        operator_revenue[op_id]["company_name"] = operator.get("company_name", "Unknown") if operator else "Unknown"

    return {
        "total_invoices": len(invoices), "total_revenue": round(total_revenue, 2),
        "total_tax": round(total_tax, 2), "by_operator": list(operator_revenue.values())
    }


@router.get("/reports/saas-revenue")
async def get_saas_revenue_report(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: dict = Depends(_adm.require_admin)
):
    query = {"deleted_at": None}
    if start_date:
        query["created_at"] = {"$gte": start_date}
    if end_date:
        query.setdefault("created_at", {})["$lte"] = end_date + "T23:59:59"

    payments = await _adm.db.saas_payments.find(query, {"_id": 0}).to_list(10000)
    total = sum(p.get("total_amount", 0) for p in payments)
    gst = sum(p.get("gst_amount", 0) for p in payments)

    return {
        "total_payments": len(payments), "total_revenue": round(total, 2),
        "total_gst": round(gst, 2),
    }


@router.get("/reports/saas-subscriptions")
async def get_saas_subscriptions(
    page: int = 1,
    limit: int = 15,
    search: str = "",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    sort_by: Optional[str] = "created_at",
    sort_order: Optional[str] = "desc",
    current_user: dict = Depends(_adm.require_admin)
):
    """Paginated list of SaaS subscription payments with operator info — for Admin Reports."""
    query: dict = {"deleted_at": None, "status": "completed"}
    if start_date:
        query["created_at"] = {"$gte": start_date}
    if end_date:
        query.setdefault("created_at", {})["$lte"] = end_date + "T23:59:59"

    payments = await _adm.db.saas_payments.find(query, {"_id": 0}).sort("created_at", -1).to_list(10000)

    # Enrich with operator company_name
    op_cache: dict = {}
    for p in payments:
        oid = p.get("operator_id", "")
        if oid not in op_cache:
            op = await _adm.db.operators.find_one({"id": oid}, {"_id": 0, "company_name": 1, "owner_name": 1, "email": 1})
            op_cache[oid] = op or {}
        p["company_name"] = op_cache[oid].get("company_name", "—")
        p["owner_name"] = op_cache[oid].get("owner_name", "—")
        p["email"] = op_cache[oid].get("email", "—")

        # Resolve plan name from item_code
        plan_name = p.get("item_code", "")
        if p.get("item_type") == "subscription" and plan_name:
            plan_doc = await _adm.db.saas_plans.find_one({"id": plan_name}, {"_id": 0, "name": 1})
            p["plan_name"] = plan_doc["name"] if plan_doc else plan_name
        else:
            p["plan_name"] = p.get("item_type", "—").replace("_", " ").title()

    # Search filter (company_name, owner_name, plan_name, email)
    if search:
        s = search.lower()
        payments = [
            p for p in payments
            if s in p.get("company_name", "").lower()
            or s in p.get("owner_name", "").lower()
            or s in p.get("plan_name", "").lower()
            or s in p.get("email", "").lower()
        ]

    if sort_by in ("base_amount", "discount_amount", "gst_amount", "total_amount"):
        reverse = (sort_order or "desc").lower() == "desc"
        payments.sort(key=lambda p: float(p.get(sort_by) or 0), reverse=reverse)
    elif sort_by == "created_at" and (sort_order or "desc").lower() == "asc":
        payments.sort(key=lambda p: p.get("created_at") or "")

    total_count = len(payments)
    start = (page - 1) * limit
    page_items = payments[start: start + limit]

    result = []
    for p in page_items:
        result.append({
            "id": p.get("id", ""),
            "created_at": p.get("created_at", ""),
            "company_name": p.get("company_name", "—"),
            "owner_name": p.get("owner_name", "—"),
            "email": p.get("email", "—"),
            "item_type": p.get("item_type", "—"),
            "plan_name": p.get("plan_name", "—"),
            "months": p.get("months", 1) if isinstance(p.get("months"), int) else 1,
            "base_amount": p.get("base_amount", 0),
            "discount_amount": p.get("discount_amount", 0),
            "coupon_code": p.get("coupon_code"),
            "gst_amount": p.get("gst_amount", 0),
            "total_amount": p.get("total_amount", 0),
            "status": p.get("status", "—"),
        })

    return {
        "total": total_count,
        "page": page,
        "limit": limit,
        "total_pages": max(1, (total_count + limit - 1) // limit),
        "subscriptions": result,
    }


# ─── Cron Triggers ───────────────────────────────────────────────────────────

def _dispatch_cron_job(action: str, label: str, current_user: dict, runner):
    """Run a manually triggered cron job on a dedicated background daemon thread."""
    from services.cron_service import log_cron_execution

    async def _run(worker_db):
        results = await runner(worker_db)
        await _adm.log_audit(
            current_user["id"], current_user["name"], current_user["role"],
            "trigger", "cron_jobs", None, {"action": action, "results": results},
            ip_address=current_user.get("_ip_address"),
        )
        return results

    async def _on_error(worker_db, exc: Exception):
        await log_cron_execution(worker_db, action, "failed", {}, error=str(exc))

    run_id, _ = _adm.spawn_background_thread(
        _run,
        name=f"cron-{action}",
        target_db=_adm.db,
        prevent_overlap=True,
        on_error=_on_error,
    )
    if not run_id:
        return {
            "status": "already_running",
            "queued": False,
            "action": action,
            "message": f"{label} is already running in the background.",
        }
    return {
        "status": "started",
        "queued": True,
        "run_id": run_id,
        "action": action,
        "message": f"{label} started in the background. Check Audit Logs for results.",
    }


@router.post("/cron/generate-invoices")
async def trigger_invoice_generation(current_user: dict = Depends(_adm.require_admin)):
    from services.cron_service import CronJobService
    platform_settings = await _adm.db.global_settings.find_one({"type": "platform"}, {"_id": 0}) or {}
    days_before = int(platform_settings.get("auto_invoice_days_before", 3) or 3)

    async def _runner(worker_db):
        service = CronJobService(worker_db)
        return await service.generate_upcoming_invoices(days_before=days_before)

    return _adm._dispatch_cron_job("generate_invoices", "Invoice Generation", current_user, _runner)


@router.post("/cron/send-reminders")
async def trigger_reminders(current_user: dict = Depends(_adm.require_admin)):
    from services.cron_service import CronJobService

    async def _runner(worker_db):
        service = CronJobService(worker_db)
        return await service.send_overdue_reminders(days_overdue=1)

    return _adm._dispatch_cron_job("send_reminders", "Overdue Reminders", current_user, _runner)


@router.post("/cron/process-scheduled-reminders")
async def trigger_scheduled_reminders(current_user: dict = Depends(_adm.require_admin)):
    """Manually trigger processing of operator-configured scheduled reminders in background."""
    from services.cron_service import CronJobService

    async def _runner(worker_db):
        service = CronJobService(worker_db)
        return await service.process_scheduled_reminders()

    return _adm._dispatch_cron_job("process_scheduled_reminders", "Scheduled Reminders", current_user, _runner)


@router.post("/cron/check-expiry")
async def trigger_expiry_check(current_user: dict = Depends(_adm.require_admin)):
    from services.cron_service import run_daily_expiry_check

    return _adm._dispatch_cron_job(
        "check_expiry",
        "Expiry Check",
        current_user,
        lambda worker_db: run_daily_expiry_check(worker_db),
    )


@router.post("/cron/check-wallet")
async def trigger_wallet_check(current_user: dict = Depends(_adm.require_admin)):
    """Manually trigger the daily wallet balance check & operator WA alerts in background."""
    from services.cron_service import run_daily_wallet_check

    return _adm._dispatch_cron_job(
        "check_wallet",
        "Wallet Check",
        current_user,
        lambda worker_db: run_daily_wallet_check(worker_db),
    )


@router.post("/cron/send-operator-report")
async def trigger_operator_report(current_user: dict = Depends(_adm.require_admin)):
    """Manually trigger the daily operator WA report in background."""
    from services.cron_service import run_daily_operator_report

    return _adm._dispatch_cron_job(
        "send_operator_report",
        "Operator Report",
        current_user,
        lambda worker_db: run_daily_operator_report(worker_db),
    )


@router.get("/cron/runs/{run_id}")
async def get_cron_run_status(run_id: str, current_user: dict = Depends(_adm.require_admin)):
    """Check execution status of a background cron run by run_id."""
    status_info = await _adm.get_background_run_status_async(run_id, target_db=_adm.db)
    if not status_info:
        raise HTTPException(status_code=404, detail="Cron run not found")
    return status_info


@router.get("/cron/status")
async def get_cron_status(request: Request, current_user: dict = Depends(_adm.require_admin)):
    """Return next run times for all scheduled cron jobs (in IST)."""
    scheduler = getattr(request.app.state, "scheduler", None)
    if not scheduler:
        return {"error": "Scheduler not available"}
    jobs = scheduler.get_jobs()
    import pytz
    ist = pytz.timezone("Asia/Kolkata")
    return {
        "jobs": [
            {
                "id": job.id,
                "name": job.name,
                "next_run_utc": job.next_run_time.isoformat() if job.next_run_time else None,
                "next_run_ist": job.next_run_time.astimezone(ist).strftime("%Y-%m-%d %H:%M:%S IST") if job.next_run_time else None,
            }
            for job in jobs
        ]
    }



# ─── Error Logs ───────────────────────────────────────────────────────────────

@router.get("/error-logs")
async def get_error_logs(
    page: int = 1,
    per_page: int = 15,
    error_type: str = None,
    module: str = None,
    status_code: int = None,
    search: str = None,
    date_from: str = None,
    date_to: str = None,
    current_user: dict = Depends(_adm.require_admin)
):
    """Get paginated error logs with filters."""
    query = {}

    if error_type:
        query["error_type"] = error_type
    if module:
        query["module"] = {"$regex": module, "$options": "i"}
    if status_code:
        query["status_code"] = status_code
    if search:
        query["$or"] = [
            {"message": {"$regex": search, "$options": "i"}},
            {"endpoint": {"$regex": search, "$options": "i"}},
            {"user_name": {"$regex": search, "$options": "i"}},
            {"request_path": {"$regex": search, "$options": "i"}},
        ]
    if date_from or date_to:
        date_filter = {}
        if date_from:
            date_filter["$gte"] = date_from
        if date_to:
            date_filter["$lte"] = date_to + "T23:59:59"
        query["created_at"] = date_filter

    total = await _adm.db.error_logs.count_documents(query)
    skip = (page - 1) * per_page

    logs = await _adm.db.error_logs.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(per_page).to_list(per_page)

    return {
        "logs": logs,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
    }


@router.get("/error-logs/stats")
async def get_error_logs_stats(current_user: dict = Depends(_adm.require_admin)):
    """Get error log statistics."""
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%dT00:00:00")

    total_all = await _adm.db.error_logs.count_documents({})
    total_today = await _adm.db.error_logs.count_documents({"created_at": {"$gte": today_str}})
    total_server = await _adm.db.error_logs.count_documents({"error_type": "server_error"})
    total_client = await _adm.db.error_logs.count_documents({"error_type": "client_error"})
    total_validation = await _adm.db.error_logs.count_documents({"error_type": "validation_error"})
    total_unhandled = await _adm.db.error_logs.count_documents({"error_type": "unhandled_exception"})

    return {
        "total": total_all,
        "today": total_today,
        "by_type": {
            "server_error": total_server,
            "client_error": total_client,
            "validation_error": total_validation,
            "unhandled_exception": total_unhandled,
        }
    }


@router.delete("/error-logs")
async def clear_error_logs(current_user: dict = Depends(_adm.require_admin)):
    """Clear all error logs."""
    result = await _adm.db.error_logs.delete_many({})
    return {"message": f"Cleared {result.deleted_count} error logs"}


# ─── System Reset (Danger Zone) ───────────────────────────────────────────────

def _generate_reset_otp() -> str:
    import secrets
    return str(secrets.randbelow(900000) + 100000)


@router.post("/reset/request-otp")
async def request_system_reset_otp(current_user: dict = Depends(_adm.require_admin)):
    """Send a 6-digit OTP to admin email to authorize full data reset."""
    from services.email_service import get_email_service_async
    otp = _adm._generate_reset_otp()
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(minutes=10)).isoformat()
    await _adm.db.global_settings.update_one(
        {"type": "admin_reset_otp"},
        {"$set": {
            "type": "admin_reset_otp",
            "otp": otp,
            "admin_id": current_user["id"],
            "created_at": now.isoformat(),
            "expires_at": expires_at,
            "used": False,
        }},
        upsert=True
    )
    try:
        email_service = await get_email_service_async()
        await email_service.send_email(
            to_email=current_user["email"],
            subject="E-Bill Admin System Reset OTP",
            html=(
                "<p>A <strong>full system data reset</strong> has been requested for your E-Bill admin account.</p>"
                f"<p>Your reset OTP is: <strong style='font-size:1.5em;letter-spacing:4px'>{otp}</strong></p>"
                "<p>This code is valid for <strong>10 minutes</strong>.</p>"
                "<p style='color:red;'><strong>WARNING:</strong> This will permanently delete all operator, subscriber, "
                "invoice, wallet, and log data. Admin settings will NOT be affected.</p>"
                "<p>If you did not request this reset, please ignore this email.</p>"
            ),
            text=(
                f"Your E-Bill admin system reset OTP is: {otp}\n"
                "Valid for 10 minutes.\n"
                "WARNING: This will permanently delete all operator and related data.\n"
                "Do NOT share this code."
            ),
        )
    except Exception as e:
        await _adm.db.global_settings.delete_one({"type": "admin_reset_otp"})
        raise HTTPException(status_code=500, detail=f"Failed to send OTP email: {str(e)}")
    return {"message": f"Reset OTP sent to {current_user['email']}. Valid for 10 minutes."}


@router.post("/reset/execute")
async def execute_system_reset(data: SystemResetOTPRequest, current_user: dict = Depends(_adm.require_admin)):
    """Execute full data reset after OTP verification. Admin settings and accounts are preserved."""
    now = datetime.now(timezone.utc)
    otp_doc = await _adm.db.global_settings.find_one({"type": "admin_reset_otp"}, {"_id": 0})
    if not otp_doc:
        raise HTTPException(status_code=400, detail="No pending reset OTP. Request one first.")
    if otp_doc.get("used"):
        raise HTTPException(status_code=400, detail="OTP already used. Request a new one.")
    if otp_doc.get("admin_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="OTP belongs to a different admin session.")
    if now.isoformat() > otp_doc.get("expires_at", ""):
        raise HTTPException(status_code=400, detail="OTP has expired. Request a new one.")
    if otp_doc.get("otp") != data.otp.strip():
        raise HTTPException(status_code=400, detail="Invalid OTP.")

    await _adm.db.global_settings.update_one({"type": "admin_reset_otp"}, {"$set": {"used": True}})

    deleted_at = now.isoformat()
    reset_summary = {}

    # Soft-delete operator-owned records
    for col, filt, key in [
        ("operators", {}, "operators"),
        ("users", {"role": {"$in": ["operator", "staff"]}}, "users"),
        ("subscribers", {}, "subscribers"),
        ("operator_plans", {}, "plans"),
        ("invoices", {}, "invoices"),
        ("operator_expenses", {}, "operator_expenses"),
    ]:
        r = await _adm.db[col].update_many(filt, {"$set": {"deleted_at": deleted_at}})
        reset_summary[key] = r.modified_count

    # Hard-delete tenant config, wallet, support, comms, and transient data
    # Note: global_settings, saas_plans, addons, discount_codes, Meta whatsapp_templates,
    # backup archives, and platform payment gateways are preserved (admin-level settings)
    for col, key in [
        ("operator_wallets", "wallets"),
        ("wallet_transactions", "wallet_transactions"),
        ("invoice_settings", "invoice_settings"),
        ("operator_theme", "themes"),
        ("notification_queue", "notifications"),
        ("checkout_orders", "checkout_orders"),
        ("announcements", "announcements"),
        ("saas_payments", "saas_payments"),
        ("audit_logs", "audit_logs"),
        ("error_logs", "error_logs"),
        ("support_tickets", "support_tickets"),
        ("support_replies", "support_replies"),
        ("deleted_subscribers", "deleted_subscribers"),
        ("whatsapp_web_templates", "whatsapp_web_templates"),
        ("whatsapp_message_logs", "whatsapp_message_logs"),
        ("background_jobs", "background_jobs"),
        ("pending_registrations", "pending_registrations"),
        ("password_recovery", "password_recovery"),
    ]:
        res = await _adm.db[col].delete_many({})
        reset_summary[key] = res.deleted_count

    # Only delete operator-specific payment gateway configs, preserve platform-level gateways
    pg_result = await _adm.db.payment_gateways.delete_many({"operator_id": {"$exists": True, "$ne": None}})
    reset_summary["payment_gateways"] = pg_result.deleted_count

    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "delete", "system_reset",
        None,
        {"reset_summary": reset_summary},
        ip_address=current_user.get("_ip_address")
    )
    return {
        "message": "System reset complete. All operator data removed. Admin settings preserved.",
        "summary": reset_summary,
    }


