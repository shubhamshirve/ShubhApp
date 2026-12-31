"""Operator subscribers CRUD, search, bulk upload, deleted archive, suspend/activate, and ledger."""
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

# ─── Subscribers ────────────────────────────────────────────────────────────

@router.post("/subscribers", response_model=SubscriberResponse)
async def create_subscriber(data: SubscriberCreate, current_user: dict = Depends(_op.require_staff_permission("manage_subscribers"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot create subscribers")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    now = datetime.now(timezone.utc)

    # Validate all plans exist, enrich names, and calculate expiry dates
    enriched_plans = []
    for p in data.plans:
        op_plan = await _op.db.operator_plans.find_one(
            {"id": p.plan_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
        )
        if not op_plan:
            raise HTTPException(status_code=404, detail=f"Plan {p.plan_id} not found")

        plan_dict = p.model_dump()
        plan_dict["plan_name"] = op_plan["name"]

        # Determine effective validity (selected_validity overrides plan.validity)
        validity = p.selected_validity or op_plan.get("validity", "monthly")
        plan_dict["selected_validity"] = validity
        if float(plan_dict.get("discount") or 0) > 0:
            plan_dict["discount_validity"] = p.discount_validity or validity
        else:
            plan_dict["discount_validity"] = None

        # Calculate expiry: start + N calendar months - 1 day
        if p.plan_start_date:
            try:
                start = datetime.strptime(p.plan_start_date, "%Y-%m-%d").date()
            except ValueError:
                start = now.date()
        else:
            start = now.date()
            plan_dict["plan_start_date"] = start.strftime("%Y-%m-%d")

        # Use manual expiry date if provided; otherwise auto-calculate
        if p.plan_expiry_date:
            plan_dict["plan_expiry_date"] = p.plan_expiry_date
        else:
            expiry = _op._calc_plan_expiry(start, validity)
            plan_dict["plan_expiry_date"] = expiry.strftime("%Y-%m-%d")
        plan_dict["billing_date"] = start.day  # keep for legacy display only
        enriched_plans.append(plan_dict)

    subscriber = {
        "id": await _op.generate_subscriber_id(_op.db), "name": data.name, "whatsapp_number": data.whatsapp_number,
        "email": data.email, "address": data.address,
        "cable_hardware_id": data.cable_hardware_id,
        "internet_hardware_id": data.internet_hardware_id,
        "plans": enriched_plans,
        "status": "active", "operator_id": current_user["operator_id"],
        "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None
    }
    await _op.db.subscribers.insert_one(subscriber)

    # ── Generate first invoice if requested ───────────────────────────────────
    if data.generate_first_invoice and enriched_plans:
        try:
            operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
            if operator:
                from services.cron_service import CronJobService
                svc = CronJobService(_op.db)
                # One invoice per plan — keeps expiry tracking clean
                for plan_entry in enriched_plans:
                    try:
                        await svc._create_first_invoice(operator, subscriber, [plan_entry])
                    except Exception as _inv_plan_err:
                        logger.error(f"First invoice creation failed for plan {plan_entry.get('plan_id')}: {_inv_plan_err}", exc_info=True)
        except Exception as inv_err:
            logger.error(f"First invoice creation failed for {subscriber['id']}: {inv_err}", exc_info=True)

    return SubscriberResponse(**{**subscriber, "created_at": now})


@router.get("/subscribers", response_model=List[SubscriberResponse])
async def get_subscribers(
    status: Optional[str] = None, plan_id: Optional[str] = None,
    current_user: dict = Depends(_op.require_staff_permission("view_subscribers"))
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator subscribers")
    query = {"operator_id": current_user["operator_id"], "deleted_at": None}
    if status:
        query["status"] = status
    if plan_id:
        query["plans.plan_id"] = plan_id
    subscribers = await _op.db.subscribers.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return [SubscriberResponse(**{**s, "created_at": datetime.fromisoformat(s["created_at"])}) for s in subscribers]


@router.get("/subscribers/search")
async def search_subscribers(
    q: str = Query("", description="Search query for name, phone, or email"),
    limit: int = Query(50, ge=1, le=100, description="Max results to return"),
    current_user: dict = Depends(_op.require_any_staff_permission("view_subscribers", "manage_invoices"))
):
    """Search subscribers with server-side filtering (for invoice dropdown, etc.)"""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator subscribers")
    
    query = {"operator_id": current_user["operator_id"], "deleted_at": None}
    
    # Add search filter if query provided
    if q.strip():
        search_pattern = {"$regex": q.strip(), "$options": "i"}
        query["$or"] = [
            {"name": search_pattern},
            {"whatsapp_number": search_pattern},
            {"email": search_pattern},
            {"cable_hardware_id": search_pattern},
            {"internet_hardware_id": search_pattern},
        ]
    
    subscribers = await _op.db.subscribers.find(
        query, 
        {"_id": 0, "id": 1, "name": 1, "whatsapp_number": 1, "email": 1, "status": 1, "cable_hardware_id": 1, "internet_hardware_id": 1}
    ).sort("name", 1).to_list(limit)
    
    return subscribers


# ─── Bulk Upload: Subscribers ─────────────────────────────────────────────────

@router.get("/subscribers/sample-csv")
async def get_subscribers_sample_csv(current_user: dict = Depends(_op.require_operator_no_staff)):
    """Download a sample CSV template for bulk subscriber upload."""
    rows = [
        [
            "name", "whatsapp_number", "email", "address",
            "cable_hardware_id", "internet_hardware_id",
            "plan_name_1", "plan_start_date_1", "tenure_1", "discount_1",
            "plan_name_2", "plan_start_date_2", "tenure_2", "discount_2",
            "plan_name_3", "plan_start_date_3", "tenure_3", "discount_3",
        ],
        # Single plan, monthly tenure
        ["Rajesh Kumar",  "9876543210", "rajesh@example.com",  "123 MG Road, Mumbai",
         "", "",
         "Monthly Basic", "2026-04-21", "monthly",  "0",
         "", "", "", "",  "", "", "", ""],
        # Two plans, different tenures
        ["Priya Sharma",  "9123456789", "priya@example.com",   "456 Anna Salai, Chennai",
         "", "",
         "Monthly Basic", "2026-04-01", "yearly",   "0",
         "Monthly Basic", "2026-04-01", "quarterly","0",
         "", "", "", ""],
        # Three plans, with discount on first
        ["Amit Patel",    "9988776655", "amit@example.com",    "789 FC Road, Pune",
         "STB-001", "ONT-001",
         "Monthly Basic", "2026-04-10", "monthly",  "50",
         "Monthly Basic", "2026-04-10", "half_yearly","0",
         "Monthly Basic", "2026-04-10", "quarterly", "0"],
        # Single plan, no email, default tenure (leave blank = plan's base validity)
        ["Sunita Verma",  "9871234567", "",                    "321 Brigade Rd, Bangalore",
         "", "",
         "Monthly Basic", "2026-04-15", "",         "0",
         "", "", "", "",  "", "", "", ""],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerows(rows)
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=subscribers_sample.csv"}
    )


@router.post("/subscribers/migrate-to-expiry-dates")
async def migrate_subscribers_to_expiry_dates(current_user: dict = Depends(_op.require_operator_no_staff)):
    """
    One-time migration: converts all subscribers using the legacy billing_date approach
    to the new expiry-date approach by calculating plan_start_date and plan_expiry_date
    from existing invoice history (or approximating from billing_date).
    """
    from datetime import date
    now = datetime.now(timezone.utc)
    operator_id = current_user["operator_id"]

    subscribers = await _op.db.subscribers.find(
        {"operator_id": operator_id, "deleted_at": None}, {"_id": 0}
    ).to_list(5000)

    migrated = 0
    skipped = 0

    for sub in subscribers:
        plans_updated = sub.get("plans", [])
        changed = False

        for sp in plans_updated:
            # Already migrated
            if sp.get("plan_expiry_date"):
                skipped += 1
                continue

            plan_id = sp.get("plan_id")
            billing_day = sp.get("billing_date", 1)

            # Get validity from operator plan
            op_plan = await _op.db.operator_plans.find_one({"id": plan_id, "deleted_at": None}, {"_id": 0})
            validity = (op_plan or {}).get("validity", "monthly")

            # Try to find the most recent paid invoice for this plan
            latest_invoice = await _op.db.invoices.find_one(
                {
                    "operator_id": operator_id,
                    "subscriber_id": sub["id"],
                    "status": "paid",
                    "line_items": {"$elemMatch": {"plan_id": plan_id}},
                    "deleted_at": None,
                },
                {"_id": 0, "service_end_date": 1},
                sort=[("created_at", -1)],
            )

            if latest_invoice and latest_invoice.get("service_end_date"):
                try:
                    svc_end = datetime.fromisoformat(latest_invoice["service_end_date"]).date()
                    plan_start = svc_end
                    plan_expiry = _op._calc_plan_expiry(plan_start, validity)
                except Exception:
                    latest_invoice = None

            if not latest_invoice:
                # Approximate: next occurrence of billing_day
                today = now.date()
                try:
                    candidate = today.replace(day=billing_day)
                    if candidate < today:
                        if today.month == 12:
                            candidate = candidate.replace(year=today.year + 1, month=1)
                        else:
                            candidate = candidate.replace(month=today.month + 1)
                    plan_expiry = candidate
                    months = _op._VALIDITY_MONTHS.get(validity)
                    if months:
                        plan_start = plan_expiry - relativedelta(months=months) + timedelta(days=1)
                    else:
                        plan_start = plan_expiry - timedelta(days=29)
                except ValueError:
                    plan_start = today
                    plan_expiry = _op._calc_plan_expiry(today, validity)

            sp["plan_start_date"] = plan_start.strftime("%Y-%m-%d")
            sp["plan_expiry_date"] = plan_expiry.strftime("%Y-%m-%d")
            changed = True
            migrated += 1

        if changed:
            await _op.db.subscribers.update_one(
                {"id": sub["id"]},
                {"$set": {"plans": plans_updated, "updated_at": now.isoformat()}}
            )

    return {
        "message": "Migration complete",
        "plans_migrated": migrated,
        "plans_skipped_already_migrated": skipped,
    }


@router.post("/subscribers/bulk-upload")
async def bulk_upload_subscribers(
    file: UploadFile = File(...),
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    """Bulk upload subscribers from a CSV or XLSX file (background job)."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot upload subscribers")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    content = await file.read()
    filename = sanitize_filename(file.filename or "", default="subscribers").lower()

    from services.job_queue_service import JobQueueService
    job_id = await JobQueueService.enqueue_job(
        job_type="bulk_upload_subscribers",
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


@router.get("/subscribers/deleted")
async def get_deleted_subscribers(
    search: Optional[str] = Query(None, description="Optional search query"),
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    """Return deleted subscribers archived for the current operator."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator subscribers")

    query: dict = {"operator_id": current_user["operator_id"]}
    if search and search.strip():
        pat = {"$regex": search.strip(), "$options": "i"}
        query["$or"] = [
            {"name": pat},
            {"whatsapp_number": pat},
            {"email": pat},
            {"id": pat},
            {"cable_hardware_id": pat},
            {"internet_hardware_id": pat},
        ]

    deleted_docs = await _op.db.deleted_subscribers.find(
        query, {"_id": 0}
    ).sort("deleted_at", -1).to_list(None)
    return deleted_docs


@router.get("/subscribers/{subscriber_id}", response_model=SubscriberResponse)
async def get_subscriber(subscriber_id: str, current_user: dict = Depends(_op.require_staff_permission("view_subscribers"))):
    subscriber = await _op.db.subscribers.find_one(
        {"id": subscriber_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not subscriber:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return SubscriberResponse(**{**subscriber, "created_at": datetime.fromisoformat(subscriber["created_at"])})


@router.put("/subscribers/{subscriber_id}", response_model=SubscriberResponse)
async def update_subscriber(subscriber_id: str, data: SubscriberCreate, current_user: dict = Depends(_op.require_staff_permission("manage_subscribers"))):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    existing = await _op.db.subscribers.find_one(
        {"id": subscriber_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    
    # Validate all plans exist and enrich names + expiry dates
    now_dt = datetime.now(timezone.utc)
    enriched_plans = []
    for p in data.plans:
        op_plan = await _op.db.operator_plans.find_one(
            {"id": p.plan_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
        )
        if not op_plan:
            raise HTTPException(status_code=404, detail=f"Plan {p.plan_id} not found")

        plan_dict = p.model_dump()
        plan_dict["plan_name"] = op_plan["name"]

        # Preserve existing expiry if already set and start_date hasn't changed
        existing_plan = next((ep for ep in existing.get("plans", []) if ep.get("plan_id") == p.plan_id), None)

        # Determine effective validity (selected_validity overrides plan.validity)
        validity = p.selected_validity or op_plan.get("validity", "monthly")
        plan_dict["selected_validity"] = validity
        if float(plan_dict.get("discount") or 0) > 0:
            if p.discount_validity:
                plan_dict["discount_validity"] = p.discount_validity
            elif existing_plan and float(existing_plan.get("discount") or 0) == float(plan_dict.get("discount") or 0) and existing_plan.get("discount_validity"):
                plan_dict["discount_validity"] = existing_plan["discount_validity"]
            else:
                plan_dict["discount_validity"] = validity
        else:
            plan_dict["discount_validity"] = None

        if p.plan_start_date and (not existing_plan or existing_plan.get("plan_start_date") != p.plan_start_date):
            # Start date changed or new plan — preserve explicit manual expiry if provided, else calculate
            try:
                start = datetime.strptime(p.plan_start_date, "%Y-%m-%d").date()
            except ValueError:
                start = now_dt.date()
            if not p.plan_expiry_date:
                expiry = _op._calc_plan_expiry(start, plan_dict["selected_validity"])
                plan_dict["plan_expiry_date"] = expiry.strftime("%Y-%m-%d")
            plan_dict["billing_date"] = start.day
        elif existing_plan and existing_plan.get("plan_expiry_date") and not p.plan_start_date:
            # Preserve existing expiry if no start_date provided
            plan_dict["plan_expiry_date"] = existing_plan["plan_expiry_date"]
            plan_dict["plan_start_date"] = existing_plan.get("plan_start_date")
            plan_dict["billing_date"] = existing_plan.get("billing_date")
        elif not p.plan_expiry_date and not p.plan_start_date:
            # New plan without dates — set defaults
            validity = op_plan.get("validity", "monthly")
            start = now_dt.date()
            expiry = _op._calc_plan_expiry(start, validity)
            plan_dict["plan_start_date"] = start.strftime("%Y-%m-%d")
            plan_dict["plan_expiry_date"] = expiry.strftime("%Y-%m-%d")
            plan_dict["billing_date"] = start.day

        enriched_plans.append(plan_dict)

    update_data = data.model_dump()
    update_data["plans"] = enriched_plans
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    await _op.db.subscribers.update_one({"id": subscriber_id}, {"$set": update_data})
    updated = await _op.db.subscribers.find_one({"id": subscriber_id}, {"_id": 0})
    return SubscriberResponse(**{**updated, "created_at": datetime.fromisoformat(updated["created_at"])})


@router.delete("/subscribers/{subscriber_id}")
async def delete_subscriber(subscriber_id: str, current_user: dict = Depends(_op.require_operator_no_staff)):
    """Delete a suspended subscriber and archive their data into deleted_subscribers for the operator."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot delete subscribers directly")
    operator_id = current_user["operator_id"]
    if await _op.check_operator_read_only(operator_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    subscriber = await _op.db.subscribers.find_one(
        {"id": subscriber_id, "operator_id": operator_id, "deleted_at": None},
        {"_id": 0},
    )
    if not subscriber:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    if str(subscriber.get("status") or "").lower() not in ("inactive", "suspended"):
        raise HTTPException(
            status_code=400,
            detail="Only suspended subscribers can be deleted. Please suspend the subscriber first.",
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    archived_subscriber = {
        **subscriber,
        "deleted_at": now_iso,
        "deleted_by_user_id": current_user.get("id"),
        "deleted_by_name": current_user.get("name"),
        "deleted_by_role": current_user.get("role"),
        "previous_status": subscriber.get("status"),
    }
    await _op.db.deleted_subscribers.update_one(
        {"id": subscriber_id, "operator_id": operator_id},
        {"$set": archived_subscriber},
        upsert=True,
    )
    delete_res = await _op.db.subscribers.delete_one(
        {"id": subscriber_id, "operator_id": operator_id}
    )
    if delete_res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    try:
        await _op.log_audit(
            current_user["id"],
            current_user["name"],
            current_user["role"],
            "delete",
            "subscriber",
            old_value={"id": subscriber_id, "name": subscriber.get("name"), "status": subscriber.get("status")},
            new_value={"archived_to": "deleted_subscribers", "deleted_at": now_iso},
            operator_id=operator_id,
            ip_address=current_user.get("_ip_address"),
        )
    except Exception as _ae:
        logger.warning(f"Audit log failed for deleted subscriber {subscriber_id}: {_ae}")

    return {"message": "Subscriber deleted and moved to Deleted Users", "subscriber_id": subscriber_id}


@router.post("/subscribers/{subscriber_id}/suspend")
async def suspend_subscriber(subscriber_id: str, current_user: dict = Depends(_op.require_staff_permission("manage_subscribers"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot suspend subscribers directly")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    result = await _op.db.subscribers.update_one(
        {"id": subscriber_id, "operator_id": current_user["operator_id"], "deleted_at": None},
        {"$set": {"status": "inactive", "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return {"message": "Subscriber suspended"}


@router.post("/subscribers/{subscriber_id}/activate")
async def activate_subscriber(subscriber_id: str, current_user: dict = Depends(_op.require_staff_permission("manage_subscribers"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot activate subscribers directly")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    result = await _op.db.subscribers.update_one(
        {"id": subscriber_id, "operator_id": current_user["operator_id"], "deleted_at": None},
        {"$set": {"status": "active", "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Subscriber not found")
    return {"message": "Subscriber activated"}


@router.get("/subscribers/{subscriber_id}/expiry-audit")
async def get_subscriber_expiry_audit(subscriber_id: str, current_user: dict = Depends(_op.require_staff_permission("view_subscribers"))):
    """
    Return the timeline of plan-expiry changes for a subscriber,
    derived from their invoices' line items (service_end_date).
    """
    operator_id = current_user.get("operator_id")
    # Verify subscriber belongs to operator
    subscriber = await _op.db.subscribers.find_one(
        {"id": subscriber_id, "operator_id": operator_id, "deleted_at": None},
        {"_id": 0, "name": 1, "plans": 1}
    )
    if not subscriber:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    # Fetch all invoices for this subscriber (any status)
    invoices = await _op.db.invoices.find(
        {"subscriber_id": subscriber_id, "operator_id": operator_id, "deleted_at": None},
        {"_id": 0, "id": 1, "invoice_number": 1, "created_at": 1, "updated_at": 1,
         "status": 1, "line_items": 1, "paid_at": 1}
    ).sort("created_at", -1).to_list(200)

    events = []
    for inv in invoices:
        for item in inv.get("line_items", []):
            if item.get("is_custom") or not item.get("plan_id"):
                continue
            service_end = item.get("service_end_date")
            if not service_end:
                continue
            service_end_str = _op._to_ymd(service_end)
            events.append({
                "invoice_id": inv["id"],
                "invoice_number": inv.get("invoice_number", ""),
                "invoice_status": inv.get("status", ""),
                "invoice_created_at": inv.get("created_at", ""),
                "plan_id": item.get("plan_id"),
                "plan_name": item.get("plan_name", item.get("description", "")),
                "selected_validity": item.get("selected_validity", ""),
                "service_start_date": _op._to_ymd(item.get("service_start_date")),
                "service_end_date": service_end_str,
            })

    return {
        "subscriber_id": subscriber_id,
        "subscriber_name": subscriber.get("name", ""),
        "events": events,  # already sorted newest-first from invoices sort
    }


@router.get("/subscribers/{subscriber_id}/ledger")
async def get_subscriber_ledger(subscriber_id: str, current_user: dict = Depends(_op.require_staff_permission("view_subscribers"))):
    """
    Return full subscriber ledger: subscriber info, all invoices, and financial summary.
    """
    operator_id = current_user.get("operator_id")
    await _op.sync_overdue_invoices(_op.db, operator_id=operator_id)

    subscriber = await _op.db.subscribers.find_one(
        {"id": subscriber_id, "operator_id": operator_id, "deleted_at": None}, {"_id": 0}
    )
    if not subscriber:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    # Enrich plans with days_remaining
    from datetime import date as date_t
    today = date_t.today()
    enriched_plans = []
    for p in subscriber.get("plans", []):
        plan_copy = dict(p)
        expiry_str = p.get("plan_expiry_date")
        if expiry_str:
            try:
                expiry_date = date_t.fromisoformat(expiry_str[:10])
                plan_copy["days_remaining"] = (expiry_date - today).days
            except Exception:
                plan_copy["days_remaining"] = None
        else:
            plan_copy["days_remaining"] = None
        enriched_plans.append(plan_copy)

    # Fetch all invoices for this subscriber
    raw_invoices = await _op.db.invoices.find(
        {"subscriber_id": subscriber_id, "operator_id": operator_id, "deleted_at": None},
        {"_id": 0}
    ).sort("created_at", -1).to_list(500)

    is_staff = current_user.get("role") == "staff"
    invoices = [_op._parse_invoice_document(inv, strip_buying_cost=is_staff) for inv in raw_invoices]

    # Financial summary — exclude consolidated and cancelled invoices so Total Invoiced = Paid + Pending + Overdue
    active_invoices = [
        inv for inv in raw_invoices if inv.get("status") not in ("consolidated", "cancelled")
    ]
    total_invoiced   = sum(float(inv.get("final_amount", 0) or 0) for inv in active_invoices)
    total_paid       = sum(float(inv.get("final_amount", 0) or 0) for inv in active_invoices if inv.get("status") == "paid")
    total_paid      += sum(float(inv.get("amount_paid", 0) or 0) for inv in active_invoices if inv.get("status") in ("partial", "overdue"))
    total_pending    = sum(
        max(0.0, float(inv.get("final_amount", 0) or 0) - float(inv.get("amount_paid", 0) or 0))
        for inv in active_invoices if inv.get("status") in ("pending", "partial")
    )
    total_overdue    = sum(
        max(0.0, float(inv.get("final_amount", 0) or 0) - float(inv.get("amount_paid", 0) or 0))
        for inv in active_invoices if inv.get("status") == "overdue"
    )

    # Build last_payment by scanning payments_received across all invoices
    all_payments = []
    for inv in raw_invoices:
        inv_num = inv.get("invoice_number", "")
        # Fully paid invoices — treat paid_at as a single payment record
        if inv.get("status") == "paid" and inv.get("paid_at"):
            # Use payments_received if present, otherwise synthesise one entry
            pr = inv.get("payments_received") or []
            if pr:
                for rec in pr:
                    all_payments.append({
                        "date": rec.get("date"),
                        "mode": rec.get("mode") or inv.get("payment_mode"),
                        "amount": rec.get("amount"),
                        "invoice_number": inv_num,
                    })
            else:
                all_payments.append({
                    "date": _op._to_ymd(inv.get("paid_at")),
                    "mode": inv.get("payment_mode"),
                    "amount": inv.get("final_amount"),
                    "invoice_number": inv_num,
                })
        # Partial invoices — list each partial record
        elif inv.get("status") == "partial":
            for rec in (inv.get("payments_received") or []):
                all_payments.append({
                    "date": rec.get("date"),
                    "mode": rec.get("mode"),
                    "amount": rec.get("amount"),
                    "invoice_number": inv_num,
                })

    last_payment = None
    if all_payments:
        last_payment = max(
            (p for p in all_payments if p.get("date")),
            key=lambda x: x["date"],
            default=None,
        )

    return {
        "subscriber": {
            **{k: v for k, v in subscriber.items() if k != "plans"},
            "plans": enriched_plans,
        },
        "invoices": invoices,
        "summary": {
            "total_invoiced": round(total_invoiced, 2),
            "total_paid":     round(total_paid, 2),
            "total_pending":  round(total_pending, 2),
            "total_overdue":  round(total_overdue, 2),
            "invoice_count":  len(active_invoices),
            "paid_count":     len([i for i in raw_invoices if i.get("status") == "paid"]),
            "pending_count":  len([i for i in raw_invoices if i.get("status") in ("pending", "partial")]),
            "overdue_count":  len([i for i in raw_invoices if i.get("status") == "overdue"]),
            "last_payment":   last_payment,
            "all_payments":   sorted(all_payments, key=lambda x: x.get("date") or "", reverse=True),
        },
    }


