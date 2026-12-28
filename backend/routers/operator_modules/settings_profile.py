"""Operator features, profile, invoice settings, WhatsApp Web templates, and theme settings."""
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

# ─── Features endpoint ────────────────────────────────────────────────────────

@router.get("/features")
async def get_operator_features(current_user: dict = Depends(_op.require_operator)):
    """Return which addon features are active for this operator."""
    if current_user["role"] == "admin":
        return {code: True for code in [
            "audit_log", "payment_gateway",
            "announcement", "whatsapp_notifications",
            "staff_management"
        ]}
    operator_id = current_user["operator_id"]
    addon_codes = [
        "audit_log", "payment_gateway",
        "announcement", "whatsapp_notifications",
        "staff_management"
    ]
    result = {code: await _op._has_addon(operator_id, code) for code in addon_codes}
    return result


@router.get("/profile", response_model=OperatorResponse)
async def get_operator_profile(current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin users don't have operator profile")
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    return _op._parse_operator(operator)


@router.put("/profile", response_model=OperatorResponse)
async def update_operator_profile(data: OperatorUpdate, current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin users don't have operator profile")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode. Please renew subscription.")

    raw = data.model_dump()
    explicitly_set = data.model_fields_set  # fields actually sent in request body

    # Build update: only include fields that were explicitly sent
    update_data = {}
    for k, v in raw.items():
        if k in explicitly_set:
            update_data[k] = v  # could be None (for clearing), or a real value

    update_data.pop("status", None)

    # GST validation: cannot enable charge_gst without a valid GST number
    if update_data.get("charge_gst") is True:
        # Check if a valid gst_number will exist after this update
        new_gst = update_data.get("gst_number") if "gst_number" in update_data else None
        if new_gst:
            pass  # new valid GST provided in this update
        elif "gst_number" in update_data and not new_gst:
            # Explicitly clearing gst_number while enabling GST - not allowed
            raise HTTPException(
                status_code=400,
                detail="Cannot enable GST charging without a valid GSTIN. Please add your GST number first."
            )
        else:
            # gst_number not in update, check existing DB
            existing = await _op.db.operators.find_one(
                {"id": current_user["operator_id"]}, {"_id": 0, "gst_number": 1}
            )
            if not (existing and existing.get("gst_number")):
                raise HTTPException(
                    status_code=400,
                    detail="Cannot enable GST charging without a valid GSTIN. Please add your GST number first."
                )

    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    await _op.db.operators.update_one({"id": current_user["operator_id"]}, {"$set": update_data})
    updated = await _op.db.operators.find_one({"id": current_user["operator_id"]}, {"_id": 0})
    return _op._parse_operator(updated)


# ─── Invoice Settings ───────────────────────────────────────────────────────

@router.get("/invoice-settings")
async def get_invoice_settings(current_user: dict = Depends(_op.require_operator)):
    settings = await _op.db.invoice_settings.find_one({"operator_id": current_user["operator_id"]}, {"_id": 0})
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"]}, {"_id": 0})
    if not settings:
        return normalize_invoice_settings({}, operator)
    return normalize_invoice_settings(settings, operator)


@router.put("/invoice-settings")
async def update_invoice_settings(data: InvoiceCustomization, current_user: dict = Depends(_op.require_operator_no_staff)):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    now = datetime.now(timezone.utc)
    settings = {"operator_id": current_user["operator_id"], **data.model_dump(), "updated_at": now.isoformat()}
    await _op.db.invoice_settings.update_one(
        {"operator_id": current_user["operator_id"]}, {"$set": settings}, upsert=True
    )
    return {"message": "Invoice settings updated"}


@router.get("/whatsapp-web-templates")
async def get_whatsapp_web_templates(current_user: dict = Depends(_op.require_operator)):
    """Get operator's customizable WhatsApp Web message templates."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator WhatsApp Web templates")
    doc = await _op.db.whatsapp_web_templates.find_one(
        {"operator_id": current_user["operator_id"]},
        {"_id": 0},
    )
    return {
        "pending_template": (doc or {}).get("pending_template") or "",
        "overdue_template": (doc or {}).get("overdue_template") or "",
        "paid_template": (doc or {}).get("paid_template") or "",
        "updated_at": (doc or {}).get("updated_at"),
    }


@router.put("/whatsapp-web-templates")
async def update_whatsapp_web_templates(
    data: WhatsAppWebTemplateConfig,
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    """Save operator's customizable WhatsApp Web message templates."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot update operator WhatsApp Web templates")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    now = datetime.now(timezone.utc)
    payload = {
        "operator_id": current_user["operator_id"],
        "pending_template": data.pending_template or "",
        "overdue_template": data.overdue_template or "",
        "paid_template": data.paid_template or "",
        "updated_at": now.isoformat(),
    }
    await _op.db.whatsapp_web_templates.update_one(
        {"operator_id": current_user["operator_id"]},
        {"$set": payload},
        upsert=True,
    )
    try:
        await _op.log_audit(
            current_user["id"],
            current_user.get("name", "Operator"),
            current_user.get("role", "operator"),
            "update",
            "whatsapp_web_templates",
            None,
            {"updated_fields": [k for k, v in data.model_dump().items() if v is not None]},
            ip_address=current_user.get("_ip_address"),
            operator_id=current_user["operator_id"],
        )
    except Exception:
        pass
    return {"message": "WhatsApp Web templates updated", **payload}


@router.post("/invoice-settings/upload-logo")
async def upload_invoice_logo(
    file: UploadFile = File(...),
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    allowed_types = ["image/png", "image/jpeg", "image/jpg", "image/svg+xml"]
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only PNG, JPG, and SVG images are allowed")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size must be less than 5MB")

    safe_original = sanitize_filename(file.filename or "invoice-logo.png", default="invoice-logo")
    ext = safe_original.split(".")[-1].lower() if "." in safe_original else "png"
    filename = f"invoice_logo_{current_user['operator_id']}_{uuid.uuid4().hex[:8]}.{ext}"
    
    # Ensure upload directory exists
    os.makedirs(_op.UPLOAD_DIR, exist_ok=True)
    filepath = os.path.join(_op.UPLOAD_DIR, filename)

    try:
        with open(filepath, "wb") as f:
            f.write(content)
        logger.info(f"Logo uploaded successfully to {filepath}")
    except IOError as e:
        logger.error(f"Failed to save logo to {filepath}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save logo: {str(e)}")

    public_url = f"/uploads/{filename}"
    await _op.db.invoice_settings.update_one(
        {"operator_id": current_user["operator_id"]},
        {"$set": {
            "operator_id": current_user["operator_id"],
            "logo_url": public_url,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }},
        upsert=True,
    )
    await _op.log_audit(
        current_user["id"],
        current_user["name"],
        current_user["role"],
        "upload",
        "invoice_logo",
        None,
        {"filename": filename, "url": public_url, "filepath": filepath},
        ip_address=current_user.get("_ip_address"),
        operator_id=current_user["operator_id"],
    )
    return {"message": "Logo uploaded successfully", "url": public_url, "filename": filename}


# ─── Theme Settings ─────────────────────────────────────────────────────────

@router.get("/theme-settings")
async def get_theme_settings(current_user: dict = Depends(_op.require_operator)):
    """Get theme settings for the operator."""
    settings = await _op.db.operator_theme.find_one(
        {"operator_id": current_user["operator_id"]}, {"_id": 0}
    )
    if not settings:
        # Return default based on plan
        operator = await _op.db.operators.find_one({"id": current_user["operator_id"]}, {"_id": 0})
        is_pro = operator and operator.get("saas_plan_name", "").lower() in ["pro", "professional", "enterprise"]
        return {"theme": "classic" if is_pro else "modern", "operator_id": current_user["operator_id"]}
    return settings


@router.put("/theme-settings")
async def update_theme_settings(theme: str, current_user: dict = Depends(_op.require_operator_no_staff)):
    """Update theme settings for the operator."""
    theme = sanitize_text(theme)
    if theme not in ["modern", "classic"]:
        raise HTTPException(status_code=400, detail="Invalid theme. Choose 'modern' or 'classic'")
    now = datetime.now(timezone.utc)
    await _op.db.operator_theme.update_one(
        {"operator_id": current_user["operator_id"]},
        {"$set": {"operator_id": current_user["operator_id"], "theme": theme, "updated_at": now.isoformat()}},
        upsert=True
    )
    return {"message": f"Theme updated to {theme}", "theme": theme}


