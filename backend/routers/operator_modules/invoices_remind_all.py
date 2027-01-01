"""Operator invoice bulk CSV upload and bulk remind-all workflows."""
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

@router.get("/invoices/sample-csv")
async def get_invoices_sample_csv(current_user: dict = Depends(_op.require_operator_no_staff)):
    """Download a sample CSV template for bulk invoice upload."""
    rows = [
        ["subscriber_whatsapp_number", "plan_name", "selected_validity", "base_amount", "discount", "service_start_date", "service_end_date", "due_date"],
        # Explicit base_amount (overrides auto-calculation)
        ["9876543210", "Monthly Basic", "monthly",     "590", "0",  "2026-04-01", "2026-04-30", "2026-05-05"],
        # Yearly tenure — leave base_amount blank to auto-calculate from plan price
        ["9876543210", "Monthly Basic", "yearly",      "",    "0",  "2026-04-01", "2027-03-31", "2026-05-05"],
        # Quarterly with discount
        ["9123456789", "Monthly Basic", "quarterly",   "",    "50", "2026-04-01", "2026-06-30", "2026-05-05"],
        # Leave selected_validity blank to use plan's base validity
        ["9988776655", "Monthly Basic", "",            "",    "0",  "2026-04-15", "2026-05-14", "2026-05-20"],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerows(rows)
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=invoices_sample.csv"}
    )


@router.post("/invoices/bulk-upload")
async def bulk_upload_invoices(
    file: UploadFile = File(...),
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    """Bulk upload invoices from a CSV or XLSX file (background job)."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot upload invoices")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    content = await file.read()
    filename = sanitize_filename(file.filename or "", default="invoices").lower()

    from services.job_queue_service import JobQueueService
    job_id = await JobQueueService.enqueue_job(
        job_type="bulk_upload_invoices",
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


REMIND_ALL_ELIGIBLE_STATUSES = ("pending", "partial", "overdue")


class RemindAllRequest(BaseModel):
    statuses: Optional[List[str]] = None


def _normalize_remind_all_statuses(statuses: Optional[List[str]]) -> List[str]:
    """Validate and deduplicate invoice statuses selected for bulk payment reminders."""
    if statuses is None:
        return list(REMIND_ALL_ELIGIBLE_STATUSES)
    normalized = []
    seen = set()
    for st in statuses:
        clean = str(st or "").strip().lower()
        if not clean or clean in seen:
            continue
        if clean not in REMIND_ALL_ELIGIBLE_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid invoice status '{st}'. Allowed values: pending, partial, overdue.",
            )
        seen.add(clean)
        normalized.append(clean)
    if not normalized:
        raise HTTPException(
            status_code=400,
            detail="Please select at least one invoice status (pending, partial, or overdue).",
        )
    return normalized


async def _collect_remind_all_candidates(
    target_db,
    operator_id: str,
    selected_statuses: Optional[List[str]] = None,
) -> dict:
    """Gather eligible pending/partial/overdue invoices and cost/wallet preview."""
    await _op.sync_overdue_invoices(target_db, operator_id=operator_id)
    active_statuses = _op._normalize_remind_all_statuses(selected_statuses)

    invoices = await target_db.invoices.find(
        {
            "operator_id": operator_id,
            "status": {"$in": list(REMIND_ALL_ELIGIBLE_STATUSES)},
            "deleted_at": None,
        },
        {"_id": 0},
    ).to_list(10000)

    sub_ids = list({inv.get("subscriber_id") for inv in invoices if inv.get("subscriber_id")})
    subs_by_id = {}
    if sub_ids:
        subs = await target_db.subscribers.find(
            {"id": {"$in": sub_ids}, "deleted_at": None},
            {"_id": 0},
        ).to_list(len(sub_ids) + 10)
        subs_by_id = {s["id"]: s for s in subs if s.get("id")}

    status_counts = {"pending": 0, "partial": 0, "overdue": 0}
    skipped_by_status = {"pending": 0, "partial": 0, "overdue": 0}
    eligible_items = []
    skipped_no_phone = 0
    active_set = set(active_statuses)

    for inv in invoices:
        inv_status = inv.get("status", "pending")
        sub = subs_by_id.get(inv.get("subscriber_id"))
        phone = (sub or {}).get("whatsapp_number") or ""
        if not sub or not str(phone).strip():
            if inv_status in skipped_by_status:
                skipped_by_status[inv_status] += 1
            if inv_status in active_set:
                skipped_no_phone += 1
            continue
        if inv_status in status_counts:
            status_counts[inv_status] += 1
        if inv_status in active_set:
            eligible_items.append((inv, sub))

    eligible_count = len(eligible_items)
    total_cost = round(eligible_count * _op.WHATSAPP_SEND_COST, 2)
    wallet = await _op.get_or_create_wallet(operator_id)
    wallet_balance = round(float(wallet.get("balance", 0) or 0), 2)
    balance_after = round(wallet_balance - total_cost, 2)

    return {
        "eligible_items": eligible_items,
        "selected_statuses": active_statuses,
        "eligible_count": eligible_count,
        "skipped_no_phone": skipped_no_phone,
        "skipped_by_status": skipped_by_status,
        "status_counts": status_counts,
        "per_message_cost": _op.WHATSAPP_SEND_COST,
        "total_cost": total_cost,
        "wallet_balance": wallet_balance,
        "balance_after": balance_after,
        "sufficient_balance": wallet_balance >= total_cost,
    }


async def _run_remind_all_worker(
    *,
    operator_id: str,
    actor: dict,
    candidates: list,
    target_db=None,
) -> dict:
    """Background daemon-thread task: send WhatsApp payment reminders and deduct wallet per send."""
    from services.whatsapp_service import (
        WhatsAppService,
        build_wa_send_params,
        log_whatsapp_message,
    )

    worker_db = target_db if target_db is not None else _op.db
    wa_config = await _op._get_platform_whatsapp_config()
    if not wa_config:
        logger.warning("Remind-all aborted for operator %s: WhatsApp not configured", operator_id)
        return {"sent": 0, "failed": len(candidates), "total_deducted": 0.0, "reason": "whatsapp_not_configured"}

    template_settings = await _op._get_whatsapp_template_settings() or {}
    wa_service = WhatsAppService(wa_config["phone_number_id"], wa_config["access_token"])
    tmpl_cache = {}
    sent_count = 0
    failed_count = 0
    total_deducted = 0.0
    stopped_insufficient = False

    async def _get_template_doc(tpl_name: str):
        if tpl_name not in tmpl_cache:
            tmpl_cache[tpl_name] = await worker_db.whatsapp_templates.find_one(
                {"template_name": tpl_name, "deleted_at": None},
                {"_id": 0},
            )
        return tmpl_cache[tpl_name]

    for item in candidates:
        invoice = item["invoice"]
        subscriber = item["subscriber"]
        public_url = item.get("public_url") or ""

        wallet = await _op.get_or_create_wallet(operator_id)
        if float(wallet.get("balance", 0) or 0) < _op.WHATSAPP_SEND_COST:
            stopped_insufficient = True
            logger.warning(
                "Remind-all stopped early for operator %s: wallet balance %.2f below %.2f",
                operator_id,
                float(wallet.get("balance", 0) or 0),
                _op.WHATSAPP_SEND_COST,
            )
            break

        try:
            now_dt = datetime.now(timezone.utc)
            if invoice.get("status") == "overdue":
                tpl_name = (
                    template_settings.get("payment_due_reminder_template")
                    or template_settings.get("reminder_template")
                    or "payment_reminder"
                )
            else:
                tpl_name = template_settings.get("reminder_template") or "payment_reminder"

            tmpl_doc = await _get_template_doc(tpl_name)
            params = await build_wa_send_params(
                worker_db, tmpl_doc, invoice, subscriber, invoice_public_url=public_url
            )

            if params["body_vars"]:
                result = await wa_service.send_template_message(
                    recipient_phone=subscriber["whatsapp_number"],
                    template_name=params["template_name"],
                    language_code=params["language_code"],
                    variables=params["variables"],
                    header_params=params["header_params"],
                    header_type=params["header_type"],
                    button_params=params["btn_params"],
                )
            else:
                pending_amt = _op.get_invoice_pending_amount(invoice)
                due_raw = invoice.get("due_date")
                days_overdue = 0
                if due_raw:
                    try:
                        due_dt = datetime.fromisoformat(str(due_raw).replace("Z", "+00:00"))
                        if due_dt.tzinfo is None:
                            due_dt = due_dt.replace(tzinfo=timezone.utc)
                        days_overdue = max(0, (now_dt - due_dt).days)
                    except ValueError:
                        days_overdue = 0
                result = await wa_service.send_payment_reminder(
                    recipient_phone=subscriber["whatsapp_number"],
                    customer_name=subscriber.get("name", ""),
                    invoice_number=invoice.get("invoice_number", ""),
                    amount_due=f"₹{pending_amt:,.2f}",
                    days_overdue=str(days_overdue),
                    payment_link=public_url or invoice.get("payment_link"),
                    template_name_override=tpl_name,
                    header_params=params["header_params"],
                    header_type=params["header_type"],
                )

            if not result:
                failed_count += 1
                continue

            msg_id = (result.get("messages") or [{}])[0].get("id", "")
            wa_id = (result.get("contacts") or [{}])[0].get("wa_id", "")

            await log_whatsapp_message(
                worker_db,
                operator_id=operator_id,
                template_name=tpl_name,
                template_category="reminder",
                recipient_phone=subscriber["whatsapp_number"],
                status="sent",
                message_id=msg_id,
                wa_id=wa_id,
                invoice_id=invoice["id"],
                invoice_number=invoice.get("invoice_number"),
                trigger="remind_all",
                subscriber_id=subscriber.get("id"),
                subscriber_name=subscriber.get("name"),
            )

            reminder_record = {
                "sent_at": now_dt.isoformat(),
                "reason": f"Bulk remind all ({invoice.get('status', 'pending')})",
                "channel": "whatsapp",
                "trigger": "remind_all",
                "message_id": msg_id or None,
            }
            await worker_db.invoices.update_one(
                {"id": invoice["id"]},
                {"$push": {"reminders_sent": reminder_record}, "$set": {"updated_at": now_dt.isoformat()}},
            )

            await _op.deduct_wallet(
                operator_id,
                _op.WHATSAPP_SEND_COST,
                f"WhatsApp payment reminder ({invoice.get('invoice_number', invoice['id'])})",
                reference_id=invoice["id"],
            )
            sent_count += 1
            total_deducted = round(total_deducted + _op.WHATSAPP_SEND_COST, 2)
        except Exception as err:
            failed_count += 1
            logger.error(
                "Remind-all failed for invoice %s (%s): %s",
                invoice.get("invoice_number", invoice.get("id")),
                subscriber.get("whatsapp_number"),
                err,
            )

    try:
        await _op.log_audit(
            actor.get("id", operator_id),
            actor.get("name", "Operator"),
            actor.get("role", "operator"),
            "remind_all",
            "invoices",
            None,
            {
                "eligible_count": len(candidates),
                "sent": sent_count,
                "failed": failed_count,
                "total_deducted": total_deducted,
                "stopped_insufficient_balance": stopped_insufficient,
            },
            operator_id=operator_id,
        )
    except Exception:
        pass

    logger.info(
        "Remind-all background run complete for operator %s: sent=%d failed=%d deducted=₹%.2f",
        operator_id,
        sent_count,
        failed_count,
        total_deducted,
    )
    return {
        "sent": sent_count,
        "failed": failed_count,
        "total_deducted": total_deducted,
        "stopped_insufficient_balance": stopped_insufficient,
    }


@router.get("/invoices/remind-all/preview")
async def preview_remind_all_invoices(
    statuses: Optional[str] = None,
    current_user: dict = Depends(_op.require_staff_permission("manage_invoices")),
):
    """Preview eligible invoice counts, total cost, and wallet sufficiency before Remind All."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator invoices")
    operator_id = current_user["operator_id"]
    selected_list = [s.strip() for s in statuses.split(",")] if statuses is not None else None
    summary = await _op._collect_remind_all_candidates(_op.db, operator_id, selected_statuses=selected_list)
    has_addon = await _op._has_addon(operator_id, "whatsapp_notifications")
    wa_config = await _op._get_platform_whatsapp_config()
    return {
        "selected_statuses": summary["selected_statuses"],
        "eligible_count": summary["eligible_count"],
        "skipped_no_phone": summary["skipped_no_phone"],
        "skipped_by_status": summary["skipped_by_status"],
        "status_counts": summary["status_counts"],
        "per_message_cost": summary["per_message_cost"],
        "total_cost": summary["total_cost"],
        "wallet_balance": summary["wallet_balance"],
        "balance_after": summary["balance_after"],
        "sufficient_balance": summary["sufficient_balance"],
        "has_whatsapp_addon": has_addon,
        "whatsapp_configured": bool(wa_config),
    }


@router.post("/invoices/remind-all")
async def remind_all_invoices(
    request: Request,
    payload: Optional[RemindAllRequest] = None,
    current_user: dict = Depends(_op.require_staff_permission("manage_invoices")),
):
    """Queue background WhatsApp reminders for selected pending/partial/overdue invoices."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator invoices")
    operator_id = current_user["operator_id"]

    if await _op.check_operator_read_only(operator_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    if not await _op._has_addon(operator_id, "whatsapp_notifications"):
        raise HTTPException(
            status_code=403,
            detail="WhatsApp Notifications add-on is not enabled for your plan.",
        )
    wa_config = await _op._get_platform_whatsapp_config()
    if not wa_config:
        raise HTTPException(status_code=400, detail="WhatsApp is not configured. Please contact admin.")

    selected_statuses = payload.statuses if payload else None
    summary = await _op._collect_remind_all_candidates(_op.db, operator_id, selected_statuses=selected_statuses)
    eligible_count = summary["eligible_count"]
    if eligible_count == 0:
        raise HTTPException(
            status_code=400,
            detail="No matching invoices with subscriber WhatsApp numbers found for the selected status(es).",
        )
    if not summary["sufficient_balance"]:
        raise HTTPException(
            status_code=402,
            detail=(
                f"Insufficient wallet balance. Required: ₹{summary['total_cost']:.2f} "
                f"({eligible_count} messages × ₹{summary['per_message_cost']:.2f}), "
                f"Available: ₹{summary['wallet_balance']:.2f}."
            ),
        )

    candidates_payload = [
        {
            "invoice": inv,
            "subscriber": sub,
            "public_url": build_public_invoice_url(request, inv) or "",
        }
        for inv, sub in summary["eligible_items"]
    ]

    actor = {
        "id": current_user["id"],
        "name": current_user.get("name", "Operator"),
        "role": current_user.get("role", "operator"),
    }
    run_id, _ = _op.spawn_background_thread(
        lambda worker_db: _op._run_remind_all_worker(
            operator_id=operator_id,
            actor=actor,
            candidates=candidates_payload,
            target_db=worker_db,
        ),
        name=f"remind-all-{operator_id[:8]}",
        target_db=_op.db,
        prevent_overlap=True,
    )
    if not run_id:
        raise HTTPException(
            status_code=409,
            detail="A Remind All job is already running in the background for your account.",
        )

    return {
        "status": "started",
        "run_id": run_id,
        "selected_statuses": summary["selected_statuses"],
        "eligible_count": eligible_count,
        "skipped_no_phone": summary["skipped_no_phone"],
        "skipped_by_status": summary["skipped_by_status"],
        "status_counts": summary["status_counts"],
        "per_message_cost": summary["per_message_cost"],
        "estimated_cost": summary["total_cost"],
        "wallet_balance": summary["wallet_balance"],
        "message": (
            f"Sending WhatsApp reminders to {eligible_count} invoice(s) in the background. "
            f"₹{summary['total_cost']:.2f} (₹{summary['per_message_cost']:.2f}/message) will be deducted from your wallet."
        ),
    }


