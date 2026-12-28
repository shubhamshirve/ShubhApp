"""Operator invoice CRUD, status updates, received payments, payment links, and PDF."""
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

# ─── Invoices ─────────────────────────────────────────────────────────────────

PAYMENT_MODES = {"cash", "own_upi", "bank_transfer", "cheque"}

def _parse_invoice_document(inv: dict, strip_buying_cost: bool = False) -> InvoiceResponse:
    inv_data = {**inv}
    # ── Required numeric fields: default to 0 if missing (legacy data) ──────
    for field in ("base_amount", "discount", "tax_amount", "final_amount", "amount_paid"):
        if field not in inv_data or inv_data[field] is None:
            inv_data[field] = 0.0
    # Handle missing due_date field (legacy invoices)
    if inv.get("due_date"):
        inv_data["due_date"] = datetime.fromisoformat(inv["due_date"])
    else:
        # Default to 5 days after invoice creation
        created_at = datetime.fromisoformat(inv.get("created_at", datetime.now(timezone.utc).isoformat()))
        inv_data["due_date"] = created_at + timedelta(days=5)
    if inv.get("paid_at"):
        inv_data["paid_at"] = datetime.fromisoformat(inv["paid_at"])
    if inv.get("cancelled_at"):
        inv_data["cancelled_at"] = datetime.fromisoformat(inv["cancelled_at"])
    # Handle line_items with missing service dates (legacy invoices)
    if "line_items" in inv_data:
        cleaned_items = []
        for raw_item in inv_data["line_items"]:
            item = {**raw_item}
            if strip_buying_cost:
                item.pop("buying_cost", None)
            if item.get("service_start_date"):
                item["service_start_date"] = datetime.fromisoformat(item["service_start_date"])
            else:
                # Default to invoice creation date
                item["service_start_date"] = datetime.fromisoformat(inv.get("created_at", datetime.now(timezone.utc).isoformat()))
            if item.get("service_end_date"):
                item["service_end_date"] = datetime.fromisoformat(item["service_end_date"])
            else:
                # Default to 30 days after start date
                item["service_end_date"] = item["service_start_date"] + timedelta(days=30)
            # Default missing numeric line-item fields
            for f in ("base_amount", "discount", "tax_amount", "final_amount"):
                if f not in item or item[f] is None:
                    item[f] = 0.0
            cleaned_items.append(item)
        inv_data["line_items"] = cleaned_items
    return InvoiceResponse(**inv_data)


@router.post("/invoices", response_model=InvoiceResponse)
async def create_invoice(data: InvoiceCreate, request: Request, current_user: dict = Depends(_op.require_staff_permission("manage_invoices"))):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot create invoices")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    # Block invoice creation if wallet balance is below ₹50
    from routers.wallet import get_or_create_wallet
    wallet = await _op.get_or_create_wallet(current_user["operator_id"])
    if wallet.get("balance", 0) < 50:
        raise HTTPException(
            status_code=402,
            detail=f"Insufficient wallet balance (₹{wallet.get('balance', 0):.2f}). Minimum ₹50 required to generate invoices."
        )

    payload = await _op._build_invoice_payload(current_user["operator_id"], data)
    subscriber = payload["subscriber"]

    now = datetime.now(timezone.utc)
    invoice_dt = data.invoice_date if data.invoice_date else now

    # ── Carry forward any unpaid balance from previous invoices ───────────────
    pending_amount, pending_numbers = await _op._get_pending_balance(
        _op.db, data.subscriber_id, current_user["operator_id"]
    )
    line_items = list(payload["line_items"])
    final_amount = payload["final_amount"]
    if pending_amount > 0:
        line_items.append(
            _op._make_pending_line_item(pending_amount, pending_numbers, now.isoformat())
        )
        final_amount = round(final_amount + pending_amount, 2)

    invoice = {
        "id": _op.generate_id(),
        "invoice_number": await _op.generate_invoice_number_atomic(_op.db),
        "subscriber_id": data.subscriber_id, "subscriber_name": subscriber["name"],
        "line_items": line_items,
        "base_amount": payload["base_amount"],
        "discount": payload["discount"],
        "tax_amount": payload["tax_amount"],
        "final_amount": final_amount,
        "due_date": payload["due_date"],
        "status": "overdue" if _op.is_due_date_passed(data.due_date) else "pending",
        "payment_id": None,
        "invoice_date": invoice_dt.isoformat(),
        "operator_id": current_user["operator_id"],
        "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None
    }
    await _op.db.invoices.insert_one(invoice)

    # Mark consolidated invoices so they cannot be paid separately
    if pending_numbers:
        try:
            await _op._mark_consolidated(_op.db, pending_numbers, current_user["operator_id"], invoice["id"])
        except Exception as consolidate_err:
            logger.warning(f"Invoice consolidation marking failed: {consolidate_err}")

    # Sync subscriber.plans from this invoice's line items when confirmed/enabled
    if getattr(data, "sync_subscriber_plan", True):
        try:
            await _op._sync_subscriber_plans_from_invoice(
                data.subscriber_id, payload["line_items"], invoice_id=invoice["id"]
            )
        except Exception as sync_err:
            logger.warning(f"Subscriber plan sync failed for invoice {invoice['id']}: {sync_err}")

    # Deduct Rs.10 from operator wallet for invoice generation
    try:
        from routers.wallet import deduct_wallet_for_invoice
        await deduct_wallet_for_invoice(current_user["operator_id"], invoice["id"])
    except Exception as e:
        logger.warning(f"Wallet deduction failed for invoice {invoice['id']}: {e}")

    # Auto-send WhatsApp in background if whatsapp_notifications addon is active
    has_whatsapp_addon = await _op._has_addon(current_user["operator_id"], "whatsapp_notifications")
    public_invoice_url = build_public_invoice_url(request, invoice)
    auto_wa_queued = False

    if has_whatsapp_addon and subscriber.get("whatsapp_number"):
        operator_id_bg = current_user["operator_id"]
        invoice_bg = dict(invoice)
        subscriber_bg = dict(subscriber)
        due_date_str_bg = data.due_date.strftime("%d %b %Y")

        async def _send_create_invoice_whatsapp(worker_db):
            try:
                wa_config = await _op._get_platform_whatsapp_config()
                if not wa_config:
                    return
                template_settings = await _op._get_whatsapp_template_settings()
                template_name = template_settings.get("invoice_template") or "invoice_notification"
                from services.whatsapp_service import WhatsAppService, build_wa_send_params, log_whatsapp_message
                wa_service = WhatsAppService(wa_config["phone_number_id"], wa_config["access_token"])
                tmpl_doc = await worker_db.whatsapp_templates.find_one(
                    {"template_name": template_name, "deleted_at": None}, {"_id": 0}
                )
                invoice_bg["invoice_public_url"] = public_invoice_url or ""

                params = await build_wa_send_params(
                    worker_db, tmpl_doc, invoice_bg, subscriber_bg, invoice_public_url=public_invoice_url
                )

                if params["body_vars"]:
                    wa_result = await wa_service.send_template_message(
                        recipient_phone=subscriber_bg["whatsapp_number"],
                        template_name=template_name,
                        language_code=params["language_code"],
                        variables=params["variables"],
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                        button_params=params["btn_params"],
                    )
                else:
                    wa_result = await wa_service.send_invoice_notification(
                        recipient_phone=subscriber_bg["whatsapp_number"],
                        customer_name=subscriber_bg["name"],
                        invoice_number=invoice_bg["invoice_number"],
                        amount=f"₹{invoice_bg['final_amount']:,.2f}",
                        due_date=due_date_str_bg,
                        payment_link=public_invoice_url,
                        template_name_override=template_name,
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                    )
                try:
                    _msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                    _wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                    await log_whatsapp_message(
                        worker_db,
                        operator_id=operator_id_bg,
                        template_name=template_name,
                        template_category="invoice_notification",
                        recipient_phone=subscriber_bg["whatsapp_number"],
                        status="sent",
                        message_id=_msg_id,
                        wa_id=_wa_id,
                        invoice_id=invoice_bg["id"],
                        invoice_number=invoice_bg["invoice_number"],
                        trigger="auto_invoice_create",
                        subscriber_id=subscriber_bg["id"],
                        subscriber_name=subscriber_bg.get("name"),
                    )
                except Exception as _log_err:
                    logger.warning(f"Auto-invoice WA log failed: {_log_err}")
            except Exception as e:
                logger.warning(f"Auto WhatsApp send failed: {e}")

        _op.spawn_background_thread(
            _send_create_invoice_whatsapp,
            name=f"wa-create-{invoice['id'][:8]}",
            target_db=_op.db,
        )
        auto_wa_queued = True

    # Convert back to InvoiceResponse compatible dict
    response = _op._parse_invoice_document(invoice, strip_buying_cost=(current_user.get("role") == "staff"))
    result = response.model_dump()
    result["auto_wa_sent"] = False
    result["auto_wa_queued"] = auto_wa_queued
    result["has_whatsapp_addon"] = has_whatsapp_addon
    result["public_url"] = public_invoice_url
    result["public_path"] = build_public_invoice_path(invoice)
    return result


@router.get("/invoices", response_model=List[InvoiceResponse])
async def get_invoices(
    status: Optional[str] = None, subscriber_id: Optional[str] = None,
    current_user: dict = Depends(_op.require_staff_permission("view_invoices"))
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator invoices")
    await _op.sync_overdue_invoices(_op.db, operator_id=current_user["operator_id"])
    query = {"operator_id": current_user["operator_id"], "deleted_at": None}
    if status:
        query["status"] = status
    if subscriber_id:
        query["subscriber_id"] = subscriber_id
    invoices = await _op.db.invoices.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    
    is_staff = current_user.get("role") == "staff"
    parsed_invoices = []
    for inv in invoices:
        parsed_invoices.append(_op._parse_invoice_document(inv, strip_buying_cost=is_staff))
    
    return parsed_invoices


@router.get("/payments")
async def get_received_payments(
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 15,
    sort_by: Optional[str] = "paid_at",
    sort_order: Optional[str] = "desc",
    current_user: dict = Depends(_op.require_any_staff_permission("view_invoices", "view_reports"))
):
    """Return all paid/partial invoices as a payments list, with optional search and sorting."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator payments")
    operator_id = current_user["operator_id"]
    query = {
        "operator_id": operator_id,
        "deleted_at": None,
        "status": {"$in": ["paid", "partial"]},
    }
    invoices = await _op.db.invoices.find(query, {"_id": 0}).sort("paid_at", -1).to_list(None)
    payments = _op.build_payment_records(invoices)

    # Apply search filter
    if search:
        q = search.lower()
        payments = [
            p for p in payments
            if q in (p.get("subscriber_name") or "").lower()
            or q in (p.get("invoice_number") or "").lower()
            or q in (p.get("payment_mode") or "").lower()
            or q in (p.get("payment_id") or "").lower()
        ]

    if sort_by in ("amount", "amount_paid"):
        reverse = (sort_order or "desc").lower() == "desc"
        payments.sort(key=lambda p: float(p.get(sort_by) or 0), reverse=reverse)
    elif sort_by == "paid_at" and (sort_order or "desc").lower() == "asc":
        payments.sort(key=lambda p: p.get("paid_at") or "")

    total = len(payments)
    total_collected = round(sum(p.get("amount_paid", 0) or 0 for p in payments), 2)
    unique_subscribers = len({p.get("subscriber_id") for p in payments if p.get("subscriber_id")})
    modes_count: dict[str, int] = {}
    for p in payments:
        m = p.get("payment_mode") or "unknown"
        modes_count[m] = modes_count.get(m, 0) + 1
    top_mode = max(modes_count.items(), key=lambda kv: kv[1])[0] if modes_count else "—"

    payments_page = payments[skip: skip + limit]
    return {
        "total": total,
        "total_collected": total_collected,
        "unique_subscribers": unique_subscribers,
        "top_mode": top_mode,
        "payments": payments_page,
    }


@router.put("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def update_invoice(
    invoice_id: str,
    data: InvoiceUpdate,
    current_user: dict = Depends(_op.require_staff_permission("manage_invoices"))
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot edit operator invoices")
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    invoice = await _op.db.invoices.find_one(
        {"id": invoice_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice["status"] not in ("pending", "overdue"):
        raise HTTPException(status_code=400, detail="Only pending or overdue invoices can be edited")

    payload = await _op._build_invoice_payload(current_user["operator_id"], data)
    now = datetime.now(timezone.utc).isoformat()
    updates = {
        "subscriber_id": data.subscriber_id,
        "subscriber_name": payload["subscriber"]["name"],
        "line_items": payload["line_items"],
        "base_amount": payload["base_amount"],
        "discount": payload["discount"],
        "tax_amount": payload["tax_amount"],
        "final_amount": payload["final_amount"],
        "due_date": payload["due_date"],
        "status": "overdue" if _op.is_due_date_passed(data.due_date) else "pending",
        "updated_at": now,
    }
    if data.invoice_date:
        updates["invoice_date"] = data.invoice_date.isoformat()
    await _op.db.invoices.update_one({"id": invoice_id}, {"$set": updates})

    # Audit log — capture old vs new line item dates & amounts
    try:
        old_items_summary = [
            {"plan": i.get("plan_name"), "amount": i.get("final_amount"),
             "start": _op._to_ymd(i.get("service_start_date")), "end": _op._to_ymd(i.get("service_end_date"))}
            for i in invoice.get("line_items", [])
        ]
        new_items_summary = [
            {"plan": i.get("plan_name"), "amount": i.get("final_amount"),
             "start": _op._to_ymd(i.get("service_start_date")), "end": _op._to_ymd(i.get("service_end_date"))}
            for i in payload["line_items"]
        ]
        await _op.log_audit(
            current_user["id"], current_user["name"], current_user["role"],
            "update", "invoice",
            old_value={"invoice_number": invoice["invoice_number"],
                       "status": invoice["status"],
                       "final_amount": invoice.get("final_amount"),
                       "due_date": _op._to_ymd(invoice.get("due_date")),
                       "line_items": old_items_summary},
            new_value={"invoice_number": invoice["invoice_number"],
                       "status": updates["status"],
                       "final_amount": payload["final_amount"],
                       "due_date": _op._to_ymd(payload["due_date"]),
                       "line_items": new_items_summary},
            operator_id=current_user["operator_id"],
            ip_address=current_user.get("_ip_address"),
        )
    except Exception as _ae:
        logger.warning(f"Audit log failed for invoice update {invoice_id}: {_ae}")

    # Sync subscriber.plans from updated line items only when confirmed/enabled
    if getattr(data, "sync_subscriber_plan", True):
        try:
            old_plan_ids = [
                li.get("plan_id")
                for li in (invoice.get("line_items") or [])
                if not li.get("is_custom") and li.get("plan_id")
            ]
            new_plan_ids = {
                li.get("plan_id")
                for li in payload["line_items"]
                if not li.get("is_custom") and li.get("plan_id")
            }
            if data.subscriber_id != invoice.get("subscriber_id"):
                # Invoice reassigned to a different subscriber: revert old subscriber & clear snapshot
                await _op.revert_invoice_changes_on_cancel(_op.db, invoice, now)
                await _op.db.invoices.update_one({"id": invoice_id}, {"$set": {"plan_sync_snapshot": {}}})
                await _op._sync_subscriber_plans_from_invoice(
                    data.subscriber_id, payload["line_items"], force=True, invoice_id=invoice_id
                )
            else:
                removed_pids = [pid for pid in old_plan_ids if pid not in new_plan_ids]
                await _op._sync_subscriber_plans_from_invoice(
                    data.subscriber_id,
                    payload["line_items"],
                    force=True,
                    invoice_id=invoice_id,
                    removed_plan_ids=removed_pids,
                )
        except Exception as sync_err:
            logger.warning(f"Subscriber plan sync failed for invoice {invoice_id}: {sync_err}")

    updated_invoice = await _op.db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    return _op._parse_invoice_document(updated_invoice, strip_buying_cost=(current_user.get("role") == "staff"))


@router.put("/invoices/{invoice_id}/status")
async def update_invoice_status(
    invoice_id: str, data: InvoiceStatusUpdate, current_user: dict = Depends(_op.require_staff_permission("manage_invoices"))
):
    status = sanitize_text(data.status).lower()
    operator_id = current_user.get("operator_id")
    if operator_id and await _op.check_operator_read_only(operator_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    if status not in ["pending", "paid", "partial", "overdue", "cancelled"]:
        raise HTTPException(status_code=400, detail="Invalid status")

    query = {"id": invoice_id, "deleted_at": None}
    if current_user["role"] != "admin":
        query["operator_id"] = operator_id
    invoice = await _op.db.invoices.find_one(query, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if invoice["status"] == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled invoice cannot be changed")
    if invoice["status"] == "consolidated":
        raise HTTPException(status_code=400, detail="This invoice has been consolidated into a newer invoice and cannot be modified")
    if invoice["status"] == "paid" and status not in ("paid", "cancelled"):
        raise HTTPException(status_code=403, detail="Paid invoice cannot be changed except to cancelled")

    # Check partial payment setting
    if status == "partial":
        inv_settings_doc = await _op.db.invoice_settings.find_one(
            {"operator_id": invoice.get("operator_id") or operator_id}, {"_id": 0}
        )
        if inv_settings_doc and inv_settings_doc.get("allow_partial_payments") is False:
            raise HTTPException(status_code=403, detail="Partial payments are disabled for this account")

    now = datetime.now(timezone.utc)
    updates = {"status": status, "updated_at": now.isoformat()}

    if status in ("paid", "partial"):
        payment_mode = sanitize_text(data.payment_mode or "").lower().replace(" ", "_")
        if payment_mode not in PAYMENT_MODES:
            raise HTTPException(status_code=400, detail="Valid payment mode is required")
        payment_date = data.payment_date or now

        final_amount = invoice.get("final_amount", 0)
        existing_paid = invoice.get("amount_paid") or 0.0

        if status == "partial":
            amt = data.amount_paid
            if not amt or amt <= 0:
                raise HTTPException(status_code=400, detail="amount_paid must be > 0 for partial payment")
            if amt >= final_amount:
                # Treat as full payment
                status = "paid"
                updates["status"] = "paid"
            new_total_paid = round(existing_paid + amt, 2)
            if new_total_paid >= final_amount:
                status = "paid"
                updates["status"] = "paid"
        else:
            # Full payment
            amt = data.amount_paid if (data.amount_paid and data.amount_paid > 0) else final_amount
            new_total_paid = round(existing_paid + amt, 2)

        # Append to payments_received history
        payment_record = {
            "amount": amt,
            "mode": payment_mode,
            "date": payment_date.isoformat(),
        }
        updates["amount_paid"] = new_total_paid
        updates["payments_received"] = list(invoice.get("payments_received") or []) + [payment_record]
        updates["payment_mode"] = payment_mode

        restarted_plan_dates_summary = None
        if updates["status"] == "paid":
            updates["paid_at"] = payment_date.isoformat()
            updates["cancelled_at"] = None
            updates["cancelled_by_role"] = None

            if data.update_plan_dates:
                new_start_dt = payment_date if isinstance(payment_date, datetime) else now
                if new_start_dt.tzinfo is None:
                    new_start_dt = new_start_dt.replace(tzinfo=timezone.utc)
                new_start_d = new_start_dt.date()
                new_start_iso = datetime(
                    new_start_d.year, new_start_d.month, new_start_d.day, tzinfo=timezone.utc
                ).isoformat()

                restarted_items = []
                first_plan_start = None
                first_plan_end = None
                for li in (invoice.get("line_items") or []):
                    item_copy = dict(li)
                    if not (item_copy.get("is_custom") and not item_copy.get("plan_id")):
                        tenure = item_copy.get("selected_validity")
                        if not tenure and item_copy.get("plan_id"):
                            op_plan_doc = await _op.db.operator_plans.find_one(
                                {"id": item_copy["plan_id"], "deleted_at": None},
                                {"_id": 0, "validity": 1},
                            )
                            tenure = (op_plan_doc or {}).get("validity")
                        if tenure in _op._VALIDITY_MONTHS:
                            new_end_d = _op._calc_plan_expiry(new_start_d, tenure)
                        else:
                            old_s = _op._to_ymd(item_copy.get("service_start_date"))
                            old_e = _op._to_ymd(item_copy.get("service_end_date"))
                            if old_s and old_e:
                                span_days = max(
                                    0,
                                    (date_type.fromisoformat(old_e) - date_type.fromisoformat(old_s)).days,
                                )
                                new_end_d = new_start_d + timedelta(days=span_days)
                            else:
                                new_end_d = _op._calc_plan_expiry(new_start_d, tenure or "monthly")

                        new_end_iso = datetime(
                            new_end_d.year, new_end_d.month, new_end_d.day, tzinfo=timezone.utc
                        ).isoformat()
                        item_copy["service_start_date"] = new_start_iso
                        item_copy["service_end_date"] = new_end_iso
                        if first_plan_start is None:
                            first_plan_start = new_start_iso
                            first_plan_end = new_end_iso
                    restarted_items.append(item_copy)

                updates["line_items"] = restarted_items
                if first_plan_start and first_plan_end:
                    if invoice.get("service_start_date") is not None:
                        updates["service_start_date"] = first_plan_start
                    if invoice.get("service_end_date") is not None:
                        updates["service_end_date"] = first_plan_end
                    restarted_plan_dates_summary = {
                        "start_date": new_start_d.isoformat(),
                        "end_date": _op._to_ymd(first_plan_end),
                    }

    elif status == "cancelled":
        updates["cancelled_at"] = now.isoformat()
        updates["cancelled_by_role"] = current_user["role"]
        if (
            invoice.get("status") in ("paid", "partial")
            or (invoice.get("amount_paid") or 0) > 0
            or invoice.get("payments_received")
            or invoice.get("paid_at")
        ):
            updates["cancelled_payment_snapshot"] = {
                "previous_status": invoice.get("status"),
                "amount_paid": round(float(invoice.get("amount_paid") or 0), 2),
                "payments_received": list(invoice.get("payments_received") or []),
                "paid_at": invoice.get("paid_at"),
                "payment_mode": invoice.get("payment_mode"),
                "payment_id": invoice.get("payment_id"),
            }
            updates["amount_paid"] = 0.0
            updates["payments_received"] = []
            updates["paid_at"] = None
            updates["payment_mode"] = None
            updates["payment_id"] = None
            updates["payment_link"] = None
    else:
        updates["cancelled_at"] = None
        updates["cancelled_by_role"] = None

    await _op.db.invoices.update_one({"id": invoice_id}, {"$set": updates})

    if status == "paid" and data.update_plan_dates and updates.get("line_items") is not None:
        await _op._sync_subscriber_plans_from_invoice(
            invoice.get("subscriber_id"),
            updates["line_items"],
            force=True,
            invoice_id=invoice_id,
        )

    revert_result = None
    if status == "cancelled":
        try:
            revert_result = await _op.revert_invoice_changes_on_cancel(_op.db, invoice, now.isoformat())
        except Exception as revert_err:
            logger.warning(f"Revert on invoice cancel failed for {invoice_id}: {revert_err}")

    # Audit log for status change
    try:
        await _op.log_audit(
            current_user["id"], current_user["name"], current_user["role"],
            "status_change", "invoice",
            old_value={"invoice_number": invoice["invoice_number"],
                       "subscriber_name": invoice.get("subscriber_name"),
                       "status": invoice["status"],
                       **({"amount_paid": invoice.get("amount_paid", 0), "payment_mode": invoice.get("payment_mode"), "paid_at": invoice.get("paid_at")} if status == "cancelled" and invoice.get("status") in ("paid", "partial") else {})},
            new_value={"invoice_number": invoice["invoice_number"],
                       "subscriber_name": invoice.get("subscriber_name"),
                       "status": status,
                       **({"paid_at": updates["paid_at"], "payment_mode": updates.get("payment_mode"), **({"updated_plan_dates": restarted_plan_dates_summary} if data.update_plan_dates and restarted_plan_dates_summary else {})} if status == "paid" else {}),
                       **({"cancelled_at": updates["cancelled_at"], "reverted": revert_result} if status == "cancelled" else {})},
            operator_id=current_user.get("operator_id"),
            ip_address=current_user.get("_ip_address"),
        )
    except Exception as _ae:
        logger.warning(f"Audit log failed for invoice status change {invoice_id}: {_ae}")

    if status == "paid":
        invoice_bg = dict(invoice)
        if updates.get("line_items") is not None:
            invoice_bg["line_items"] = updates["line_items"]
        paid_at_bg = updates.get("paid_at", now.isoformat())
        now_str_bg = now.strftime("%Y-%m-%d")

        async def _send_paid_whatsapp(worker_db):
            try:
                from services.whatsapp_service import get_whatsapp_service_async, build_wa_send_params, log_whatsapp_message
                from services.invoice_view_service import build_public_invoice_url_from_env
                wa_service = await get_whatsapp_service_async()
                if not wa_service:
                    return
                subscriber = await worker_db.subscribers.find_one(
                    {"id": invoice_bg["subscriber_id"], "deleted_at": None}, {"_id": 0}
                )
                if not (subscriber and subscriber.get("whatsapp_number")):
                    return
                template_settings = await worker_db.global_settings.find_one(
                    {"type": "whatsapp_template_settings"}, {"_id": 0}
                ) or {}
                confirmation_tpl = template_settings.get("payment_confirmation_template") or "payment_confirmation"
                tmpl_doc = await worker_db.whatsapp_templates.find_one(
                    {"template_name": confirmation_tpl, "deleted_at": None}, {"_id": 0}
                )
                inv_public_url = await build_public_invoice_url_from_env(invoice_bg)
                params = await build_wa_send_params(worker_db, tmpl_doc, invoice_bg, subscriber, invoice_public_url=inv_public_url)

                wa_result = None
                if params["body_vars"]:
                    wa_result = await wa_service.send_template_message(
                        recipient_phone=subscriber["whatsapp_number"],
                        template_name=confirmation_tpl,
                        language_code=params["language_code"],
                        variables=params["variables"],
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                        button_params=params["btn_params"],
                    )
                else:
                    payment_date_str = paid_at_bg[:10] if paid_at_bg else now_str_bg
                    wa_result = await wa_service.send_payment_confirmation(
                        recipient_phone=subscriber["whatsapp_number"],
                        customer_name=subscriber["name"],
                        invoice_number=invoice_bg["invoice_number"],
                        amount_paid=f"INR {invoice_bg['final_amount']:,.2f}",
                        payment_date=payment_date_str,
                    )

                wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                await log_whatsapp_message(
                    worker_db,
                    operator_id=operator_id,
                    template_name=confirmation_tpl,
                    template_category="payment_confirmation",
                    recipient_phone=subscriber["whatsapp_number"],
                    status="sent",
                    message_id=wa_msg_id,
                    wa_id=wa_wa_id,
                    invoice_id=invoice_bg["id"],
                    invoice_number=invoice_bg["invoice_number"],
                    trigger="payment_confirmation",
                    subscriber_id=subscriber["id"],
                    subscriber_name=subscriber.get("name"),
                )
            except Exception as wa_err:
                logger.warning(f"WhatsApp payment confirmation failed for invoice {invoice_id}: {wa_err}")

        _op.spawn_background_thread(
            _send_paid_whatsapp,
            name=f"wa-paid-{invoice_id[:8]}",
            target_db=_op.db,
        )

    # ── Partial payment WhatsApp notification ──────────────────────────────────
    elif status == "partial":
        invoice_bg = dict(invoice)
        new_amount_paid_bg = updates.get("amount_paid", 0)

        async def _send_partial_whatsapp(worker_db):
            try:
                from services.whatsapp_service import get_whatsapp_service_async, build_wa_send_params, log_whatsapp_message
                from services.invoice_view_service import build_public_invoice_url_from_env
                wa_service = await get_whatsapp_service_async()
                if not wa_service:
                    return
                subscriber = await worker_db.subscribers.find_one(
                    {"id": invoice_bg["subscriber_id"], "deleted_at": None}, {"_id": 0}
                )
                if not (subscriber and subscriber.get("whatsapp_number")):
                    return
                template_settings = await worker_db.global_settings.find_one(
                    {"type": "whatsapp_template_settings"}, {"_id": 0}
                ) or {}
                partial_tpl = template_settings.get("partial_payment_template") or "partial_payment"
                tmpl_doc = await worker_db.whatsapp_templates.find_one(
                    {"template_name": partial_tpl, "deleted_at": None}, {"_id": 0}
                )
                if tmpl_doc:
                    invoice_with_payment = {
                        **invoice_bg,
                        "amount_paid": new_amount_paid_bg,
                    }
                    inv_public_url = await build_public_invoice_url_from_env(invoice_bg)
                    params = await build_wa_send_params(
                        worker_db, tmpl_doc, invoice_with_payment, subscriber, invoice_public_url=inv_public_url
                    )

                    wa_result = None
                    if params["body_vars"]:
                        wa_result = await wa_service.send_template_message(
                            recipient_phone=subscriber["whatsapp_number"],
                            template_name=partial_tpl,
                            language_code=params["language_code"],
                            variables=params["variables"],
                            header_params=params["header_params"],
                            header_type=params["header_type"],
                            button_params=params["btn_params"],
                        )

                    if wa_result:
                        wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "")
                        wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "")
                        await log_whatsapp_message(
                            worker_db,
                            operator_id=operator_id,
                            template_name=partial_tpl,
                            template_category="partial_payment",
                            recipient_phone=subscriber["whatsapp_number"],
                            status="sent",
                            message_id=wa_msg_id,
                            wa_id=wa_wa_id,
                            invoice_id=invoice_bg["id"],
                            invoice_number=invoice_bg["invoice_number"],
                            trigger="partial_payment",
                            subscriber_id=subscriber["id"],
                            subscriber_name=subscriber.get("name"),
                        )
            except Exception as wa_err:
                logger.warning(f"WhatsApp partial payment notification failed for invoice {invoice_id}: {wa_err}")

        _op.spawn_background_thread(
            _send_partial_whatsapp,
            name=f"wa-partial-{invoice_id[:8]}",
            target_db=_op.db,
        )

    return {
        "message": f"Invoice marked as {status}",
        **({"reverted": revert_result} if revert_result is not None else {}),
    }


@router.post("/invoices/{invoice_id}/payment-link", response_model=PaymentLinkResponse)
async def create_payment_link(
    invoice_id: str,
    gateway_type: Optional[str] = None,
    current_user: dict = Depends(_op.require_staff_permission("manage_invoices")),
):
    from services.payment_gateway_service import get_operator_payment_gateway
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    invoice = await _op.db.invoices.find_one(
        {"id": invoice_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    # Determine which payment gateway to use:
    # - payment_gateway addon with operator's own configured keys → operator's own keys
    # - payment_gateway addon without own keys → enabled platform keys
    if not await _op._has_addon(current_user["operator_id"], "payment_gateway"):
        raise HTTPException(status_code=403, detail="Payment gateway add-on is not enabled. Please activate the 'Payment Gateway' add-on.")

    gateway = await get_operator_payment_gateway(
        _op.db,
        current_user["operator_id"],
        allow_platform_fallback=True,
        preferred_type=gateway_type,
        strict_preferred=bool(gateway_type),
    )
    if not gateway:
        detail_msg = (
            f"Requested payment gateway '{gateway_type}' is not configured or enabled."
            if gateway_type
            else "Platform payment gateway not configured. Please contact admin."
        )
        raise HTTPException(status_code=400, detail=detail_msg)

    subscriber = await _op.db.subscribers.find_one({"id": invoice["subscriber_id"], "deleted_at": None}, {"_id": 0})
    gw_type = gateway["gateway_type"]
    try:
        if gw_type == "cashfree":
            from services.cashfree_service import CashfreeService
            cf = CashfreeService(gateway["api_key"], gateway["api_secret"], gateway.get("environment"))
            link_id = f"INVLINK_{invoice['id'][:16]}_{datetime.now(timezone.utc).strftime('%H%M%S')}"
            payment_link = await cf.create_payment_link(
                link_id=link_id,
                amount=invoice["final_amount"],
                purpose=f"Invoice {invoice['invoice_number']}",
                customer_name=subscriber["name"] if subscriber else "",
                customer_email=subscriber.get("email", "") if subscriber else "",
                customer_phone=subscriber.get("whatsapp_number", "") if subscriber else "",
                notes={"invoice_id": invoice["id"], "invoice_number": invoice["invoice_number"]},
            )
            qr_code = cf.generate_qr_code(payment_link["short_url"])
        else:
            from services.razorpay_service import RazorpayService
            razorpay_service = RazorpayService(gateway["api_key"], gateway["api_secret"])
            payment_link = razorpay_service.create_payment_link(
                amount=invoice["final_amount"],
                description=f"Invoice {invoice['invoice_number']}",
                customer_name=subscriber["name"] if subscriber else "",
                customer_email=subscriber.get("email", "") if subscriber else "",
                customer_phone=subscriber.get("whatsapp_number", "") if subscriber else "",
                invoice_number=invoice["invoice_number"]
            )
            qr_code = razorpay_service.generate_qr_code(payment_link["short_url"])

        await _op.db.invoices.update_one(
            {"id": invoice_id},
            {"$set": {
                "payment_link": payment_link["short_url"],
                "payment_link_id": payment_link["id"],
                "payment_gateway": gw_type,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }}
        )
        return PaymentLinkResponse(
            payment_link=payment_link["short_url"], payment_link_id=payment_link["id"],
            qr_code=qr_code, amount=invoice["final_amount"]
        )
    except Exception as e:
        logger.error(f"Payment link creation failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create payment link: {e}")


@router.get("/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(invoice_id: str, current_user: dict = Depends(_op.require_staff_permission("view_invoices"))):
    from services.pdf_service import InvoicePDFService
    invoice = await _op.db.invoices.find_one(
        {"id": invoice_id, "operator_id": current_user["operator_id"], "deleted_at": None}, {"_id": 0}
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    subscriber = await _op.db.subscribers.find_one({"id": invoice["subscriber_id"], "deleted_at": None}, {"_id": 0})
    plan = await _op.db.operator_plans.find_one({"id": invoice["plan_id"], "deleted_at": None}, {"_id": 0})
    inv_settings = await _op.db.invoice_settings.find_one(
        {"operator_id": current_user["operator_id"]}, {"_id": 0}
    )
    invoice_settings = normalize_invoice_settings(inv_settings, operator)
    template = invoice_settings.get("invoice_template", "classic")

    def _render_pdf() -> bytes:
        qr_code = None
        if invoice.get("payment_link"):
            try:
                from services.cashfree_service import CashfreeService
                qr_code = CashfreeService.generate_qr_code(invoice["payment_link"])
            except Exception:
                pass
        pdf_service = InvoicePDFService()
        return pdf_service.generate_invoice_pdf(
            invoice_data=invoice, operator_data={**(operator or {}), **invoice_settings},
            subscriber_data=subscriber or {}, plan_data=plan or {}, qr_code_base64=qr_code,
            template=template,
        )

    pdf_bytes = await asyncio.to_thread(_render_pdf)
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Invoice_{invoice['invoice_number']}.pdf"}
    )


