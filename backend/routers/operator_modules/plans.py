"""Operator service plans and bulk plan CSV upload."""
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

# ─── Service Plans ──────────────────────────────────────────────────────────

@router.post("/plans", response_model=OperatorPlanResponse)
async def create_operator_plan(data: OperatorPlanCreate, current_user: dict = Depends(_op.require_staff_permission("manage_plans"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot create operator plans")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    now = datetime.now(timezone.utc)
    is_staff = current_user.get("role") == "staff"
    # Ensure base validity is always in available_validities
    av = list(dict.fromkeys([data.validity] + (data.available_validities or [])))  # dedup, base first
    plan = {
        "id": _op.generate_id(), "name": data.name, "price": data.price,
        "buying_cost": None if is_staff else (round(float(data.buying_cost), 2) if data.buying_cost is not None else None),
        "validity": data.validity,
        "available_validities": av,
        "tax_percentage": data.tax_percentage, "tax_type": data.tax_type,
        "description": data.description, "status": "active",
        "operator_id": current_user["operator_id"],
        "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None
    }
    await _op.db.operator_plans.insert_one(plan)
    return OperatorPlanResponse(**{**plan, "created_at": now})


@router.get("/plans", response_model=List[OperatorPlanResponse])
async def get_operator_plans(current_user: dict = Depends(_op.require_any_staff_permission("view_plans", "manage_invoices", "manage_subscribers"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator plans")
    try:
        plans = await _op.db.operator_plans.find(
            {"operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
        ).to_list(None)
        is_staff = current_user.get("role") == "staff"
        parsed_plans = []
        for p in plans:
            try:
                created_at = p["created_at"]
                if isinstance(created_at, str):
                    created_at = datetime.fromisoformat(created_at)
                elif not isinstance(created_at, datetime):
                    created_at = datetime.now(timezone.utc)
                # Back-fill available_validities for legacy plans that don't have it
                if not p.get("available_validities"):
                    p["available_validities"] = [p.get("validity", "monthly")]
                plan_data = {**p, "created_at": created_at}
                if is_staff:
                    plan_data["buying_cost"] = None
                parsed_plans.append(OperatorPlanResponse(**plan_data))
            except Exception as e:
                logger.error(f"Error parsing plan {p.get('id', 'unknown')}: {str(e)}")
                # Continue to next plan
                continue
        return parsed_plans
    except Exception as e:
        logger.error(f"Error in get_operator_plans: {e}")
        raise HTTPException(status_code=500, detail=f"Error retrieving plans: {str(e)}")


# ─── Bulk Upload: Plans ────────────────────────────────────────────────────────

@router.get("/plans/sample-csv")
async def get_plans_sample_csv(current_user: dict = Depends(_op.require_operator_no_staff)):
    """Download a sample CSV template for bulk plan upload."""
    rows = [
        ["name", "price", "buying_cost", "validity", "available_validities", "tax_percentage", "tax_type", "description"],
        ["Monthly Basic",      "500",  "250",  "monthly",     "monthly,quarterly,half_yearly,yearly", "18", "exclusive", "Basic broadband – price is per month; system scales for other tenures"],
        ["Quarterly Standard", "1400", "700",  "quarterly",   "quarterly,yearly",                      "18", "exclusive", "Standard plan – price is per quarter"],
        ["Half Yearly Gold",   "2700", "1300", "half_yearly", "monthly,half_yearly",                   "0",  "none",      "Half-yearly plan, no tax"],
        ["Annual Premium",     "5000", "2400", "yearly",      "yearly",                                "18", "inclusive", "Yearly-only plan, GST inclusive"],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerows(rows)
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=plans_sample.csv"}
    )


@router.post("/plans/bulk-upload")
async def bulk_upload_plans(
    file: UploadFile = File(...),
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    """Bulk upload service plans from a CSV or XLSX file (background job)."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot upload operator plans")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    content = await file.read()
    filename = sanitize_filename(file.filename or "", default="plans").lower()

    from services.job_queue_service import JobQueueService
    job_id = await JobQueueService.enqueue_job(
        job_type="bulk_upload_plans",
        operator_id=current_user["operator_id"],
        user_id=current_user["id"],
        payload={
            "filename": filename,
            "file_content": content,
        }
    )

    return {
        "job_id": job_id,
        "message": "Job queued. Poll /api/operator/jobs/{job_id} to check status.",
        "status_url": f"/api/operator/jobs/{job_id}"
    }


@router.put("/plans/{plan_id}", response_model=OperatorPlanResponse)
async def update_operator_plan(plan_id: str, data: OperatorPlanCreate, current_user: dict = Depends(_op.require_staff_permission("manage_plans"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot update operator plans")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    existing = await _op.db.operator_plans.find_one(
        {"id": plan_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Plan not found")
    is_staff = current_user.get("role") == "staff"
    update_data = data.model_dump()
    if is_staff:
        update_data["buying_cost"] = existing.get("buying_cost")
    # Ensure base validity stays in available_validities
    av = list(dict.fromkeys([data.validity] + (data.available_validities or [])))
    update_data["available_validities"] = av
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    await _op.db.operator_plans.update_one({"id": plan_id}, {"$set": update_data})
    updated = await _op.db.operator_plans.find_one({"id": plan_id}, {"_id": 0})
    if is_staff:
        updated["buying_cost"] = None
    return OperatorPlanResponse(**{**updated, "created_at": datetime.fromisoformat(updated["created_at"])})


@router.delete("/plans/{plan_id}")
async def delete_operator_plan(plan_id: str, current_user: dict = Depends(_op.require_operator_no_staff)):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    result = await _op.db.operator_plans.update_one(
        {"id": plan_id, "operator_id": current_user["operator_id"], "deleted_at": None},
        {"$set": {"deleted_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Plan not found")
    return {"message": "Plan deleted"}


