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
async def create_staff(data: StaffCreate, current_user: dict = Depends(_op.require_operator)):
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
        "password": _op.hash_password(data.password), "role": "staff",
        "permissions": data.permissions, "operator_id": current_user["operator_id"],
        "status": "active", "created_at": now.isoformat(),
        "updated_at": now.isoformat(), "deleted_at": None
    }
    await _op.db.users.insert_one(user)
    return StaffResponse(
        id=user_id, name=data.name, email=data.email, phone=data.phone,
        role="staff", permissions=data.permissions,
        operator_id=current_user["operator_id"], status="active", created_at=now
    )


@router.put("/staff/{staff_id}", response_model=StaffResponse)
async def update_staff(staff_id: str, data: StaffUpdate, current_user: dict = Depends(_op.require_operator)):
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
        else:
            update_doc[key] = value

    await _op.db.users.update_one({"id": staff_id}, {"$set": update_doc})
    
    updated = await _op.db.users.find_one({"id": staff_id})
    return StaffResponse(
        id=updated["id"],
        name=updated["name"],
        email=updated["email"],
        phone=updated.get("phone"),
        role=updated["role"],
        permissions=updated.get("permissions", []),
        operator_id=updated["operator_id"],
        status=updated.get("status", "active"),
        created_at=datetime.fromisoformat(updated["created_at"])
    )


@router.get("/staff", response_model=List[StaffResponse])
async def get_staff(current_user: dict = Depends(_op.require_operator)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator staff")
    staff = await _op.db.users.find(
        {"operator_id": current_user["operator_id"], "role": "staff", "deleted_at": None},
        {"_id": 0, "password": 0}
    ).to_list(100)
    return [StaffResponse(**{**s, "permissions": s.get("permissions", []),
                             "created_at": datetime.fromisoformat(s["created_at"])}) for s in staff]


@router.delete("/staff/{staff_id}")
async def delete_staff(staff_id: str, current_user: dict = Depends(_op.require_operator_no_staff)):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    result = await _op.db.users.update_one(
        {"id": staff_id, "operator_id": current_user["operator_id"], "role": "staff", "deleted_at": None},
        {"$set": {"deleted_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Staff not found")
    return {"message": "Staff deleted"}


# ─── Payment Gateway ────────────────────────────────────────────────────────

@router.post("/payment-gateway")
async def configure_payment_gateway(data: PaymentGatewayConfig, current_user: dict = Depends(_op.require_operator)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot configure operator payment gateway")
    raise HTTPException(status_code=403, detail="Payment gateway keys are managed by admin. Please contact admin for updates.")


@router.get("/payment-gateway")
async def get_payment_gateway(current_user: dict = Depends(_op.require_operator)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator payment gateway")
    gateway = await _op.db.payment_gateways.find_one(
        {"operator_id": current_user["operator_id"]}, {"_id": 0, "api_secret": 0}
    )
    if not gateway:
        return {"configured": False}
    return {
        "configured": True, "gateway_type": gateway["gateway_type"],
        "api_key": gateway["api_key"][:8] + "****", "is_active": gateway.get("is_active", False)
    }


