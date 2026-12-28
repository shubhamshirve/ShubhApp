"""Operator staff management and payment gateway settings."""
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

# ─── Staff ────────────────────────────────────────────────────────────────────

@router.post("/staff", response_model=StaffResponse)
async def create_staff(data: StaffCreate, current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot create staff")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if operator:
        # Block staff creation on trial plan with a clear message
        if operator.get("status") == "trial":
            raise HTTPException(status_code=403, detail="Please subscribe to use this feature.")
        # Use operator-level max_staff override (set when staff_management addon is assigned)
        # falling back to the SaaS plan's max_staff
        operator_max_staff = operator.get("max_staff")
        if operator_max_staff is None:
            plan = await _op.db.saas_plans.find_one({"id": operator.get("saas_plan_id"), "deleted_at": None}, {"_id": 0})
            operator_max_staff = plan["max_staff"] if plan else 0
        current_count = await _op.db.users.count_documents(
            {"operator_id": current_user["operator_id"], "role": "staff", "deleted_at": None}
        )
        if current_count >= operator_max_staff:
            raise HTTPException(status_code=403, detail=f"Staff limit ({operator_max_staff}) reached")
    existing = await _op.db.users.find_one({"email": data.email, "deleted_at": None})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    now = datetime.now(timezone.utc)
    user_id = _op.generate_id()
    user = {
        "id": user_id, "email": data.email, "name": data.name, "phone": data.phone,
        "salary": round(float(data.salary or 0.0), 2),
        "password": _op.hash_password(data.password), "role": "staff",
        "permissions": data.permissions, "operator_id": current_user["operator_id"],
        "status": "active", "created_at": now.isoformat(),
        "updated_at": now.isoformat(), "deleted_at": None
    }
    await _op.db.users.insert_one(user)
    from services.expense_service import sync_staff_monthly_salary_for_member
    await sync_staff_monthly_salary_for_member(_op.db, current_user["operator_id"], user, now_utc=now)
    return StaffResponse(
        id=user_id, name=data.name, email=data.email, phone=data.phone,
        salary=user["salary"], role="staff", permissions=data.permissions,
        operator_id=current_user["operator_id"], status="active", created_at=now
    )


@router.put("/staff/{staff_id}", response_model=StaffResponse)
async def update_staff(staff_id: str, data: StaffUpdate, current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot update staff")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    existing = await _op.db.users.find_one({
        "id": staff_id, 
        "operator_id": current_user["operator_id"], 
        "role": "staff", 
        "deleted_at": None
    })
    if not existing:
        raise HTTPException(status_code=404, detail="Staff not found")

    if data.email and data.email != existing.get("email"):
        email_check = await _op.db.users.find_one({"email": data.email, "deleted_at": None})
        if email_check:
            raise HTTPException(status_code=400, detail="Email already registered")

    update_doc = {"updated_at": datetime.now(timezone.utc).isoformat()}
    dump_data = data.model_dump(exclude_unset=True)
    
    for key, value in dump_data.items():
        if key == "password":
            if value:
                update_doc[key] = _op.hash_password(value)
        elif key == "salary" and value is not None:
            update_doc[key] = round(float(value), 2)
        else:
            update_doc[key] = value

    await _op.db.users.update_one({"id": staff_id}, {"$set": update_doc})

    updated = await _op.db.users.find_one({"id": staff_id})
    from services.expense_service import sync_staff_monthly_salary_for_member
    await sync_staff_monthly_salary_for_member(_op.db, current_user["operator_id"], updated)
    return StaffResponse(
        id=updated["id"],
        name=updated["name"],
        email=updated["email"],
        phone=updated.get("phone"),
        salary=round(float(updated.get("salary") or 0.0), 2),
        role=updated["role"],
        permissions=updated.get("permissions", []),
        operator_id=updated["operator_id"],
        status=updated.get("status", "active"),
        created_at=datetime.fromisoformat(updated["created_at"])
    )


@router.get("/staff", response_model=List[StaffResponse])
async def get_staff(current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator staff")
    staff = await _op.db.users.find(
        {"operator_id": current_user["operator_id"], "role": "staff", "deleted_at": None},
        {"_id": 0, "password": 0}
    ).to_list(100)
    return [StaffResponse(**{
        **s,
        "salary": round(float(s.get("salary") or 0.0), 2),
        "permissions": s.get("permissions", []),
        "created_at": datetime.fromisoformat(s["created_at"]),
    }) for s in staff]


@router.delete("/staff/{staff_id}")
async def delete_staff(staff_id: str, current_user: dict = Depends(_op.require_operator_no_staff)):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    existing = await _op.db.users.find_one(
        {"id": staff_id, "operator_id": current_user["operator_id"], "role": "staff", "deleted_at": None},
        {"_id": 0, "password": 0},
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Staff not found")
    await _op.db.users.update_one(
        {"id": staff_id, "operator_id": current_user["operator_id"], "role": "staff", "deleted_at": None},
        {"$set": {"deleted_at": now_iso, "updated_at": now_iso}}
    )
    from services.expense_service import sync_staff_monthly_salary_for_member
    await sync_staff_monthly_salary_for_member(
        _op.db, current_user["operator_id"], {**existing, "status": "inactive"}, now_utc=now
    )
    return {"message": "Staff deleted"}


# ─── Payment Gateway ────────────────────────────────────────────────────────

@router.post("/payment-gateway")
async def configure_payment_gateway(data: PaymentGatewayConfig, current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot configure operator payment gateway")
    raise HTTPException(status_code=403, detail="Payment gateway keys are managed by admin. Please contact admin for updates.")


@router.get("/payment-gateway")
async def get_payment_gateway(current_user: dict = Depends(_op.require_any_staff_permission("view_invoices", "manage_invoices"))):
    from services.payment_gateway_service import list_operator_payment_gateways, normalize_gateway_type

    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator payment gateway")

    is_staff = current_user.get("role") == "staff"
    op_id = current_user["operator_id"]
    gateways = await list_operator_payment_gateways(_op.db, op_id, allow_platform_fallback=True)
    inv_settings = None
    if hasattr(_op.db, "invoice_settings"):
        inv_settings = await _op.db.invoice_settings.find_one(
            {"operator_id": op_id},
            {"_id": 0, "preferred_payment_gateway": 1},
        )
    preferred = (
        normalize_gateway_type(inv_settings["preferred_payment_gateway"])
        if inv_settings and inv_settings.get("preferred_payment_gateway")
        else None
    )

    masked_gateways = [
        {
            "id": g.get("id"),
            "gateway_type": g["gateway_type"],
            **({} if is_staff else {"api_key": (g["api_key"][:8] + "****") if g.get("api_key") else "****"}),
            "is_active": bool(g.get("is_active", True)),
            "source": g.get("source", "operator"),
        }
        for g in gateways
    ]
    if not masked_gateways:
        return {"configured": False, "gateways": [], "preferred_payment_gateway": preferred}

    primary = masked_gateways[0]
    res = {
        "configured": True,
        "gateway_type": primary["gateway_type"],
        "is_active": primary["is_active"],
        "preferred_payment_gateway": preferred,
        "gateways": masked_gateways,
    }
    if not is_staff:
        res["api_key"] = primary.get("api_key")
    return res


class _GatewayPreferencePayload(BaseModel):
    preferred_payment_gateway: Optional[str] = None


@router.put("/payment-gateway/preference")
async def update_payment_gateway_preference(
    data: _GatewayPreferencePayload,
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    from services.payment_gateway_service import list_operator_payment_gateways, normalize_gateway_type

    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot update operator payment gateway preference")
    op_id = current_user["operator_id"]
    if await _op.check_operator_read_only(op_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    pref = normalize_gateway_type(data.preferred_payment_gateway) if data.preferred_payment_gateway else None
    if pref:
        available = await list_operator_payment_gateways(_op.db, op_id, allow_platform_fallback=True)
        available_types = {g["gateway_type"] for g in available}
        if pref not in available_types:
            raise HTTPException(
                status_code=400,
                detail=f"Payment gateway '{pref}' is not enabled or configured for your account",
            )

    now = datetime.now(timezone.utc)
    await _op.db.invoice_settings.update_one(
        {"operator_id": op_id},
        {"$set": {"preferred_payment_gateway": pref, "updated_at": now.isoformat()}},
        upsert=True,
    )
    return {"preferred_payment_gateway": pref}


