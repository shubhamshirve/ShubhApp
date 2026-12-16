"""Operator announcements and dashboard metrics."""
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Request
from fastapi.responses import Response
from pydantic import BaseModel
import calendar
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

# ─── Announcements ─────────────────────────────────────────────────────────

async def _send_announcement_notifications(
    announcement_id: str,
    operator_id: str,
    title: str,
    message: str,
    send_whatsapp: bool,
    send_email: bool,
    sub_query: dict,
    target_db=None,
):
    """Background daemon-thread task: fetch recipients and send WA + email notifications."""
    import asyncio
    worker_db = target_db if target_db is not None else _op.db
    whatsapp_count = 0
    email_count = 0

    try:
        if not send_whatsapp and not send_email:
            return

        subscribers = await worker_db.subscribers.find(
            sub_query,
            {"_id": 0, "id": 1, "name": 1, "whatsapp_number": 1, "email": 1, "address": 1, "plans": 1, "status": 1},
        ).to_list(None)
        if not subscribers:
            logger.info(f"Announcement {announcement_id}: no subscribers matched query.")
            return

        sem = asyncio.Semaphore(10)

        # Get WhatsApp template settings for announcements
        wa_config = await _op._get_platform_whatsapp_config()
        template_settings = await _op._get_whatsapp_template_settings()
        announcement_template = template_settings.get("announcement_template", "") if template_settings else ""
        use_template = bool(wa_config and announcement_template)

        # Send WhatsApp notifications if enabled
        if send_whatsapp:
            if use_template:
                from services.whatsapp_service import WhatsAppService, resolve_template_variables, log_whatsapp_message

                tmpl_doc = await worker_db.whatsapp_templates.find_one(
                    {"template_name": announcement_template, "deleted_at": None}, {"_id": 0}
                )

                if tmpl_doc:
                    wa_service = WhatsAppService(wa_config["phone_number_id"], wa_config["access_token"])
                    body_vars = tmpl_doc.get("body_variables", [])
                    hdr_type = tmpl_doc.get("header_type", "none")
                    hdr_params = None

                    if hdr_type == "image":
                        fixed_url = tmpl_doc.get("header_image_url", "")
                        if fixed_url:
                            hdr_params = [fixed_url]

                    operator = await worker_db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
                    language_code = tmpl_doc.get("language_code", "en")

                    async def _send_wa_one(sub):
                        if not sub.get("whatsapp_number"):
                            return 0
                        async with sem:
                            try:
                                announcement_data = {
                                    "title": title,
                                    "message": message,
                                    "operator_id": operator_id,
                                    "_operator": operator,
                                }
                                res = await resolve_template_variables(worker_db, body_vars, announcement_data, sub)
                                result = await wa_service.send_template_message(
                                    recipient_phone=sub["whatsapp_number"],
                                    template_name=announcement_template,
                                    language_code=language_code,
                                    variables=res["body"],
                                    header_params=hdr_params,
                                    header_type=hdr_type,
                                )
                                if result:
                                    logger.info(f"Sent announcement via template to {sub['whatsapp_number']}")
                                    try:
                                        _msg_id = (result.get("messages") or [{}])[0].get("id", "")
                                        _wa_id = (result.get("contacts") or [{}])[0].get("wa_id", "")
                                        await log_whatsapp_message(
                                            worker_db,
                                            operator_id=operator_id,
                                            template_name=announcement_template,
                                            template_category="announcement",
                                            recipient_phone=sub["whatsapp_number"],
                                            status="sent",
                                            message_id=_msg_id,
                                            wa_id=_wa_id,
                                            trigger="manual_announcement",
                                        )
                                    except Exception as _log_err:
                                        logger.warning(f"Announcement WA log failed: {_log_err}")
                                    return 1
                            except Exception as e:
                                logger.error(f"Failed to send announcement template to {sub['whatsapp_number']}: {e}")
                        return 0

                    wa_results = await asyncio.gather(*(_send_wa_one(s) for s in subscribers))
                    whatsapp_count += sum(wa_results)
                else:
                    logger.warning(f"Announcement template '{announcement_template}' not found, falling back to queue")
                    use_template = False

            # Fallback: Queue plain text messages in batch
            if not use_template:
                now_iso = datetime.now(timezone.utc).isoformat()
                notifications = [
                    {
                        "id": _op.generate_id(), "operator_id": operator_id,
                        "subscriber_id": sub["id"], "notification_type": "announcement",
                        "whatsapp_number": sub["whatsapp_number"],
                        "message": f"*{title}*\n\n{message}",
                        "status": "pending", "created_at": now_iso,
                    }
                    for sub in subscribers if sub.get("whatsapp_number")
                ]
                if notifications:
                    if hasattr(worker_db.notification_queue, "insert_many"):
                        await worker_db.notification_queue.insert_many(notifications)
                    else:
                        for n in notifications:
                            await worker_db.notification_queue.insert_one(n)
                    whatsapp_count += len(notifications)

        # Send emails if enabled
        if send_email:
            try:
                settings = await worker_db.global_settings.find_one({"type": "platform"}, {"_id": 0})
                resend_api_key = (settings or {}).get("resend_api_key", "")
                resend_from_email = (settings or {}).get("resend_from_email", "")

                if resend_api_key and resend_from_email:
                    from services.email_service import ResendEmailService
                    email_service = ResendEmailService(resend_api_key, resend_from_email)
                    html_content = f"""
                    <h2>{title}</h2>
                    <p>{message}</p>
                    <hr>
                    <p style="font-size: 12px; color: #666;">
                        This is an announcement from your operator.
                        If you no longer wish to receive these emails, please contact your operator.
                    </p>
                    """

                    async def _send_email_one(sub):
                        if not sub.get("email"):
                            return 0
                        async with sem:
                            try:
                                await email_service.send_email(
                                    to_email=sub["email"],
                                    subject=f"Announcement: {title}",
                                    html=html_content,
                                    text=f"{title}\n\n{message}",
                                )
                                return 1
                            except Exception as e:
                                logger.warning(f"Failed to send email to {sub['email']}: {e}")
                                return 0

                    email_results = await asyncio.gather(*(_send_email_one(s) for s in subscribers))
                    email_count += sum(email_results)
            except Exception as e:
                logger.warning(f"Email service unavailable for announcements: {e}")

        logger.info(
            f"Announcement {announcement_id} notifications done: "
            f"whatsapp={whatsapp_count}, email={email_count}"
        )
    except Exception as exc:
        logger.error(f"Announcement background task failed for {announcement_id}: {exc}")


@router.post("/announcements")
async def create_announcement(
    data: AnnouncementCreate,
    current_user: dict = Depends(_op.require_operator),
):
    if await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    # Check announcement addon
    if not await _op._has_addon(current_user["operator_id"], "announcement"):
        raise HTTPException(status_code=403, detail="Announcement add-on is not enabled for your plan.")

    # Enforce max 6 announcements per week
    now = datetime.now(timezone.utc)
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    week_count = await _op.db.announcements.count_documents({
        "operator_id": current_user["operator_id"],
        "created_at": {"$gte": week_start}
    })
    if week_count >= 6:
        raise HTTPException(status_code=429, detail="Weekly announcement limit reached (max 6 per week).")

    if data.send_to_all:
        sub_query = {"operator_id": current_user["operator_id"], "status": "active", "deleted_at": None}
    else:
        sub_query = {"id": {"$in": data.subscriber_ids or []}, "operator_id": current_user["operator_id"], "deleted_at": None}

    recipient_count = await _op.db.subscribers.count_documents(sub_query)

    announcement = {
        "id": _op.generate_id(), "operator_id": current_user["operator_id"],
        "title": data.title, "message": data.message,
        "recipient_count": recipient_count, "sent_via_whatsapp": data.send_whatsapp,
        "sent_via_email": data.send_email,
        "created_by": current_user["id"], "created_at": now.isoformat()
    }
    await _op.db.announcements.insert_one(announcement)
    announcement.pop("_id", None)

    run_id = ""
    if data.send_whatsapp or data.send_email:
        run_id, _ = _op.spawn_background_thread(
            lambda worker_db: _op._send_announcement_notifications(
                announcement_id=announcement["id"],
                operator_id=current_user["operator_id"],
                title=data.title,
                message=data.message,
                send_whatsapp=data.send_whatsapp,
                send_email=data.send_email,
                sub_query=sub_query,
                target_db=worker_db,
            ),
            name=f"announcement-{announcement['id'][:8]}",
            target_db=_op.db,
        )

    return {
        "status": "started" if (data.send_whatsapp or data.send_email) else "created",
        "run_id": run_id,
        "message": "Announcement created and notifications are being sent in the background.",
        "recipients": recipient_count,
        "whatsapp_queued": data.send_whatsapp,
        "email_queued": data.send_email,
    }


@router.get("/announcements")
async def get_announcements(current_user: dict = Depends(_op.require_operator)):
    announcements = await _op.db.announcements.find(
        {"operator_id": current_user["operator_id"]}, {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    # Calculate weekly limit status
    now = datetime.now(timezone.utc)
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    week_count = await _op.db.announcements.count_documents({
        "operator_id": current_user["operator_id"],
        "created_at": {"$gte": week_start}
    })
    
    return {
        "announcements": announcements,
        "weekly_limit": 6,
        "this_week_count": week_count,
        "remaining_this_week": max(0, 6 - week_count)
    }


# ─── Dashboard ──────────────────────────────────────────────────────────────

def _build_next_three_month_buckets(today_d: date_type) -> list[dict]:
    """Build ordered month buckets for the next 3 calendar months."""
    first_of_this_month = today_d.replace(day=1)
    buckets = []
    for offset in range(1, 4):
        m_start = first_of_this_month + relativedelta(months=offset)
        m_end = m_start + relativedelta(months=1) - timedelta(days=1)
        buckets.append({
            "month": m_start.strftime("%Y-%m"),
            "label": m_start.strftime("%B %Y"),
            "short_label": m_start.strftime("%b %Y"),
            "start": m_start,
            "end": m_end,
            "estimated_value": 0.0,
            "subscriber_ids": set(),
            "plan_count": 0,
        })
    return buckets


async def _compute_monthly_estimates(
    operator_id: str,
    operator: Optional[dict],
    today_d: date_type,
) -> list[dict]:
    """Estimate total monthly invoice value to be generated across the next 3 calendar months."""
    from services.invoice_helpers import get_applicable_plan_discount

    buckets = _build_next_three_month_buckets(today_d)
    window_start = buckets[0]["start"]
    window_end = buckets[-1]["end"]

    days_before = 3
    if hasattr(_op.db, "global_settings"):
        gs = await _op.db.global_settings.find_one({"type": "platform"}, {"_id": 0, "auto_invoice_days_before": 1}) or {}
        try:
            days_before = max(0, min(15, int(gs.get("auto_invoice_days_before", 3) or 0)))
        except (TypeError, ValueError):
            days_before = 3

    plan_map: dict[str, dict] = {}
    if hasattr(_op.db, "operator_plans"):
        op_plans = await _op.db.operator_plans.find(
            {"operator_id": operator_id, "deleted_at": None},
            {"_id": 0},
        ).to_list(None)
        plan_map = {p["id"]: p for p in op_plans if p.get("id")}

    subscribers: list[dict] = []
    if hasattr(_op.db, "subscribers") and plan_map:
        subscribers = await _op.db.subscribers.find(
            {"operator_id": operator_id, "status": "active", "deleted_at": None},
            {"_id": 0, "id": 1, "plans": 1},
        ).to_list(None)

    can_charge_gst = bool(operator and operator.get("charge_gst") and operator.get("gst_number"))
    validity_months = _op._VALIDITY_MONTHS

    for sub in subscribers:
        sub_id = sub.get("id")
        for p_info in (sub.get("plans") or []):
            if p_info.get("status") != "active":
                continue
            plan = plan_map.get(p_info.get("plan_id"))
            if not plan:
                continue

            base_validity = plan.get("validity", "monthly")
            effective_validity = p_info.get("selected_validity") or base_validity
            svc_months = max(1, int(validity_months.get(effective_validity, 1)))
            base_amount = _op._price_for_tenure(
                float(plan.get("price") or 0),
                base_validity,
                effective_validity,
            )
            discount = get_applicable_plan_discount(
                p_info,
                effective_validity,
                base_amount,
                plan_base_validity=base_validity,
            )

            tax_amount = 0.0
            tax_pct = float(plan.get("tax_percentage") or 0)
            tax_type = plan.get("tax_type") or "none"
            if can_charge_gst and tax_pct > 0:
                taxable = max(0.0, base_amount - discount)
                if tax_type == "exclusive":
                    tax_amount = taxable * (tax_pct / 100.0)
                elif tax_type == "inclusive":
                    tax_amount = taxable - (taxable / (1.0 + tax_pct / 100.0))

            plan_final = round(
                max(0.0, base_amount - discount) + (tax_amount if tax_type == "exclusive" else 0.0),
                2,
            )
            if plan_final <= 0:
                continue

            expiry_ymd = _op._to_ymd(p_info.get("plan_expiry_date"))
            if expiry_ymd:
                try:
                    cur_expiry = date_type.fromisoformat(expiry_ymd)
                except ValueError:
                    continue
                while cur_expiry < today_d:
                    next_exp = cur_expiry + relativedelta(months=svc_months) - timedelta(days=1)
                    if next_exp <= cur_expiry:
                        next_exp = cur_expiry + relativedelta(months=svc_months)
                    cur_expiry = next_exp

                guard = 0
                while (cur_expiry - timedelta(days=days_before)) <= window_end and guard < 24:
                    guard += 1
                    gen_date = cur_expiry - timedelta(days=days_before)
                    if window_start <= gen_date <= window_end:
                        for b in buckets:
                            if b["start"] <= gen_date <= b["end"]:
                                b["estimated_value"] += plan_final
                                if sub_id:
                                    b["subscriber_ids"].add(sub_id)
                                b["plan_count"] += 1
                                break
                    next_exp = cur_expiry + relativedelta(months=svc_months) - timedelta(days=1)
                    if next_exp <= cur_expiry:
                        next_exp = cur_expiry + relativedelta(months=svc_months)
                    cur_expiry = next_exp
            else:
                # Legacy billing_date subscribers without plan_expiry_date
                try:
                    billing_day = max(1, min(31, int(p_info.get("billing_date") or today_d.day)))
                except (TypeError, ValueError):
                    billing_day = today_d.day
                last_day_this = calendar.monthrange(today_d.year, today_d.month)[1]
                cur_bill = today_d.replace(day=min(billing_day, last_day_this))
                if cur_bill < today_d:
                    nxt = cur_bill + relativedelta(months=1)
                    last_day_nxt = calendar.monthrange(nxt.year, nxt.month)[1]
                    cur_bill = nxt.replace(day=min(billing_day, last_day_nxt))

                guard = 0
                while cur_bill <= window_end and guard < 24:
                    guard += 1
                    if window_start <= cur_bill <= window_end:
                        for b in buckets:
                            if b["start"] <= cur_bill <= b["end"]:
                                b["estimated_value"] += plan_final
                                if sub_id:
                                    b["subscriber_ids"].add(sub_id)
                                b["plan_count"] += 1
                                break
                    nxt = cur_bill + relativedelta(months=svc_months)
                    last_day_nxt = calendar.monthrange(nxt.year, nxt.month)[1]
                    cur_bill = nxt.replace(day=min(billing_day, last_day_nxt))

    return [
        {
            "month": b["month"],
            "label": b["label"],
            "short_label": b["short_label"],
            "estimated_value": round(b["estimated_value"], 2),
            "invoice_count": len(b["subscriber_ids"]),
            "plan_count": b["plan_count"],
        }
        for b in buckets
    ]


@router.get("/dashboard")
async def get_operator_dashboard(current_user: dict = Depends(_op.require_operator)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Use admin dashboard")
    operator_id = current_user["operator_id"]
    await _op.sync_overdue_invoices(_op.db, operator_id=operator_id)
    total_subscribers = await _op.db.subscribers.count_documents({"operator_id": operator_id, "deleted_at": None})
    active_subscribers = await _op.db.subscribers.count_documents({"operator_id": operator_id, "status": "active", "deleted_at": None})
    total_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "deleted_at": None})
    pending_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "pending", "deleted_at": None})
    overdue_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "overdue", "deleted_at": None})
    paid_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "paid", "deleted_at": None})
    cancelled_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "cancelled", "deleted_at": None})
    collected_invoice_list = await _op.db.invoices.find(
        {"operator_id": operator_id, "status": {"$in": ["paid", "partial"]}, "deleted_at": None},
        {"_id": 0, "status": 1, "final_amount": 1, "amount_paid": 1, "payments_received": 1, "paid_at": 1, "updated_at": 1, "created_at": 1}
    ).to_list(None)
    total_revenue = round(sum(_op.get_invoice_collected_amount(inv) for inv in collected_invoice_list), 2)
    operator = await _op.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    access_state = await _op.get_operator_access_state(operator_id)
    # Fetch plan limits
    max_subscribers = None
    max_staff = None
    if operator and operator.get("saas_plan_id"):
        sp = await _op.db.saas_plans.find_one({"id": operator["saas_plan_id"], "deleted_at": None}, {"_id": 0})
        if sp:
            max_subscribers = sp.get("max_subscribers")
            # Use operator-level max_staff override if set (staff_management addon)
            max_staff = operator.get("max_staff") or sp.get("max_staff")
    current_staff = await _op.db.users.count_documents({"operator_id": operator_id, "role": "staff", "deleted_at": None})
    slots_remaining = max(0, max_subscribers - total_subscribers) if max_subscribers is not None else None

    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if month_start.month == 12:
        next_month_start = month_start.replace(year=month_start.year + 1, month=1)
    else:
        next_month_start = month_start.replace(month=month_start.month + 1)

    month_invoice_docs = await _op.db.invoices.find(
        {
            "operator_id": operator_id,
            "deleted_at": None,
            "created_at": {"$gte": month_start.isoformat(), "$lt": next_month_start.isoformat()},
        },
        {"_id": 0, "final_amount": 1, "status": 1, "amount_paid": 1, "payments_received": 1}
    ).to_list(None)
    month_start_iso = month_start.isoformat()
    next_month_start_iso = next_month_start.isoformat()
    total_value_received_this_month = 0.0
    for inv in collected_invoice_list:
        if inv.get("status") == "paid":
            paid_ts = inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at") or ""
            if month_start_iso <= paid_ts < next_month_start_iso:
                total_value_received_this_month += float(inv.get("final_amount") or 0)
        elif inv.get("status") == "partial":
            pr = inv.get("payments_received") or []
            if pr:
                for rec in pr:
                    rec_ts = rec.get("date") or ""
                    if month_start_iso <= rec_ts < next_month_start_iso:
                        total_value_received_this_month += float(rec.get("amount") or 0)
            else:
                paid_ts = inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at") or ""
                if month_start_iso <= paid_ts < next_month_start_iso:
                    total_value_received_this_month += float(inv.get("amount_paid") or 0)

    total_invoice_value_this_month = round(sum(inv.get("final_amount", 0) for inv in month_invoice_docs), 2)
    total_value_pending_this_month = round(
        sum(_op.get_invoice_pending_amount(inv) for inv in month_invoice_docs),
        2,
    )
    total_value_received_this_month = round(total_value_received_this_month, 2)
    pending_invoice_docs = await _op.db.invoices.find(
        {"operator_id": operator_id, "deleted_at": None, "status": {"$in": ["pending", "overdue", "partial"]}},
        {"_id": 0, "status": 1, "final_amount": 1, "amount_paid": 1, "payments_received": 1}
    ).to_list(None)
    total_pending_value = round(
        sum(_op.get_invoice_pending_amount(inv) for inv in pending_invoice_docs),
        2,
    )
    monthly_estimates = await _compute_monthly_estimates(operator_id, operator, now.date())
    return {
        "total_subscribers": total_subscribers, "active_subscribers": active_subscribers,
        "total_invoices": total_invoices, "pending_invoices": pending_invoices,
        "overdue_invoices": overdue_invoices, "paid_invoices": paid_invoices,
        "cancelled_invoices": cancelled_invoices,
        "total_revenue": total_revenue,
        "total_invoice_value_this_month": total_invoice_value_this_month,
        "total_value_received_this_month": total_value_received_this_month,
        "total_value_pending_this_month": total_value_pending_this_month,
        "total_pending_value": total_pending_value,
        "monthly_estimates": monthly_estimates,
        "is_read_only": access_state["is_read_only"],
        "maintenance_mode": access_state["maintenance_mode"],
        "maintenance_message": access_state["maintenance_message"],
        "subscription_ends_at": operator.get("subscription_ends_at") if operator else None,
        "trial_ends_at": operator.get("trial_ends_at") if operator else None,
        "status": operator.get("status") if operator else "unknown",
        "max_subscribers": max_subscribers,
        "subscriber_slots_remaining": slots_remaining,
        "max_staff": max_staff,
        "current_staff": current_staff,
    }


