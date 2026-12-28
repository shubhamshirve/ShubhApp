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
    current_user: dict = Depends(_op.require_operator_no_staff),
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
async def get_announcements(current_user: dict = Depends(_op.require_operator_no_staff)):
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
    from services.monthly_estimates_service import build_next_three_month_buckets
    return build_next_three_month_buckets(today_d)


async def _compute_monthly_estimates(
    operator_id: str,
    operator: Optional[dict],
    today_d: date_type,
) -> list[dict]:
    """Estimate total monthly invoice value to be generated across the next 3 calendar months."""
    from services.monthly_estimates_service import compute_monthly_estimates_for_operator
    return await compute_monthly_estimates_for_operator(_op.db, operator_id, operator, today_d)


@router.get("/dashboard")
async def get_operator_dashboard(current_user: dict = Depends(_op.require_operator)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Use admin dashboard")
    operator_id = current_user["operator_id"]
    is_staff_user = current_user.get("role") == "staff"
    can_view_subscribers = _op.has_staff_permission(current_user, "view_subscribers")
    can_view_invoices = _op.has_staff_permission(current_user, "view_invoices")
    can_manage_expenses = _op.has_staff_permission(current_user, "manage_expenses")

    if not is_staff_user or can_view_invoices:
        await _op.sync_overdue_invoices(_op.db, operator_id=operator_id)

    total_subscribers = None
    active_subscribers = None
    if not is_staff_user or can_view_subscribers:
        total_subscribers = await _op.db.subscribers.count_documents({"operator_id": operator_id, "deleted_at": None})
        active_subscribers = await _op.db.subscribers.count_documents({"operator_id": operator_id, "status": "active", "deleted_at": None})

    total_invoices = None
    pending_invoices = None
    overdue_invoices = None
    paid_invoices = None
    cancelled_invoices = None
    if not is_staff_user or can_view_invoices:
        total_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "deleted_at": None})
        pending_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "pending", "deleted_at": None})
        overdue_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "overdue", "deleted_at": None})
        paid_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "paid", "deleted_at": None})
        cancelled_invoices = await _op.db.invoices.count_documents({"operator_id": operator_id, "status": "cancelled", "deleted_at": None})

    operator = await _op.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    access_state = await _op.get_operator_access_state(operator_id)
    now = datetime.now(timezone.utc)

    from services.monthly_estimates_service import get_cached_monthly_estimates
    from services.expense_service import (
        aggregate_expenses_by_category,
        ensure_operator_monthly_salaries,
        ist_today,
    )

    today_ist = ist_today(now)
    exp_month_start = today_ist.replace(day=1)
    exp_month_end = (exp_month_start + relativedelta(months=1)) - timedelta(days=1)

    expenses_this_month = None
    if not is_staff_user or can_manage_expenses:
        if not is_staff_user:
            await ensure_operator_monthly_salaries(
                _op.db,
                operator_id,
                target_month=today_ist.strftime("%Y-%m"),
                now_utc=now,
            )
        expenses_this_month = await aggregate_expenses_by_category(
            _op.db,
            operator_id,
            start_date=exp_month_start.isoformat(),
            end_date=exp_month_end.isoformat(),
            include_salary=(not is_staff_user),
        )

    if is_staff_user:
        return {
            "total_subscribers": total_subscribers,
            "active_subscribers": active_subscribers,
            "total_invoices": total_invoices,
            "pending_invoices": pending_invoices,
            "overdue_invoices": overdue_invoices,
            "paid_invoices": paid_invoices,
            "cancelled_invoices": cancelled_invoices,
            "total_revenue": None,
            "total_invoice_value_this_month": None,
            "total_value_received_this_month": None,
            "total_value_pending_this_month": None,
            "total_pending_value": None,
            "expenses_this_month": expenses_this_month,
            "monthly_estimates": [],
            "monthly_estimates_updated_at": None,
            "is_read_only": access_state["is_read_only"],
            "maintenance_mode": access_state["maintenance_mode"],
            "maintenance_message": access_state["maintenance_message"],
            "subscription_ends_at": None,
            "trial_ends_at": None,
            "status": operator.get("status") if operator else "unknown",
            "max_subscribers": None,
            "subscriber_slots_remaining": None,
            "max_staff": None,
            "current_staff": None,
        }

    collected_invoice_list = await _op.db.invoices.find(
        {"operator_id": operator_id, "status": {"$in": ["paid", "partial"]}, "deleted_at": None},
        {"_id": 0, "status": 1, "final_amount": 1, "amount_paid": 1, "payments_received": 1, "paid_at": 1, "updated_at": 1, "created_at": 1}
    ).to_list(None)
    total_revenue = round(sum(_op.get_invoice_collected_amount(inv) for inv in collected_invoice_list), 2)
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

    monthly_estimates, monthly_estimates_updated_at = await get_cached_monthly_estimates(
        _op.db,
        operator_id,
        operator,
        now_utc=now,
    )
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
        "expenses_this_month": expenses_this_month,
        "monthly_estimates": monthly_estimates,
        "monthly_estimates_updated_at": monthly_estimates_updated_at,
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


