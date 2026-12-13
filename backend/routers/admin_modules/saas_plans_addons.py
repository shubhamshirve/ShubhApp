"""Admin SaaS plans, addons, and discount codes."""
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

# ─── SaaS Plans ──────────────────────────────────────────────────────────────

@router.post("/saas-plans", response_model=SaaSPlanResponse)
async def create_saas_plan(data: SaaSPlanCreate, current_user: dict = Depends(_adm.require_admin)):
    now = datetime.now(timezone.utc)
    plan = {
        "id": _adm.generate_id(), "name": data.name,
        "monthly_price": data.monthly_price,
        "per_invoice_price": data.per_invoice_price,
        "max_subscribers": data.max_subscribers,
        "max_staff": data.max_staff,
        "included_addons": data.included_addons,
        "gst_applicable": False,  # GST inclusive pricing
        "trial_enabled": False, "trial_days": 0,
        "status": "active", "created_at": now.isoformat(),
        "updated_at": now.isoformat(), "deleted_at": None,
    }
    await _adm.db.saas_plans.insert_one(plan)
    await _adm.log_audit(current_user["id"], current_user["name"], current_user["role"],
                    "create", "saas_plans", None, {"name": data.name, "monthly_price": data.monthly_price},
                    ip_address=current_user.get("_ip_address"))
    return SaaSPlanResponse(**{**plan, "created_at": now})


@router.get("/saas-plans", response_model=List[SaaSPlanResponse])
async def get_saas_plans(current_user: dict = Depends(_adm.require_admin)):
    plans = await _adm.db.saas_plans.find({"deleted_at": None}, {"_id": 0}).to_list(100)
    return [SaaSPlanResponse(**{**p, "created_at": datetime.fromisoformat(p["created_at"])}) for p in plans]


@router.put("/saas-plans/{plan_id}", response_model=SaaSPlanResponse)
async def update_saas_plan(plan_id: str, data: SaaSPlanCreate, current_user: dict = Depends(_adm.require_admin)):
    existing = await _adm.db.saas_plans.find_one({"id": plan_id, "deleted_at": None}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Plan not found")
    now = datetime.now(timezone.utc)
    update_data = {
        "name": data.name,
        "monthly_price": data.monthly_price,
        "per_invoice_price": data.per_invoice_price,
        "max_subscribers": data.max_subscribers,
        "max_staff": data.max_staff,
        "included_addons": data.included_addons,
        "gst_applicable": False,
        "updated_at": now.isoformat(),
    }
    await _adm.db.saas_plans.update_one({"id": plan_id}, {"$set": update_data})
    updated = await _adm.db.saas_plans.find_one({"id": plan_id}, {"_id": 0})
    return SaaSPlanResponse(**{**updated, "created_at": datetime.fromisoformat(updated["created_at"])})


@router.delete("/saas-plans/{plan_id}")
async def delete_saas_plan(plan_id: str, current_user: dict = Depends(_adm.require_admin)):
    result = await _adm.db.saas_plans.update_one(
        {"id": plan_id, "deleted_at": None},
        {"$set": {"deleted_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Plan not found")
    return {"message": "Plan deleted successfully"}


# ─── Addons ──────────────────────────────────────────────────────────────────

@router.post("/addons")
async def create_addon(data: AddonCreate, current_user: dict = Depends(_adm.require_admin)):
    now = datetime.now(timezone.utc)
    addon = {
        "id": _adm.generate_id(), "name": data.name, "code": data.code,
        "price": data.price, "description": data.description,
        "status": "active", "created_at": now.isoformat(), "deleted_at": None
    }
    await _adm.db.addons.insert_one(addon)
    addon.pop("_id", None)
    return addon


@router.get("/addons")
async def get_addons(current_user: dict = Depends(_adm.require_admin)):
    addons = await _adm.db.addons.find({"deleted_at": None}, {"_id": 0}).to_list(100)
    return addons


@router.put("/addons/{addon_id}")
async def update_addon(addon_id: str, data: AddonCreate, current_user: dict = Depends(_adm.require_admin)):
    existing = await _adm.db.addons.find_one({"id": addon_id, "deleted_at": None}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Addon not found")
    now = datetime.now(timezone.utc)
    await _adm.db.addons.update_one({"id": addon_id}, {"$set": {
        "name": data.name, "price": data.price,
        "description": data.description, "updated_at": now.isoformat()
    }})
    updated = await _adm.db.addons.find_one({"id": addon_id}, {"_id": 0})
    return updated


@router.delete("/addons/{addon_id}")
async def delete_addon(addon_id: str, current_user: dict = Depends(_adm.require_admin)):
    now = datetime.now(timezone.utc)
    result = await _adm.db.addons.update_one(
        {"id": addon_id, "deleted_at": None},
        {"$set": {"deleted_at": now.isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Addon not found")
    await _adm.log_audit(current_user["id"], current_user["name"], current_user["role"],
                    "delete", "addons", {"addon_id": addon_id}, {},
                    ip_address=current_user.get("_ip_address"))
    return {"message": "Addon deleted"}


@router.post("/operators/{operator_id}/addons/{addon_code}")
async def assign_addon_to_operator(
    operator_id: str, addon_code: str, current_user: dict = Depends(_adm.require_admin)
):
    addon = await _adm.db.addons.find_one({"code": addon_code, "deleted_at": None}, {"_id": 0})
    if not addon:
        raise HTTPException(status_code=404, detail="Addon not found")
    operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    now = datetime.now(timezone.utc)
    existing_addons = operator.get("active_addons") or []
    if addon_code not in existing_addons:
        existing_addons.append(addon_code)
    # Set addon expiry = operator's current subscription_ends_at
    addon_expiry = operator.get("addon_expiry") or {}
    expiry_date = operator.get("subscription_ends_at") or now.isoformat()
    addon_expiry[addon_code] = expiry_date
    update_fields = {"active_addons": existing_addons, "addon_expiry": addon_expiry, "updated_at": now.isoformat()}
    # When staff_management addon is assigned, set max_staff override to 5
    if addon_code == "staff_management":
        update_fields["max_staff"] = 5
    await _adm.db.operators.update_one(
        {"id": operator_id},
        {"$set": update_fields}
    )
    return {"message": f"Addon '{addon['name']}' assigned to operator"}


# ─── Discount Codes ──────────────────────────────────────────────────────────

@router.get("/discount-codes", response_model=List[DiscountCodeResponse])
async def list_discount_codes(current_user: dict = Depends(_adm.require_admin)):
    codes = await _adm.db.discount_codes.find({"deleted_at": None}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return [
        DiscountCodeResponse(**{**c, "created_at": datetime.fromisoformat(c["created_at"])})
        for c in codes
    ]


@router.post("/discount-codes", response_model=DiscountCodeResponse)
async def create_discount_code(data: DiscountCodeCreate, current_user: dict = Depends(_adm.require_admin)):
    existing = await _adm.db.discount_codes.find_one({"code": data.code.upper(), "deleted_at": None})
    if existing:
        raise HTTPException(status_code=400, detail="Discount code already exists")
    now = datetime.now(timezone.utc)
    doc = {
        "id": _adm.generate_id(),
        "code": data.code.upper(),
        "description": data.description,
        "discount_type": data.discount_type,
        "discount_value": data.discount_value,
        "expiry_date": data.expiry_date,
        "max_redemptions": data.max_redemptions,
        "used_count": 0,
        "is_active": data.is_active,
        "created_by": current_user.get("id", ""),
        "created_at": now.isoformat(),
        "deleted_at": None,
    }
    await _adm.db.discount_codes.insert_one(doc)
    doc.pop("_id", None)
    return DiscountCodeResponse(**{**doc, "created_at": now})


@router.patch("/discount-codes/{code_id}/toggle")
async def toggle_discount_code(code_id: str, current_user: dict = Depends(_adm.require_admin)):
    doc = await _adm.db.discount_codes.find_one({"id": code_id, "deleted_at": None}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Discount code not found")
    new_state = not doc.get("is_active", True)
    await _adm.db.discount_codes.update_one({"id": code_id}, {"$set": {"is_active": new_state}})
    return {"message": f"Discount code {'activated' if new_state else 'deactivated'}", "is_active": new_state}


@router.delete("/discount-codes/{code_id}")
async def delete_discount_code(code_id: str, current_user: dict = Depends(_adm.require_admin)):
    result = await _adm.db.discount_codes.update_one(
        {"id": code_id, "deleted_at": None},
        {"$set": {"deleted_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Discount code not found")
    return {"message": "Discount code deleted"}


