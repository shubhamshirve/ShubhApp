"""Admin operator lifecycle, impersonation, and subscriber ID migration."""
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

# ─── Operators ───────────────────────────────────────────────────────────────

@router.get("/operators", response_model=List[OperatorResponse])
async def get_operators(current_user: dict = Depends(_adm.require_admin)):
    ops = await _adm.db.operators.find({"deleted_at": None}, {"_id": 0}).to_list(1000)
    result = []
    for o in ops:
        subscriber_count = await _adm.db.subscribers.count_documents(
            {"operator_id": o["id"], "deleted_at": None}
        )
        o["subscriber_count"] = subscriber_count
        result.append(_adm._parse_operator(o))
    return result


@router.get("/operators/{operator_id}", response_model=OperatorResponse)
async def get_operator(operator_id: str, current_user: dict = Depends(_adm.require_admin)):
    op = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not op:
        raise HTTPException(status_code=404, detail="Operator not found")
    return _adm._parse_operator(op)


@router.put("/operators/{operator_id}", response_model=OperatorResponse)
async def update_operator(operator_id: str, data: OperatorUpdate, current_user: dict = Depends(_adm.require_admin)):
    existing = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Operator not found")
    update_data = {k: v for k, v in data.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    await _adm.db.operators.update_one({"id": operator_id}, {"$set": update_data})
    updated = await _adm.db.operators.find_one({"id": operator_id}, {"_id": 0})
    return _adm._parse_operator(updated)


@router.post("/operators/create", response_model=OperatorResponse)
async def create_operator_manually(data: AdminOperatorCreate, current_user: dict = Depends(_adm.require_admin)):
    """Manually create operator — no trial, direct plan assignment."""
    existing = await _adm.db.users.find_one({"email": data.email, "deleted_at": None})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    plan = await _adm.db.saas_plans.find_one({"id": data.saas_plan_id, "deleted_at": None}, {"_id": 0})
    if not plan:
        raise HTTPException(status_code=404, detail="SaaS plan not found")

    now = datetime.now(timezone.utc)
    operator_id = _adm.generate_id()
    user_id = _adm.generate_id()
    subscription_ends_at = (now + timedelta(days=30 * data.subscription_months)).isoformat()
    referral_code = await _adm.generate_unique_referral_code(_adm.db)

    operator = {
        "id": operator_id, "company_name": data.company_name, "owner_name": data.owner_name,
        "email": data.email, "phone": data.phone, "business_type": data.business_type,
        "gst_number": data.gst_number, "pan_number": data.pan_number, "address": data.address,
        "charge_gst": data.charge_gst, "bank_account_name": data.bank_account_name,
        "bank_account_number": data.bank_account_number, "bank_ifsc": data.bank_ifsc,
        "bank_name": data.bank_name, "status": data.status, "saas_plan_id": data.saas_plan_id,
        "saas_plan_name": plan["name"], "trial_ends_at": None,
        "subscription_ends_at": subscription_ends_at if data.status == "active" else None,
        "referral_code": referral_code,
        "referred_by_code": None,
        "referral_discount_eligible": False,
        "referral_discount_used": False,
        "is_read_only": False, "created_at": now.isoformat(),
        "updated_at": now.isoformat(), "deleted_at": None
    }
    await _adm.db.operators.insert_one(operator)

    # Initialize wallet according to plan amount (monthly_price)
    await _adm.get_or_create_wallet(operator_id)
    if plan.get("monthly_price", 0) > 0:
        await _adm.credit_wallet(
            operator_id=operator_id,
            amount=plan["monthly_price"],
            description=f"Initial balance from {plan['name']} plan",
            tx_type="admin_credit"
        )

    user = {
        "id": user_id, "email": data.email, "name": data.owner_name, "phone": data.phone,
        "password": _adm.hash_password(data.password), "role": "operator",
        "operator_id": operator_id, "status": "active",
        "active_session_id": _adm.generate_id(),
        "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None
    }
    await _adm.db.users.insert_one(user)

    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "create", "operators", None,
        {"company_name": data.company_name, "email": data.email, "plan": plan["name"]},
        ip_address=current_user.get("_ip_address")
    )
    return OperatorResponse(**{
        **operator, "created_at": now, "trial_ends_at": None,
        "subscription_ends_at": datetime.fromisoformat(subscription_ends_at) if data.status == "active" else None
    })


@router.post("/operators/{operator_id}/extend-subscription")
async def extend_operator_subscription(
    operator_id: str, data: ExtendSubscriptionRequest,
    current_user: dict = Depends(_adm.require_admin)
):
    operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    now = datetime.now(timezone.utc)
    if data.custom_date:
        new_expiry = data.custom_date
    elif data.months:
        current_expiry = operator.get("subscription_ends_at")
        base_date = now
        if current_expiry:
            base_date = datetime.fromisoformat(current_expiry)
            if base_date < now:
                base_date = now
        new_expiry = (base_date + timedelta(days=30 * data.months)).isoformat()
    else:
        raise HTTPException(status_code=400, detail="Either months or custom_date must be provided")

    await _adm.db.operators.update_one(
        {"id": operator_id},
        {"$set": {"subscription_ends_at": new_expiry, "status": "active",
                  "is_read_only": False, "updated_at": now.isoformat()}}
    )
    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "extend_subscription", "operators",
        {"old_expiry": operator.get("subscription_ends_at")},
        {"new_expiry": new_expiry, "months": data.months},
        ip_address=current_user.get("_ip_address")
    )
    return {"message": "Subscription extended successfully", "new_expiry_date": new_expiry, "operator_id": operator_id}


@router.delete("/operators/{operator_id}")
async def delete_operator(operator_id: str, current_user: dict = Depends(_adm.require_admin)):
    operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    now = datetime.now(timezone.utc)
    deleted_at = now.isoformat()

    # ── Soft-delete relational records ─────────────────────────────────────
    await _adm.db.operators.update_one({"id": operator_id}, {"$set": {"deleted_at": deleted_at, "updated_at": deleted_at}})
    await _adm.db.users.update_many({"operator_id": operator_id, "deleted_at": None}, {"$set": {"deleted_at": deleted_at, "updated_at": deleted_at}})
    await _adm.db.subscribers.update_many({"operator_id": operator_id, "deleted_at": None}, {"$set": {"deleted_at": deleted_at, "updated_at": deleted_at}})
    await _adm.db.deleted_subscribers.delete_many({"operator_id": operator_id})
    await _adm.db.operator_plans.update_many({"operator_id": operator_id, "deleted_at": None}, {"$set": {"deleted_at": deleted_at, "updated_at": deleted_at}})
    await _adm.db.invoices.update_many({"operator_id": operator_id, "deleted_at": None}, {"$set": {"deleted_at": deleted_at, "updated_at": deleted_at}})
    await _adm.db.operator_expenses.update_many({"operator_id": operator_id, "deleted_at": None}, {"$set": {"deleted_at": deleted_at, "updated_at": deleted_at}})

    # ── Hard-delete config & wallet data ───────────────────────────────────
    await _adm.db.operator_wallets.delete_many({"operator_id": operator_id})
    await _adm.db.wallet_transactions.delete_many({"operator_id": operator_id})
    await _adm.db.payment_gateways.delete_many({"operator_id": operator_id})
    await _adm.db.invoice_settings.delete_many({"operator_id": operator_id})
    await _adm.db.operator_theme.delete_many({"operator_id": operator_id})
    await _adm.db.notification_queue.delete_many({"operator_id": operator_id})
    await _adm.db.checkout_orders.delete_many({"operator_id": operator_id})
    await _adm.db.whatsapp_message_logs.delete_many({"operator_id": operator_id})
    await _adm.db.announcements.delete_many({"operator_id": operator_id})
    await _adm.db.saas_payments.delete_many({"operator_id": operator_id})
    await _adm.db.whatsapp_web_templates.delete_many({"operator_id": operator_id})
    await _adm.db.support_tickets.delete_many({"operator_id": operator_id})
    await _adm.db.support_replies.delete_many({"operator_id": operator_id})
    await _adm.db.background_jobs.delete_many({"operator_id": operator_id})

    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "delete", "operators",
        {"company_name": operator["company_name"], "email": operator["email"]},
        {"deleted_at": deleted_at},
        ip_address=current_user.get("_ip_address")
    )
    return {"message": "Operator and all related data deleted successfully",
            "operator_id": operator_id, "company_name": operator["company_name"]}


@router.post("/operators/{operator_id}/assign-plan")
async def assign_plan_to_operator(
    operator_id: str, plan_id: str = Query(...), current_user: dict = Depends(_adm.require_admin)
):
    operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    plan = await _adm.db.saas_plans.find_one({"id": plan_id, "deleted_at": None}, {"_id": 0})
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    now = datetime.now(timezone.utc)
    await _adm.db.operators.update_one({"id": operator_id}, {"$set": {
        "saas_plan_id": plan_id, "saas_plan_name": plan["name"],
        "status": "active",
        "subscription_ends_at": (now + timedelta(days=30)).isoformat(),
        "is_read_only": False, "updated_at": now.isoformat()
    }})
    return {"message": "Plan assigned successfully"}


@router.post("/operators/{operator_id}/suspend")
async def suspend_operator(operator_id: str, current_user: dict = Depends(_adm.require_admin)):
    result = await _adm.db.operators.update_one(
        {"id": operator_id, "deleted_at": None},
        {"$set": {"status": "suspended", "is_read_only": True, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Operator not found")
    return {"message": "Operator suspended"}


@router.post("/operators/{operator_id}/activate")
async def activate_operator(operator_id: str, current_user: dict = Depends(_adm.require_admin)):
    result = await _adm.db.operators.update_one(
        {"id": operator_id, "deleted_at": None},
        {"$set": {"status": "active", "is_read_only": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Operator not found")
    return {"message": "Operator activated"}


@router.post("/operators/{operator_id}/impersonate")
async def impersonate_operator(operator_id: str, response: Response, current_user: dict = Depends(_adm.require_admin)):
    operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    user = await _adm.db.users.find_one({"operator_id": operator_id, "role": "operator", "deleted_at": None}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="Operator user not found")
        
    settings = await _adm.db.global_settings.find_one({"type": "platform"}) or {}
    # SEC-12: Cap impersonation sessions strictly to 30 minutes (0.5 hours)
    impersonation_hours = min(float(settings.get("session_timeout_hours", 24.0)), 30.0 / 60.0)
    impersonation_max_age = int(round(impersonation_hours * 3600))
    token = _adm.create_token({
        "id": user["id"], "email": user["email"], "role": "operator",
        "operator_id": operator_id, "impersonated_by": current_user["id"]
    }, expiration_hours=impersonation_hours)
    
    # Set httpOnly cookie for impersonation
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=impersonation_max_age,
        path="/"
    )
    
    return {
        "access_token": token, "token_type": "bearer",
        "expires_in": impersonation_max_age,
        "operator": {"id": operator_id, "company_name": operator["company_name"], "owner_name": operator.get("owner_name", "")}
    }


@router.post("/return-from-impersonate")
async def return_from_impersonate(response: Response, current_user: dict = Depends(_adm.get_current_user)):
    impersonated_by = current_user.get("impersonated_by")
    if not impersonated_by:
        raise HTTPException(status_code=400, detail="Not impersonating any operator")
    admin_user = await _adm.db.users.find_one({"id": impersonated_by, "role": "admin", "deleted_at": None}, {"_id": 0})
    if not admin_user:
        raise HTTPException(status_code=404, detail="Admin user not found")
        
    settings = await _adm.db.global_settings.find_one({"type": "platform"}) or {}
    timeout = float(settings.get("session_timeout_hours", 24.0))
    session_id = _adm.generate_id()
    await _adm.db.users.update_one(
        {"id": admin_user["id"]},
        {"$set": {"active_session_id": session_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    token = _adm.create_token(
        {"id": admin_user["id"], "email": admin_user["email"], "role": "admin", "session_id": session_id},
        expiration_hours=timeout,
    )
    
    # Set httpOnly cookie for admin return
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=int(timeout * 3600),
        path="/"
    )
    
    return {"access_token": token, "token_type": "bearer"}


class AdminChangePasswordRequest(SanitizedModel):
    _unsanitized_fields = {"new_password"}
    new_password: str


@router.put("/operators/{operator_id}/change-password")
async def admin_change_operator_password(
    operator_id: str,
    data: AdminChangePasswordRequest,
    current_user: dict = Depends(_adm.require_admin)
):
    """Admin can reset an operator's password."""
    operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    user = await _adm.db.users.find_one({"operator_id": operator_id, "role": "operator", "deleted_at": None}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="Operator user account not found")

    if len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    new_hashed = _adm.hash_password(data.new_password)
    await _adm.db.users.update_one(
        {"id": user["id"]},
        {"$set": {
            "password": new_hashed,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "active_session_id": _adm.generate_id(),
        }}
    )

    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "password_reset", "operator", {"operator_id": operator_id}, {"operator_name": operator.get("company_name")},
        ip_address=current_user.get("_ip_address")
    )

    return {"message": f"Password changed successfully for {operator.get('company_name')}"}


# ─────────────────────────────────────────────────────────────────────────────
# Subscriber ID Migration  (UUID → EB-format)
# ─────────────────────────────────────────────────────────────────────────────
import re as _re

_UUID_PATTERN = _re.compile(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
    _re.IGNORECASE,
)


@router.get("/migrate-subscriber-ids/preview")
async def preview_subscriber_id_migration(
    current_user: dict = Depends(_adm.require_admin),
):
    """
    Dry-run: list all subscribers whose IDs are still in UUID format.
    Shows what the new EB-format IDs would look like — no data is changed.
    """
    import secrets, string
    all_subs = await _adm.db.subscribers.find(
        {}, {"_id": 0, "id": 1, "name": 1, "operator_id": 1}
    ).to_list(None)

    uuid_subs = [s for s in all_subs if _UUID_PATTERN.match(s.get("id", ""))]

    preview = []
    for sub in uuid_subs:
        # Generate a sample new ID for preview (not stored)
        suffix = "".join(
            secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8)
        )
        preview.append({
            "name":       sub.get("name", ""),
            "old_id":     sub["id"],
            "new_id":     f"EB{suffix}",
            "operator_id": sub.get("operator_id", ""),
        })

    return {
        "total_subscribers":  len(all_subs),
        "need_migration":     len(uuid_subs),
        "already_eb_format":  len(all_subs) - len(uuid_subs),
        "preview":            preview,
    }


@router.post("/migrate-subscriber-ids")
async def run_subscriber_id_migration(
    current_user: dict = Depends(_adm.require_admin),
):
    """
    Live migration: rename all UUID-format subscriber IDs to short EB-format IDs.
    Updates:
      - subscribers.id
      - invoices.subscriber_id

    Safe to run multiple times — only processes subscribers with UUID-format IDs.
    """
    all_subs  = await _adm.db.subscribers.find({}, {"_id": 0, "id": 1, "name": 1}).to_list(None)
    uuid_subs = [s for s in all_subs if _UUID_PATTERN.match(s.get("id", ""))]

    if not uuid_subs:
        return {
            "status":   "no_op",
            "message":  "All subscriber IDs are already in EB-format. Nothing to migrate.",
            "migrated": 0,
            "errors":   [],
        }

    migrated = 0
    errors   = []
    mapping  = []

    for sub in uuid_subs:
        old_id = sub["id"]
        name   = sub.get("name", "unknown")
        try:
            new_id = await _adm.generate_subscriber_id(_adm.db)

            # 1 — Update subscriber record
            await _adm.db.subscribers.update_one(
                {"id": old_id}, {"$set": {"id": new_id}}
            )

            # 2 — Update all invoices referencing this subscriber
            inv_res = await _adm.db.invoices.update_many(
                {"subscriber_id": old_id}, {"$set": {"subscriber_id": new_id}}
            )

            mapping.append({
                "name":             name,
                "old_id":           old_id,
                "new_id":           new_id,
                "invoices_updated": inv_res.modified_count,
            })
            migrated += 1

        except Exception as exc:
            errors.append({"subscriber_id": old_id, "name": name, "error": str(exc)})

    return {
        "status":   "done",
        "migrated": migrated,
        "errors":   errors,
        "mapping":  mapping,
    }
