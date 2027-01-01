"""
Cron Job Services for Auto Invoice Generation and Reminders
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
from dateutil.relativedelta import relativedelta

logger = logging.getLogger(__name__)

from services.global_settings_store import get_global_settings_doc


async def _stream_cursor(cursor, batch_size: int = 500):
    """Stream all documents from a Motor or test cursor without bounded to_list() caps."""
    if hasattr(cursor, "batch_size"):
        cursor = cursor.batch_size(batch_size)
    if hasattr(cursor, "__aiter__"):
        async for doc in cursor:
            yield doc
        return
    for doc in await cursor.to_list(None):
        yield doc

async def get_maintenance_state(db) -> Dict[str, Any]:
    settings = await get_global_settings_doc({"type": "platform"}, {"_id": 0}) or {}
    return {
        "maintenance_mode": bool(settings.get("maintenance_mode", False)),
        "maintenance_message": settings.get("maintenance_message") or "The app is under maintenance.",
    }


async def log_cron_execution(db, job_id: str, status: str, results: dict = None, error: str = None):
    """Log cron job execution to audit_logs collection."""
    try:
        from utils import generate_id
        now = datetime.now(timezone.utc)
        audit_log = {
            "id": generate_id(),
            "user_id": "system",
            "user_name": "Scheduler",
            "role": "system",
            "action": "cron_executed",
            "module": "cron_jobs",
            "old_value": None,
            "new_value": {
                "job_id": job_id,
                "status": status,
                "results": results or {},
                "error": error,
                "executed_at": now.isoformat(),
            },
            "ip_address": None,
            "operator_id": None,
            "created_at": now.isoformat(),
        }
        await db.audit_logs.insert_one(audit_log)
    except Exception as e:
        logger.warning(f"Failed to log cron execution to audit_logs: {e}")

class CronJobService:
    """Service for scheduled tasks like invoice generation and reminders"""
    
    def __init__(self, db, razorpay_service=None, whatsapp_service=None, pdf_service=None):
        self.db = db
        self.razorpay = razorpay_service
        self.whatsapp = whatsapp_service
        self.pdf = pdf_service
    
    async def generate_upcoming_invoices(self, days_before: int = 3) -> Dict[str, Any]:
        """
        Auto-generate invoices for subscribers with billing date approaching
        """
        results = {
            "total_checked": 0,
            "invoices_generated": 0,
            "errors": []
        }
        maintenance = await get_maintenance_state(self.db)
        if maintenance["maintenance_mode"]:
            return {**results, "skipped": True, "reason": maintenance["maintenance_message"]}

        now = datetime.now(timezone.utc)
        today_str = now.strftime("%Y-%m-%d")
        target_str = (now + timedelta(days=days_before)).strftime("%Y-%m-%d")

        operators_cursor = self.db.operators.find({
            "status": {"$nin": ["suspended", "deleted"]},
            "wallet_suspended": {"$ne": True},
            "is_demo": {"$ne": True},
            "deleted_at": None
        }, {"_id": 0})

        async for operator in _stream_cursor(operators_cursor):
            try:
                # Skip if operator wallet balance is below ₹50
                op_wallet = await self.db.operator_wallets.find_one({"operator_id": operator["id"]}, {"_id": 0})
                if (op_wallet or {}).get("balance", 0) < 50:
                    logger.info(f"Skipping auto-invoice for {operator.get('company_name', operator['id'])}: wallet balance below ₹50")
                    continue

                # ── Expiry-date approach: find subscribers whose plan expires within days_before ──
                # Also include legacy billing_date subscribers that haven't been migrated yet
                expiry_cursor = self.db.subscribers.find({
                    "operator_id": operator["id"],
                    "status": "active",
                    "plans": {
                        "$elemMatch": {
                            "status": "active",
                            "plan_expiry_date": {"$gte": today_str, "$lte": target_str}
                        }
                    },
                    "deleted_at": None
                }, {"_id": 0})

                target_day = (now + timedelta(days=days_before)).day
                legacy_cursor = self.db.subscribers.find({
                    "operator_id": operator["id"],
                    "status": "active",
                    "plans": {
                        "$elemMatch": {
                            "billing_date": target_day,
                            "status": "active",
                            "plan_expiry_date": {"$exists": False}
                        }
                    },
                    "deleted_at": None
                }, {"_id": 0})

                seen_ids: set[str] = set()

                async def _iter_operator_subscribers():
                    async for sub in _stream_cursor(expiry_cursor):
                        seen_ids.add(sub["id"])
                        yield sub
                    async for sub in _stream_cursor(legacy_cursor):
                        if sub["id"] not in seen_ids:
                            seen_ids.add(sub["id"])
                            yield sub

                async for subscriber in _iter_operator_subscribers():
                    results["total_checked"] += 1
                    try:
                        # ── Expiry-date plans ─────────────────────────────────
                        plans_due_expiry = [
                            p for p in subscriber.get("plans", [])
                            if p.get("status") == "active"
                            and p.get("plan_expiry_date")
                            and today_str <= p["plan_expiry_date"] <= target_str
                        ]
                        # ── Legacy billing_date plans (no expiry date yet) ────
                        plans_due_legacy = [
                            p for p in subscriber.get("plans", [])
                            if p.get("status") == "active"
                            and not p.get("plan_expiry_date")
                            and p.get("billing_date") == target_day
                        ]
                        plans_to_bill = plans_due_expiry + plans_due_legacy

                        if not plans_to_bill:
                            continue

                        # ── Expiry-date plans: no duplicate check needed ──────
                        # The expiry date IS the deduplication — a plan only appears
                        # in the query when it is actually expiring soon.

                        # ── Legacy plans: per-plan duplicate check still needed ─
                        if plans_due_legacy:
                            filtered_legacy = []
                            for p in plans_due_legacy:
                                plan_id = p.get("plan_id")
                                plan_validity = p.get("validity", "monthly")
                                if plan_id:
                                    already = await self._check_plan_recently_billed(
                                        operator["id"], subscriber["id"], plan_id, now, plan_validity
                                    )
                                else:
                                    already = await self._check_existing_invoice(
                                        operator["id"], subscriber["id"], now, plan_validity
                                    )
                                if not already:
                                    filtered_legacy.append(p)
                            plans_to_bill = plans_due_expiry + filtered_legacy

                        if not plans_to_bill:
                            continue

                        # One invoice per plan — clear 1-to-1 expiry tracking
                        for plan_entry in plans_to_bill:
                            try:
                                invoice = await self._create_auto_invoice(operator, subscriber, [plan_entry])
                                if invoice:
                                    results["invoices_generated"] += 1
                                    logger.info(
                                        f"Generated invoice {invoice['invoice_number']} "
                                        f"for {subscriber['name']} / plan {plan_entry.get('plan_id')}"
                                    )
                            except Exception as _plan_err:
                                error_msg = f"Error generating invoice for {subscriber['name']} plan {plan_entry.get('plan_id')}: {str(_plan_err)}"
                                logger.error(error_msg)
                                results["errors"].append(error_msg)

                    except Exception as e:
                        error_msg = f"Error generating invoice for {subscriber['name']}: {str(e)}"
                        logger.error(error_msg)
                        results["errors"].append(error_msg)
                        
            except Exception as e:
                logger.error(f"Error processing operator {operator['company_name']}: {str(e)}")
        
        return results
    
    async def send_overdue_reminders(self, days_overdue: int = 1) -> Dict[str, Any]:
        """
        Send reminders for overdue invoices
        """
        results = {
            "total_overdue": 0,
            "reminders_sent": 0,
            "errors": []
        }
        maintenance = await get_maintenance_state(self.db)
        if maintenance["maintenance_mode"]:
            return {**results, "skipped": True, "reason": maintenance["maintenance_message"]}

        from services.invoice_helpers import sync_overdue_invoices
        await sync_overdue_invoices(self.db)

        now = datetime.now(timezone.utc)
        cutoff_date = (now - timedelta(days=days_overdue)).isoformat()

        # Only process invoices for non-deleted operators
        active_operator_ids = [
            op["id"]
            async for op in _stream_cursor(
                self.db.operators.find({"deleted_at": None, "is_demo": {"$ne": True}}, {"_id": 0, "id": 1})
            )
        ]

        overdue_cursor = self.db.invoices.find({
            "status": "pending",
            "due_date": {"$lt": cutoff_date},
            "deleted_at": None,
            "operator_id": {"$in": active_operator_ids}
        }, {"_id": 0})
        
        from services.whatsapp_service import get_whatsapp_service_async, log_whatsapp_message
        wa_service = await get_whatsapp_service_async()

        async for invoice in _stream_cursor(overdue_cursor):
            results["total_overdue"] += 1
            try:
                await self.db.invoices.update_one(
                    {"id": invoice["id"]},
                    {"$set": {"status": "overdue", "updated_at": now.isoformat()}}
                )
                
                subscriber = await self.db.subscribers.find_one(
                    {"id": invoice["subscriber_id"], "deleted_at": None},
                    {"_id": 0}
                )
                
                if subscriber and wa_service:
                    due_date = datetime.fromisoformat(invoice["due_date"].replace('Z', '+00:00'))
                    days = (now - due_date).days
                    
                    wa_result = await wa_service.send_payment_reminder(
                        recipient_phone=subscriber["whatsapp_number"],
                        customer_name=subscriber["name"],
                        invoice_number=invoice["invoice_number"],
                        amount_due=f"INR {invoice['final_amount']:,.2f}",
                        days_overdue=str(days),
                        payment_link=invoice.get("payment_link")
                    )
                    
                    results["reminders_sent"] += 1

                    # Log the sent message
                    try:
                        wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                        wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                        await log_whatsapp_message(
                            self.db,
                            operator_id=invoice.get("operator_id"),
                            template_name="payment_reminder",
                            template_category="payment_due_reminder",
                            recipient_phone=subscriber["whatsapp_number"],
                            status="sent",
                            message_id=wa_msg_id,
                            wa_id=wa_wa_id,
                            invoice_id=invoice["id"],
                            invoice_number=invoice["invoice_number"],
                            trigger="cron_reminder",
                            subscriber_id=subscriber.get("id"),
                            subscriber_name=subscriber.get("name"),
                        )
                    except Exception as log_e:
                        logger.warning(f"WhatsApp message log failed: {log_e}")
                    
            except Exception as e:
                error_msg = f"Error sending reminder for invoice {invoice['invoice_number']}: {str(e)}"
                logger.error(error_msg)
                results["errors"].append(error_msg)
        
        return results
    
    async def mark_overdue_invoices(self) -> Dict[str, Any]:
        """Automatically transition pending invoices past their due date to overdue."""
        results = {"marked_overdue": 0}
        maintenance = await get_maintenance_state(self.db)
        if maintenance["maintenance_mode"]:
            return {**results, "skipped": True, "reason": maintenance["maintenance_message"]}
        from services.invoice_helpers import sync_overdue_invoices
        results["marked_overdue"] = await sync_overdue_invoices(self.db)
        return results

    async def check_subscription_expiry(self) -> Dict[str, Any]:
        """
        Check and update operator subscription status
        """
        results = {
            "checked": 0,
            "expired": 0,
            "set_read_only": 0
        }
        maintenance = await get_maintenance_state(self.db)
        if maintenance["maintenance_mode"]:
            return {**results, "skipped": True, "reason": maintenance["maintenance_message"]}

        from services.invoice_helpers import sync_overdue_invoices
        await sync_overdue_invoices(self.db)

        now = datetime.now(timezone.utc)
        
        checked_ops = 0
        trial_cursor = self.db.operators.find({
            "status": "trial",
            "trial_ends_at": {"$lt": now.isoformat()},
            "deleted_at": None
        }, {"_id": 0})

        async for op in _stream_cursor(trial_cursor):
            checked_ops += 1
            await self.db.operators.update_one(
                {"id": op["id"]},
                {"$set": {"status": "expired", "is_read_only": True, "updated_at": now.isoformat()}}
            )
            results["expired"] += 1
        
        active_cursor = self.db.operators.find({
            "status": "active",
            "subscription_ends_at": {"$lt": now.isoformat()},
            "deleted_at": None
        }, {"_id": 0})

        async for op in _stream_cursor(active_cursor):
            checked_ops += 1
            await self.db.operators.update_one(
                {"id": op["id"]},
                {"$set": {"status": "expired", "is_read_only": True, "updated_at": now.isoformat()}}
            )
            results["set_read_only"] += 1
        
        results["checked"] = checked_ops
        
        return results
    
    async def _check_existing_invoice(
        self,
        operator_id: str,
        subscriber_id: str,
        current_date: datetime,
        validity: str = "monthly",
    ) -> bool:
        """
        Return True if a non-cancelled invoice already exists for this subscriber
        within the billing window for the given validity period.
        Used for single-plan subscribers (backward-compat).
        """
        validity_days = {
            "monthly": 28,
            "quarterly": 80,
            "half_yearly": 170,
            "yearly": 355,
        }
        window = validity_days.get(validity, 28)
        cutoff = (current_date - timedelta(days=window)).isoformat()

        existing = await self.db.invoices.find_one({
            "operator_id": operator_id,
            "subscriber_id": subscriber_id,
            "status": {"$nin": ["cancelled"]},
            "service_start_date": {"$gte": cutoff},
            "deleted_at": None
        })
        return existing is not None

    async def _check_plan_recently_billed(
        self,
        operator_id: str,
        subscriber_id: str,
        plan_id: str,
        current_date: datetime,
        validity: str = "monthly",
    ) -> bool:
        """
        Return True if THIS SPECIFIC plan has already been billed within its
        validity window.  Checks line_items.plan_id so that a yearly plan's
        355-day window does NOT block a co-assigned monthly plan from being
        billed every month.
        """
        validity_days = {
            "monthly": 28,
            "quarterly": 80,
            "half_yearly": 170,
            "yearly": 355,
        }
        window = validity_days.get(validity, 28)
        cutoff = (current_date - timedelta(days=window)).isoformat()

        existing = await self.db.invoices.find_one({
            "operator_id": operator_id,
            "subscriber_id": subscriber_id,
            "status": {"$nin": ["cancelled"]},
            "line_items": {"$elemMatch": {"plan_id": plan_id}},
            "service_start_date": {"$gte": cutoff},
            "deleted_at": None,
        })
        return existing is not None
    
    async def _create_auto_invoice(
        self,
        operator: Dict,
        subscriber: Dict,
        plans_to_bill: List[Dict]
    ) -> Dict[str, Any]:
        import uuid
        now = datetime.now(timezone.utc)
        can_charge_gst = operator.get("charge_gst") and operator.get("gst_number")
        
        line_items = []
        total_base = 0
        total_discount = 0
        total_tax = 0
        total_final = 0

        validity_months_map = {
            "monthly": 1,
            "quarterly": 3,
            "half_yearly": 6,
            "yearly": 12
        }

        for p_info in plans_to_bill:
            plan = await self.db.operator_plans.find_one(
                {"id": p_info["plan_id"], "deleted_at": None},
                {"_id": 0}
            )
            if not plan:
                continue

            validity = plan.get("validity", "monthly")
            # Use selected_validity from subscriber plan assignment if set
            effective_validity = p_info.get("selected_validity") or validity
            svc_months = validity_months_map.get(effective_validity, 1)

            # ── Use expiry-date approach if plan_expiry_date is set ───────────
            expiry_date_str = p_info.get("plan_expiry_date")
            if expiry_date_str:
                try:
                    # Previous tenure runs inclusively through plan_expiry_date, so
                    # the next billing period starts the following day.
                    service_start = (
                        datetime.strptime(expiry_date_str, "%Y-%m-%d") + timedelta(days=1)
                    ).replace(hour=0, minute=0, second=0, microsecond=0)
                except ValueError:
                    service_start = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
            else:
                # ── Legacy billing_date approach ──────────────────────────────
                billing_day = p_info.get("billing_date", now.day)
                try:
                    service_start = now.replace(day=billing_day, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
                except ValueError:
                    import calendar
                    last_day = calendar.monthrange(now.year, now.month)[1]
                    service_start = now.replace(day=last_day, hour=0, minute=0, second=0, microsecond=0, tzinfo=None)

            service_end = service_start + relativedelta(months=svc_months) - timedelta(days=1)

            # Price scaled to effective_validity
            base_months = validity_months_map.get(validity, 1)
            if effective_validity != validity and base_months > 0:
                base_amount = round(plan.get("price", 0) / base_months * svc_months, 2)
            else:
                base_amount = plan.get("price", 0)
            from services.invoice_helpers import get_applicable_plan_discount
            discount = get_applicable_plan_discount(
                p_info, effective_validity, base_amount, plan_base_validity=validity
            )

            tax_amount = 0
            if can_charge_gst and plan.get("tax_percentage", 0) > 0:
                taxable = base_amount - discount
                if plan.get("tax_type") == "exclusive":
                    tax_amount = taxable * (plan["tax_percentage"] / 100)
                elif plan.get("tax_type") == "inclusive":
                    tax_amount = taxable - (taxable / (1 + plan["tax_percentage"] / 100))

            final_amount = base_amount - discount + (tax_amount if plan.get("tax_type") == "exclusive" else 0)

            plan_buying = plan.get("buying_cost")
            snap_buying = None
            if plan_buying is not None:
                from services.invoice_helpers import _price_for_tenure
                snap_buying = _price_for_tenure(float(plan_buying), validity, effective_validity)

            line_items.append({
                "plan_id": plan["id"],
                "plan_name": plan["name"],
                "plan_description": plan.get("description"),
                "is_custom": False,
                "selected_validity": effective_validity,
                "base_amount": base_amount,
                "buying_cost": round(snap_buying, 2) if snap_buying is not None else None,
                "discount": discount,
                "tax_amount": round(tax_amount, 2),
                "final_amount": round(final_amount, 2),
                "service_start_date": service_start.isoformat(),
                "service_end_date": service_end.isoformat()
            })
            
            total_base += base_amount
            total_discount += discount
            total_tax += tax_amount
            total_final += final_amount

        if not line_items:
            return None

        first_service_start = datetime.fromisoformat(line_items[0]["service_start_date"])
        # Due date = 1 day before the new service period starts
        due_date = first_service_start - timedelta(days=1)

        from utils import generate_invoice_number_atomic
        invoice_number = await generate_invoice_number_atomic(self.db)

        # ── Carry forward any unpaid balance from previous invoices ───────────
        from services.invoice_helpers import get_pending_balance_for_subscriber, make_previous_pending_line_item
        pending_amount, pending_numbers = await get_pending_balance_for_subscriber(
            self.db, subscriber["id"], operator["id"]
        )
        if pending_amount > 0:
            line_items.append(
                make_previous_pending_line_item(pending_amount, pending_numbers, now.isoformat())
            )
            total_final += pending_amount

        invoice = {
            "id": str(uuid.uuid4()),
            "invoice_number": invoice_number,
            "subscriber_id": subscriber["id"],
            "subscriber_name": subscriber["name"],
            "line_items": line_items,
            "base_amount": round(total_base, 2),
            "discount": round(total_discount, 2),
            "tax_amount": round(total_tax, 2),
            "final_amount": round(total_final, 2),
            "due_date": due_date.isoformat(),
            "status": "pending",
            "payment_id": None,
            "payment_link": None,
            "payment_link_id": None,
            "operator_id": operator["id"],
            "auto_generated": True,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "deleted_at": None
        }
        
        # Create payment link if Razorpay is configured
        try:
            gateway = await self.db.payment_gateways.find_one(
                {"operator_id": operator["id"], "is_active": True},
                {"_id": 0}
            )
            
            if gateway:
                from services.razorpay_service import get_razorpay_service_async
                op_razorpay = await get_razorpay_service_async(operator_id=operator["id"])
                
                if op_razorpay:
                    desc = f"Invoice {invoice_number} - {subscriber['name']}"
                    payment_link = await op_razorpay.create_payment_link_async(
                        amount=invoice["final_amount"],
                        description=desc,
                        customer_name=subscriber["name"],
                        customer_email=subscriber.get("email", ""),
                        customer_phone=subscriber.get("whatsapp_number", ""),
                        invoice_number=invoice_number
                    )
                    
                    invoice["payment_link"] = payment_link.get("short_url")
                    invoice["payment_link_id"] = payment_link.get("id")
        except Exception as e:
            logger.error(f"Failed to create payment link: {str(e)}")
        
        await self.db.invoices.insert_one(invoice)

        # ── Mark consolidated invoices so they can't be paid separately ────────
        if pending_numbers:
            try:
                from services.invoice_helpers import mark_invoices_consolidated
                await mark_invoices_consolidated(self.db, pending_numbers, operator["id"], invoice["id"])
            except Exception as _ce:
                logger.warning(f"Consolidation marking failed for auto-invoice {invoice.get('id')}: {_ce}")

        # ── Sync subscriber plan expiry from this new invoice ─────────────────
        try:
            from services.invoice_helpers import sync_subscriber_plans_from_invoice
            await sync_subscriber_plans_from_invoice(
                self.db, subscriber["id"], invoice["line_items"], force=True, invoice_id=invoice["id"]
            )
        except Exception as sync_e:
            logger.warning(f"Plan sync failed for auto-invoice {invoice.get('id')}: {sync_e}")

        try:
            from routers.wallet import deduct_wallet_for_invoice
            await deduct_wallet_for_invoice(operator["id"], invoice["id"])
        except Exception as e:
            logger.warning(f"Wallet deduction failed for auto-invoice {invoice['id']}: {e}")

        # Send notification if WhatsApp is available
        from services.whatsapp_service import get_whatsapp_service_async, build_wa_send_params, log_whatsapp_message
        from services.invoice_view_service import build_public_invoice_url_from_env
        wa_service = await get_whatsapp_service_async()
        if wa_service:
            try:
                cron_template_settings = await self.db.global_settings.find_one(
                    {"type": "whatsapp_template_settings"}, {"_id": 0}
                ) or {}
                invoice_tpl_name = cron_template_settings.get("invoice_template") or "invoice_notification"
                tmpl_doc = await self.db.whatsapp_templates.find_one(
                    {"template_name": invoice_tpl_name, "deleted_at": None}, {"_id": 0}
                )

                inv_public_url = await build_public_invoice_url_from_env(invoice)
                params = await build_wa_send_params(self.db, tmpl_doc, invoice, subscriber, invoice_public_url=inv_public_url)

                wa_result = None
                if params["body_vars"]:
                    wa_result = await wa_service.send_template_message(
                        recipient_phone=subscriber["whatsapp_number"],
                        template_name=invoice_tpl_name,
                        language_code=params["language_code"],
                        variables=params["variables"],
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                        button_params=params["btn_params"],
                    )
                else:
                    wa_result = await wa_service.send_invoice_notification(
                        recipient_phone=subscriber["whatsapp_number"],
                        customer_name=subscriber["name"],
                        invoice_number=invoice_number,
                        amount=f"INR {invoice['final_amount']:,.2f}",
                        due_date=due_date.strftime("%d %b %Y"),
                        payment_link=inv_public_url or invoice.get("payment_link"),
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                    )

                # Log the sent message
                try:
                    wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                    wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                    await log_whatsapp_message(
                        self.db,
                        operator_id=operator["id"],
                        template_name=invoice_tpl_name,
                        template_category="invoice_notification",
                        recipient_phone=subscriber["whatsapp_number"],
                        status="sent",
                        message_id=wa_msg_id,
                        wa_id=wa_wa_id,
                        invoice_id=invoice["id"],
                        invoice_number=invoice_number,
                        trigger="auto_invoice",
                        subscriber_id=subscriber["id"],
                        subscriber_name=subscriber.get("name"),
                    )
                except Exception as log_e:
                    logger.warning(f"WhatsApp message log failed: {log_e}")
            except Exception as e:
                logger.error(f"Failed to send invoice notification: {str(e)}")
        
        return invoice


    async def _create_first_invoice(self, operator: dict, subscriber: dict, plans: list) -> dict | None:
        """
        Create the first invoice for a subscriber when they are initially created.
        Uses plan_start_date as service_start and plan_expiry_date as service_end.
        """
        if not plans:
            return None

        from utils import generate_id
        from datetime import timezone

        now = datetime.now(timezone.utc)
        VALIDITY_DAYS = {"monthly": 30, "quarterly": 90, "half_yearly": 180, "yearly": 365}
        VALIDITY_MONTHS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}

        operator_plan_cache: dict = {}
        line_items = []
        total_base = 0.0
        total_discount = 0.0
        total_tax = 0.0
        total_final = 0.0

        can_charge_gst = operator.get("charge_gst") and operator.get("gst_number")

        for p_info in plans:
            plan_id = p_info.get("plan_id")
            if plan_id not in operator_plan_cache:
                plan = await self.db.operator_plans.find_one({"id": plan_id, "deleted_at": None}, {"_id": 0})
                if not plan:
                    continue
                operator_plan_cache[plan_id] = plan
            plan = operator_plan_cache[plan_id]

            base_validity = plan.get("validity", "monthly")
            # Honour subscriber-level tenure override
            effective_validity = p_info.get("selected_validity") or base_validity
            service_days = VALIDITY_DAYS.get(effective_validity, 30)

            # Use plan_start_date → plan_expiry_date as the service window for first invoice
            start_str = p_info.get("plan_start_date")
            expiry_str = p_info.get("plan_expiry_date")

            if start_str:
                try:
                    service_start = datetime.strptime(start_str, "%Y-%m-%d")
                except ValueError:
                    service_start = now.replace(tzinfo=None)
            else:
                service_start = now.replace(tzinfo=None)

            if expiry_str:
                try:
                    service_end = datetime.strptime(expiry_str, "%Y-%m-%d")
                except ValueError:
                    service_end = service_start + timedelta(days=service_days)
            else:
                service_end = service_start + timedelta(days=service_days)

            # Scale base price to the effective tenure
            base_months = VALIDITY_MONTHS.get(base_validity, 1)
            sel_months = VALIDITY_MONTHS.get(effective_validity, base_months)
            raw_price = float(plan.get("price", 0))
            if effective_validity != base_validity and base_months > 0:
                base_amount = round(raw_price / base_months * sel_months, 2)
            else:
                base_amount = raw_price

            from services.invoice_helpers import get_applicable_plan_discount
            discount = get_applicable_plan_discount(
                p_info, effective_validity, base_amount, plan_base_validity=base_validity
            )

            tax_amount = 0.0
            if can_charge_gst and plan.get("tax_percentage", 0) > 0:
                taxable = base_amount - discount
                if plan.get("tax_type") == "exclusive":
                    tax_amount = taxable * (plan["tax_percentage"] / 100)
                elif plan.get("tax_type") == "inclusive":
                    tax_amount = taxable - (taxable / (1 + plan["tax_percentage"] / 100))
            final_amount = base_amount - discount + (tax_amount if plan.get("tax_type") == "exclusive" else 0)

            line_items.append({
                "plan_id": plan["id"],
                "plan_name": plan["name"],
                "plan_description": plan.get("description"),
                "is_custom": False,
                "selected_validity": effective_validity,
                "base_amount": round(base_amount, 2),
                "discount": round(discount, 2),
                "tax_amount": round(tax_amount, 2),
                "final_amount": round(final_amount, 2),
                "service_start_date": service_start.strftime("%Y-%m-%dT00:00:00"),
                "service_end_date": service_end.strftime("%Y-%m-%dT00:00:00"),
            })
            total_base += base_amount
            total_discount += discount
            total_tax += tax_amount
            total_final += final_amount

        if not line_items:
            return None

        from utils import generate_invoice_number_atomic
        invoice_num = await generate_invoice_number_atomic(self.db)

        # ── Carry forward any unpaid balance from previous invoices ───────────
        from services.invoice_helpers import get_pending_balance_for_subscriber, make_previous_pending_line_item
        pending_amount, pending_numbers = await get_pending_balance_for_subscriber(
            self.db, subscriber["id"], operator["id"]
        )
        if pending_amount > 0:
            line_items.append(
                make_previous_pending_line_item(pending_amount, pending_numbers, now.isoformat())
            )
            total_final += pending_amount

        # Due date = 1 day before the service start date (matching auto-invoice behavior)
        first_service_start = datetime.fromisoformat(line_items[0]["service_start_date"])
        due_date = first_service_start - timedelta(days=1)
        invoice = {
            "id": generate_id(),
            "invoice_number": invoice_num,
            "operator_id": operator["id"],
            "subscriber_id": subscriber["id"],
            "subscriber_name": subscriber.get("name", ""),
            "line_items": line_items,
            "base_amount": round(total_base, 2),
            "discount": round(total_discount, 2),
            "tax_amount": round(total_tax, 2),
            "final_amount": round(total_final, 2),
            "status": "pending",
            "due_date": due_date.isoformat(),
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "deleted_at": None,
            "is_auto_generated": True,
            "is_first_invoice": True,
        }
        await self.db.invoices.insert_one(invoice)
        logger.info(f"Created first invoice {invoice['invoice_number']} for {subscriber['name']}")

        # ── Mark consolidated invoices so they can't be paid separately ────────
        if pending_numbers:
            try:
                from services.invoice_helpers import mark_invoices_consolidated
                await mark_invoices_consolidated(self.db, pending_numbers, operator["id"], invoice["id"])
            except Exception as _ce:
                logger.warning(f"Consolidation marking failed for first invoice {invoice.get('id')}: {_ce}")

        # ── Deduct wallet fee for first invoice generation ────────────────────
        try:
            from routers.wallet import deduct_wallet_for_invoice
            await deduct_wallet_for_invoice(operator["id"], invoice["id"])
        except Exception as wallet_e:
            logger.warning(f"Wallet deduction failed for first invoice {invoice['id']}: {wallet_e}")

        # ── Sync subscriber plan expiry from this invoice ──────────────────────
        try:
            from services.invoice_helpers import sync_subscriber_plans_from_invoice
            await sync_subscriber_plans_from_invoice(
                self.db, subscriber["id"], invoice["line_items"], force=True, invoice_id=invoice["id"]
            )
        except Exception as sync_e:
            logger.warning(f"Plan sync failed for first invoice {invoice.get('id')}: {sync_e}")

        # ── Send invoice via WhatsApp (same pattern as _create_invoice_for_plans) ──
        try:
            from services.whatsapp_service import get_whatsapp_service_async, build_wa_send_params, log_whatsapp_message
            from services.invoice_view_service import build_public_invoice_url_from_env
            wa_service = await get_whatsapp_service_async()
            if wa_service and subscriber.get("whatsapp_number"):
                cron_template_settings = await self.db.global_settings.find_one(
                    {"type": "whatsapp_template_settings"}, {"_id": 0}
                ) or {}
                invoice_tpl_name = cron_template_settings.get("invoice_template") or "invoice_notification"
                tmpl_doc = await self.db.whatsapp_templates.find_one(
                    {"template_name": invoice_tpl_name, "deleted_at": None}, {"_id": 0}
                )
                inv_public_url = await build_public_invoice_url_from_env(invoice)
                params = await build_wa_send_params(self.db, tmpl_doc, invoice, subscriber, invoice_public_url=inv_public_url)

                wa_result = None
                if params["body_vars"]:
                    wa_result = await wa_service.send_template_message(
                        recipient_phone=subscriber["whatsapp_number"],
                        template_name=invoice_tpl_name,
                        language_code=params["language_code"],
                        variables=params["variables"],
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                        button_params=params["btn_params"],
                    )
                else:
                    wa_result = await wa_service.send_invoice_notification(
                        recipient_phone=subscriber["whatsapp_number"],
                        customer_name=subscriber["name"],
                        invoice_number=invoice["invoice_number"],
                        amount=f"INR {invoice['final_amount']:,.2f}",
                        due_date=(now + timedelta(days=7)).strftime("%d %b %Y"),
                        payment_link=inv_public_url or invoice.get("payment_link"),
                        header_params=params["header_params"],
                        header_type=params["header_type"],
                    )

                # Log the send
                try:
                    wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                    wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                    await log_whatsapp_message(
                        self.db,
                        operator_id=operator["id"],
                        template_name=invoice_tpl_name,
                        template_category="invoice_notification",
                        recipient_phone=subscriber["whatsapp_number"],
                        status="sent",
                        message_id=wa_msg_id,
                        wa_id=wa_wa_id,
                        invoice_id=invoice["id"],
                        invoice_number=invoice["invoice_number"],
                        trigger="first_invoice",
                        subscriber_id=subscriber["id"],
                        subscriber_name=subscriber.get("name"),
                    )
                except Exception as log_e:
                    logger.warning(f"WhatsApp log failed for first invoice {invoice['id']}: {log_e}")
        except Exception as wa_e:
            logger.warning(f"WhatsApp send failed for first invoice {invoice['id']}: {wa_e}")

        return invoice


    async def process_scheduled_reminders(self) -> Dict[str, Any]:
        """
        Process all operator reminder schedules using the platform-wide global reminder settings.
        """
        results = {
            "operators_processed": 0,
            "reminders_sent": 0,
            "skipped": 0,
            "errors": [],
        }
        maintenance = await get_maintenance_state(self.db)
        if maintenance["maintenance_mode"]:
            return {**results, "skipped": 1, "reason": maintenance["maintenance_message"]}

        from services.invoice_helpers import sync_overdue_invoices
        await sync_overdue_invoices(self.db)

        now = datetime.now(timezone.utc)
        today = now.date()

        global_reminder = await self.db.global_settings.find_one(
            {"type": "reminder_settings"}, {"_id": 0}
        ) or {}
        if not global_reminder.get("enabled", True):
            return {**results, "skipped": 1, "reason": "Global reminders are disabled"}

        remind_before = global_reminder.get("remind_before_due", [7, 5, 3, 2, 1])
        remind_on_due = global_reminder.get("remind_on_due", True)
        remind_after  = global_reminder.get("remind_after_due", list(range(1, 11)))
        max_reminders = global_reminder.get("max_reminders_per_invoice", 20)

        operators_cursor = self.db.operators.find(
            {"status": {"$in": ["active", "trial"]}, "is_demo": {"$ne": True}, "deleted_at": None},
            {"_id": 0},
        )

        from services.whatsapp_service import get_whatsapp_service_async
        wa_service = await get_whatsapp_service_async()
        if not wa_service:
            return {**results, "skipped": 1, "reason": "WhatsApp not configured"}

        template_settings = await self.db.global_settings.find_one(
            {"type": "whatsapp_template_settings"}, {"_id": 0}
        ) or {}

        async for operator in _stream_cursor(operators_cursor):
            operator_id = operator["id"]
            try:
                has_addon = "whatsapp_notifications" in operator.get("active_addons", [])
                if not has_addon:
                    plan = await self.db.saas_plans.find_one(
                        {"id": operator.get("saas_plan_id"), "deleted_at": None}, {"_id": 0}
                    )
                    if plan and "whatsapp_notifications" in plan.get("included_addons", []):
                        has_addon = True
                if not has_addon:
                    continue

                results["operators_processed"] += 1

                invoices_cursor = self.db.invoices.find(
                    {
                        "operator_id": operator_id,
                        "status": {"$in": ["pending", "overdue"]},
                        "deleted_at": None,
                    },
                    {"_id": 0},
                )

                async for invoice in _stream_cursor(invoices_cursor):
                    try:
                        due_str = invoice.get("due_date", "")
                        if not due_str:
                            continue
                        due_date = datetime.fromisoformat(due_str.replace("Z", "+00:00")).date()
                        days_diff = (due_date - today).days

                        should_send = False
                        reason = ""

                        if days_diff > 0 and days_diff in remind_before:
                            should_send = True
                            reason = f"{days_diff}d_before_due"
                        elif days_diff == 0 and remind_on_due:
                            should_send = True
                            reason = "on_due_date"
                        elif days_diff < 0 and abs(days_diff) in remind_after:
                            should_send = True
                            reason = f"{abs(days_diff)}d_after_due"

                        if not should_send:
                            continue

                        sent_count = len(invoice.get("reminders_sent", []))
                        if sent_count >= max_reminders:
                            results["skipped"] += 1
                            continue

                        already_sent_today = any(
                            r.get("reason") == reason and r.get("date") == today.isoformat()
                            for r in invoice.get("reminders_sent", [])
                        )
                        if already_sent_today:
                            results["skipped"] += 1
                            continue

                        subscriber = await self.db.subscribers.find_one(
                            {"id": invoice["subscriber_id"], "deleted_at": None},
                            {"_id": 0},
                        )
                        if not subscriber:
                            continue

                        from services.whatsapp_service import build_wa_send_params, log_whatsapp_message
                        from services.invoice_view_service import build_public_invoice_url_from_env
                        inv_public_url = await build_public_invoice_url_from_env(invoice)
                        wa_send_result = None
                        wa_template_used = ""
                        wa_category_used = ""

                        if days_diff < 0:
                            # Overdue — use payment_due_reminder template if configured, else fall back to reminder_template
                            reminder_tpl = (
                                template_settings.get("payment_due_reminder_template") or
                                template_settings.get("reminder_template") or
                                "payment_reminder"
                            )
                            wa_template_used = reminder_tpl
                            wa_category_used = "payment_due_reminder"
                            tmpl_doc = await self.db.whatsapp_templates.find_one(
                                {"template_name": reminder_tpl, "deleted_at": None}, {"_id": 0}
                            )
                            params = await build_wa_send_params(self.db, tmpl_doc, invoice, subscriber, invoice_public_url=inv_public_url)

                            if params["body_vars"]:
                                wa_send_result = await wa_service.send_template_message(
                                    recipient_phone=subscriber["whatsapp_number"],
                                    template_name=reminder_tpl,
                                    language_code=params["language_code"],
                                    variables=params["variables"],
                                    header_params=params["header_params"],
                                    header_type=params["header_type"],
                                    button_params=params["btn_params"],
                                )
                            else:
                                wa_send_result = await wa_service.send_payment_reminder(
                                    recipient_phone=subscriber["whatsapp_number"],
                                    customer_name=subscriber["name"],
                                    invoice_number=invoice["invoice_number"],
                                    amount_due=f"INR {invoice['final_amount']:,.2f}",
                                    days_overdue=str(max(0, (datetime.now(timezone.utc) - datetime.fromisoformat(invoice["due_date"].replace('Z', '+00:00'))).days)),
                                    payment_link=inv_public_url or invoice.get("payment_link"),
                                    header_params=params["header_params"],
                                    header_type=params["header_type"],
                                )
                        elif days_diff == 0:
                            # On due date — use regular reminder template
                            reminder_tpl = template_settings.get("reminder_template") or "payment_reminder"
                            wa_template_used = reminder_tpl
                            wa_category_used = "payment_reminder"
                            tmpl_doc = await self.db.whatsapp_templates.find_one(
                                {"template_name": reminder_tpl, "deleted_at": None}, {"_id": 0}
                            )
                            params = await build_wa_send_params(self.db, tmpl_doc, invoice, subscriber, invoice_public_url=inv_public_url)

                            if params["body_vars"]:
                                wa_send_result = await wa_service.send_template_message(
                                    recipient_phone=subscriber["whatsapp_number"],
                                    template_name=reminder_tpl,
                                    language_code=params["language_code"],
                                    variables=params["variables"],
                                    header_params=params["header_params"],
                                    header_type=params["header_type"],
                                    button_params=params["btn_params"],
                                )
                            else:
                                wa_send_result = await wa_service.send_payment_reminder(
                                    recipient_phone=subscriber["whatsapp_number"],
                                    customer_name=subscriber["name"],
                                    invoice_number=invoice["invoice_number"],
                                    amount_due=f"INR {invoice['final_amount']:,.2f}",
                                    days_overdue="0",
                                    payment_link=inv_public_url or invoice.get("payment_link"),
                                    header_params=params["header_params"],
                                    header_type=params["header_type"],
                                )
                        else:
                            # Before due date — use invoice template
                            invoice_tpl = template_settings.get("invoice_template") or "invoice_notification"
                            wa_template_used = invoice_tpl
                            wa_category_used = "invoice_notification"
                            tmpl_doc = await self.db.whatsapp_templates.find_one(
                                {"template_name": invoice_tpl, "deleted_at": None}, {"_id": 0}
                            )
                            params = await build_wa_send_params(self.db, tmpl_doc, invoice, subscriber, invoice_public_url=inv_public_url)

                            if params["body_vars"]:
                                wa_send_result = await wa_service.send_template_message(
                                    recipient_phone=subscriber["whatsapp_number"],
                                    template_name=invoice_tpl,
                                    language_code=params["language_code"],
                                    variables=params["variables"],
                                    header_params=params["header_params"],
                                    header_type=params["header_type"],
                                    button_params=params["btn_params"],
                                )
                            else:
                                wa_send_result = await wa_service.send_invoice_notification(
                                    recipient_phone=subscriber["whatsapp_number"],
                                    customer_name=subscriber["name"],
                                    invoice_number=invoice["invoice_number"],
                                    amount=f"INR {invoice['final_amount']:,.2f}",
                                    due_date=datetime.fromisoformat(invoice["due_date"].replace('Z', '+00:00')).strftime("%d %b %Y"),
                                    payment_link=inv_public_url or invoice.get("payment_link"),
                                    header_params=params["header_params"],
                                    header_type=params["header_type"],
                                )

                        # ── Log successful send ──────────────────────────────────────
                        try:
                            wa_msg_id = (wa_send_result.get("messages") or [{}])[0].get("id", "") if wa_send_result else ""
                            wa_wa_id = (wa_send_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_send_result else ""
                            await log_whatsapp_message(
                                self.db,
                                operator_id=operator_id,
                                template_name=wa_template_used,
                                template_category=wa_category_used,
                                recipient_phone=subscriber["whatsapp_number"],
                                status="sent",
                                message_id=wa_msg_id,
                                wa_id=wa_wa_id,
                                invoice_id=invoice["id"],
                                invoice_number=invoice["invoice_number"],
                                trigger="cron_reminder",
                                subscriber_id=subscriber.get("id"),
                                subscriber_name=subscriber.get("name"),
                            )
                        except Exception as log_e:
                            logger.warning(f"WhatsApp message log failed: {log_e}")

                        reminder_record = {
                            "reason": reason,
                            "date": today.isoformat(),
                            "sent_at": now.isoformat(),
                        }
                        await self.db.invoices.update_one(
                            {"id": invoice["id"]},
                            {
                                "$push": {"reminders_sent": reminder_record},
                                "$set": {"updated_at": now.isoformat()},
                            },
                        )
                        results["reminders_sent"] += 1
                        logger.info(
                            f"Sent reminder for invoice {invoice['invoice_number']} ({reason}) to {subscriber['name']}"
                        )

                    except Exception as e:
                        results["errors"].append(
                            f"Invoice {invoice.get('invoice_number', '?')}: {str(e)}"
                        )

            except Exception as e:
                results["errors"].append(f"Operator {operator_id}: {str(e)}")

        return results


async def run_daily_overdue_check(db):
    """Daily cron job to mark past-due pending invoices as overdue."""
    service = CronJobService(db)
    results = await service.mark_overdue_invoices()
    logger.info(f"Daily overdue invoice check: {results}")
    await log_cron_execution(db, "daily_overdue_check", "success", results)
    return results


async def run_daily_invoice_generation(db):
    """Daily cron job for invoice generation"""
    platform_settings = await get_global_settings_doc({"type": "platform"}, {"_id": 0}) or {}
    days_before = int(platform_settings.get("auto_invoice_days_before", 3) or 3)
    service = CronJobService(db)
    results = await service.generate_upcoming_invoices(days_before=days_before)
    logger.info(f"Daily invoice generation: {results}")
    await log_cron_execution(db, "daily_invoices", "success", results)
    return results


async def run_daily_reminder_processing(db):
    """Daily cron job for scheduled reminder processing"""
    service = CronJobService(db)
    results = await service.process_scheduled_reminders()
    logger.info(f"Daily scheduled reminders: {results}")
    await log_cron_execution(db, "daily_reminders", "success", results)
    return results


async def run_daily_wallet_check(db):
    """Daily cron: check operator wallet balances, send reminders, suspend if < 100."""
    now = datetime.now(timezone.utc)
    results = {"checked": 0, "reminders_sent": 0, "suspended": 0, "errors": []}
    maintenance = await get_maintenance_state(db)
    if maintenance["maintenance_mode"]:
        return {**results, "skipped": True, "reason": maintenance["maintenance_message"]}

    operators_cursor = db.operators.find(
        {"status": {"$in": ["active", "trial"]}, "is_demo": {"$ne": True}, "deleted_at": None}, {"_id": 0}
    )

    from services.whatsapp_service import get_whatsapp_service_async, log_whatsapp_message
    wa_service = await get_whatsapp_service_async()

    template_settings = await db.global_settings.find_one(
        {"type": "whatsapp_template_settings"}, {"_id": 0}
    ) or {}
    low_balance_tpl = template_settings.get("operator_low_balance_template", "")

    async for op in _stream_cursor(operators_cursor):
        try:
            wallet = await db.operator_wallets.find_one({"operator_id": op["id"]}, {"_id": 0})
            balance = (wallet or {}).get("balance", 0)
            results["checked"] += 1

            if balance < 50 and not op.get("wallet_suspended"):
                await db.operators.update_one(
                    {"id": op["id"]},
                    {"$set": {"wallet_suspended": True, "is_read_only": True, "updated_at": now.isoformat()}}
                )
                results["suspended"] += 1
                logger.warning(f"Operator {op['company_name']} suspended due to low wallet balance: Rs.{balance}")

            elif balance < 100 and not op.get("wallet_suspended"):
                results["reminders_sent"] += 1
                if wa_service and op.get("phone"):
                    try:
                        if low_balance_tpl:
                            # Use configured template
                            tmpl_doc = await db.whatsapp_templates.find_one(
                                {"template_name": low_balance_tpl, "deleted_at": None}, {"_id": 0}
                            )
                            variables = _resolve_operator_variables(
                                (tmpl_doc or {}).get("body_variables") or [],
                                op, balance=balance
                            )
                            wa_result = await wa_service.send_template_message(
                                recipient_phone=op["phone"],
                                template_name=low_balance_tpl,
                                language_code=(tmpl_doc or {}).get("language_code", "en"),
                                variables=variables,
                            )
                            wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                            wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                            await log_whatsapp_message(
                                db,
                                operator_id=op["id"],
                                template_name=low_balance_tpl,
                                template_category="operator_low_balance",
                                recipient_phone=op["phone"],
                                status="sent",
                                message_id=wa_msg_id,
                                wa_id=wa_wa_id,
                                trigger="cron_wallet",
                            )
                        else:
                            # Fallback: plain text (works only within 24h window)
                            await wa_service.send_text_message(
                                recipient_phone=op["phone"],
                                message_text=(
                                    f"Dear {op.get('company_name', 'Operator')},\n\n"
                                    f"Your E-Bill wallet balance is low (Rs.{balance:.2f}).\n"
                                    f"Please top-up to keep services active.\n"
                                    f"Balance below Rs.50 will suspend your account.\n\nLogin to top-up: E-Bill Dashboard"
                                )
                            )
                            try:
                                await log_whatsapp_message(
                                    db,
                                    operator_id=op["id"],
                                    template_name="text_message",
                                    template_category="wallet_balance_alert",
                                    recipient_phone=op["phone"],
                                    status="sent",
                                    message_id="",
                                    wa_id="",
                                    trigger="cron_wallet",
                                )
                            except Exception as _log_err:
                                logger.warning(f"Wallet text-message WA log failed: {_log_err}")
                    except Exception as wa_err:
                        logger.warning(f"Wallet reminder WhatsApp failed for {op['id']}: {wa_err}")

        except Exception as e:
            results["errors"].append(f"Operator {op.get('id', '?')}: {str(e)}")

    logger.info(f"Daily wallet check: {results}")
    await log_cron_execution(db, "daily_wallet_check", "success", results)
    return results


def _resolve_operator_variables(body_variables: list, operator: dict, **kwargs) -> list:
    """Resolve operator-context WA template variables into a list of string values."""
    now = datetime.now(timezone.utc)
    balance = kwargs.get("balance", 0)
    days_to_expiry = kwargs.get("days_to_expiry", 0)
    expiry_date = kwargs.get("expiry_date", "")
    report_date = kwargs.get("report_date", now.strftime("%d %b %Y"))
    total_invoices = str(kwargs.get("total_invoices", 0))
    collected_today = str(kwargs.get("collected_today", "₹0"))
    pending_count = str(kwargs.get("pending_count", 0))
    overdue_count = str(kwargs.get("overdue_count", 0))

    OPERATOR_VARS = {
        "operator_name":     operator.get("company_name", ""),
        "operator_phone":    operator.get("phone", ""),
        "operator_email":    operator.get("email", ""),
        "balance":           f"₹{balance:,.2f}",
        "balance_raw":       f"{balance:,.2f}",
        "expiry_date":       expiry_date,
        "days_to_expiry":    str(days_to_expiry),
        "report_date":       report_date,
        "total_invoices":    total_invoices,
        "collected_today":   collected_today,
        "pending_count":     pending_count,
        "overdue_count":     overdue_count,
    }
    return [OPERATOR_VARS.get(v, v) for v in body_variables]


async def run_daily_expiry_check(db):
    """Daily cron job for subscription expiry — also sends WA notifications to operators."""
    now = datetime.now(timezone.utc)
    results = {"checked": 0, "expired": 0, "set_read_only": 0, "renewal_reminders": 0, "errors": []}
    maintenance = await get_maintenance_state(db)
    if maintenance["maintenance_mode"]:
        return {**results, "skipped": True, "reason": maintenance["maintenance_message"]}

    from services.whatsapp_service import get_whatsapp_service_async, log_whatsapp_message
    wa_service = await get_whatsapp_service_async()

    template_settings = await db.global_settings.find_one(
        {"type": "whatsapp_template_settings"}, {"_id": 0}
    ) or {}
    expiry_tpl = template_settings.get("operator_account_expiry_template", "")
    renewal_tpl = template_settings.get("operator_renewal_template", "")

    # ── 1. Trial operators past trial end ────────────────────────────────────
    checked_count = 0
    trial_cursor = db.operators.find({
        "status": "trial",
        "trial_ends_at": {"$lt": now.isoformat()},
        "is_demo": {"$ne": True},
        "deleted_at": None
    }, {"_id": 0})

    async for op in _stream_cursor(trial_cursor):
        checked_count += 1
        await db.operators.update_one(
            {"id": op["id"]},
            {"$set": {"status": "expired", "is_read_only": True, "updated_at": now.isoformat()}}
        )
        results["expired"] += 1
        # Send expiry WA
        if wa_service and op.get("phone") and expiry_tpl:
            try:
                tmpl_doc = await db.whatsapp_templates.find_one(
                    {"template_name": expiry_tpl, "deleted_at": None}, {"_id": 0}
                )
                variables = _resolve_operator_variables(
                    (tmpl_doc or {}).get("body_variables") or [],
                    op, expiry_date=str(op.get("trial_ends_at", ""))[:10]
                )
                wa_result = await wa_service.send_template_message(
                    recipient_phone=op["phone"],
                    template_name=expiry_tpl,
                    language_code=(tmpl_doc or {}).get("language_code", "en"),
                    variables=variables,
                )
                wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                await log_whatsapp_message(
                    db, operator_id=op["id"], template_name=expiry_tpl,
                    template_category="operator_account_expiry",
                    recipient_phone=op["phone"], status="sent",
                    message_id=wa_msg_id, wa_id=wa_wa_id, trigger="cron_expiry",
                )
            except Exception as wa_err:
                logger.warning(f"Expiry WA failed for {op['id']}: {wa_err}")

    # ── 2. Active operators past subscription end ─────────────────────────────
    active_cursor = db.operators.find({
        "status": "active",
        "subscription_ends_at": {"$lt": now.isoformat()},
        "is_demo": {"$ne": True},
        "deleted_at": None
    }, {"_id": 0})

    async for op in _stream_cursor(active_cursor):
        checked_count += 1
        await db.operators.update_one(
            {"id": op["id"]},
            {"$set": {"status": "expired", "is_read_only": True, "updated_at": now.isoformat()}}
        )
        results["set_read_only"] += 1
        # Send expiry WA
        if wa_service and op.get("phone") and expiry_tpl:
            try:
                tmpl_doc = await db.whatsapp_templates.find_one(
                    {"template_name": expiry_tpl, "deleted_at": None}, {"_id": 0}
                )
                variables = _resolve_operator_variables(
                    (tmpl_doc or {}).get("body_variables") or [],
                    op, expiry_date=str(op.get("subscription_ends_at", ""))[:10]
                )
                wa_result = await wa_service.send_template_message(
                    recipient_phone=op["phone"],
                    template_name=expiry_tpl,
                    language_code=(tmpl_doc or {}).get("language_code", "en"),
                    variables=variables,
                )
                wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                await log_whatsapp_message(
                    db, operator_id=op["id"], template_name=expiry_tpl,
                    template_category="operator_account_expiry",
                    recipient_phone=op["phone"], status="sent",
                    message_id=wa_msg_id, wa_id=wa_wa_id, trigger="cron_expiry",
                )
            except Exception as wa_err:
                logger.warning(f"Expiry WA failed for {op['id']}: {wa_err}")

    results["checked"] = checked_count

    # ── 3. Renewal reminders — 7, 3, 1 days before expiry ────────────────────
    if wa_service and renewal_tpl:
        remind_days = [7, 3, 1]
        for days_before in remind_days:
            target_date = (now + timedelta(days=days_before)).date()
            target_start = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=timezone.utc).isoformat()
            target_end   = datetime(target_date.year, target_date.month, target_date.day, 23, 59, 59, tzinfo=timezone.utc).isoformat()

            expiring_cursor = db.operators.find({
                "status": {"$in": ["active", "trial"]},
                "is_demo": {"$ne": True},
                "deleted_at": None,
                "$or": [
                    {"subscription_ends_at": {"$gte": target_start, "$lte": target_end}},
                    {"trial_ends_at": {"$gte": target_start, "$lte": target_end}},
                ]
            }, {"_id": 0})

            async for op in _stream_cursor(expiring_cursor):
                try:
                    expiry_str = op.get("subscription_ends_at") or op.get("trial_ends_at") or ""
                    tmpl_doc = await db.whatsapp_templates.find_one(
                        {"template_name": renewal_tpl, "deleted_at": None}, {"_id": 0}
                    )
                    variables = _resolve_operator_variables(
                        (tmpl_doc or {}).get("body_variables") or [],
                        op,
                        expiry_date=expiry_str[:10],
                        days_to_expiry=days_before,
                    )
                    wa_result = await wa_service.send_template_message(
                        recipient_phone=op["phone"],
                        template_name=renewal_tpl,
                        language_code=(tmpl_doc or {}).get("language_code", "en"),
                        variables=variables,
                    )
                    wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
                    wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
                    await log_whatsapp_message(
                        db, operator_id=op["id"], template_name=renewal_tpl,
                        template_category="operator_renewal",
                        recipient_phone=op["phone"], status="sent",
                        message_id=wa_msg_id, wa_id=wa_wa_id, trigger="cron_expiry",
                    )
                    results["renewal_reminders"] += 1
                except Exception as wa_err:
                    logger.warning(f"Renewal WA failed for {op.get('id')}: {wa_err}")

    logger.info(f"Daily expiry check: {results}")
    await log_cron_execution(db, "daily_expiry", "success", results)
    return results


def _parse_iso_utc(raw_value: Any) -> datetime | None:
    """Parse an ISO date or datetime string into an aware UTC datetime."""
    if not raw_value:
        return None
    if isinstance(raw_value, datetime):
        dt = raw_value
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    if not isinstance(raw_value, str):
        return None
    text = raw_value.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _calc_collected_since(inv: dict, since_dt: datetime) -> float:
    """Compute amount collected for a paid or partial invoice at or after since_dt."""
    status = inv.get("status")
    if status not in ("paid", "partial"):
        return 0.0

    pr = inv.get("payments_received") or []
    if pr:
        total_since = 0.0
        recorded_sum = 0.0
        for rec in pr:
            amt = float(rec.get("amount") or 0)
            if amt <= 0:
                continue
            recorded_sum += amt
            rec_dt = _parse_iso_utc(
                rec.get("date")
                or inv.get("paid_at")
                or inv.get("updated_at")
                or inv.get("created_at")
            )
            if rec_dt is not None and rec_dt >= since_dt:
                total_since += amt

        # If a partially paid invoice was later finalized without appending to payments_received,
        # attribute the remaining collected balance to paid_at / updated_at.
        if status == "paid":
            final_amt = float(inv.get("final_amount") or 0)
            residual = round(max(0.0, final_amt - recorded_sum), 2)
            if residual > 0:
                paid_dt = _parse_iso_utc(
                    inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at")
                )
                if paid_dt is not None and paid_dt >= since_dt:
                    total_since += residual

        return round(total_since, 2)

    paid_dt = _parse_iso_utc(
        inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at")
    )
    if paid_dt is None or paid_dt < since_dt:
        return 0.0
    if status == "paid":
        return round(float(inv.get("final_amount") or 0), 2)
    return round(float(inv.get("amount_paid") or 0), 2)


async def run_daily_operator_report(db):
    """Daily cron: send billing summary WA report to each operator."""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    lookback_start = (today_start - timedelta(days=1)).isoformat()
    today_str = today_start.date().strftime("%d %b %Y")

    results = {"checked": 0, "sent": 0, "skipped": 0, "errors": []}
    maintenance = await get_maintenance_state(db)
    if maintenance["maintenance_mode"]:
        return {**results, "skipped": 1, "reason": maintenance["maintenance_message"]}

    from services.invoice_helpers import sync_overdue_invoices
    await sync_overdue_invoices(db)

    from services.whatsapp_service import get_whatsapp_service_async, log_whatsapp_message
    wa_service = await get_whatsapp_service_async()
    if not wa_service:
        return {**results, "skipped": 1, "reason": "WhatsApp not configured"}

    template_settings = await db.global_settings.find_one(
        {"type": "whatsapp_template_settings"}, {"_id": 0}
    ) or {}
    report_tpl = template_settings.get("operator_daily_report_template", "")
    if not report_tpl:
        return {**results, "skipped": 1, "reason": "operator_daily_report_template not assigned"}

    operators_cursor = db.operators.find(
        {"status": "active", "is_demo": {"$ne": True}, "deleted_at": None}, {"_id": 0}
    )

    async for op in _stream_cursor(operators_cursor):
        try:
            results["checked"] += 1
            if not op.get("phone"):
                results["skipped"] += 1
                continue

            op_id = op["id"]
            # Count invoices created today
            total_invoices = await db.invoices.count_documents({
                "operator_id": op_id,
                "created_at": {"$gte": today_start.isoformat()},
                "deleted_at": None,
            })
            # Amount collected today across both fully paid and partial payments
            collected_cursor = db.invoices.find({
                "operator_id": op_id,
                "status": {"$in": ["paid", "partial"]},
                "deleted_at": None,
                "$or": [
                    {"status": "partial"},
                    {"paid_at": {"$gte": lookback_start}},
                    {"updated_at": {"$gte": lookback_start}},
                    {"payments_received.date": {"$gte": lookback_start}},
                ],
            }, {
                "status": 1,
                "final_amount": 1,
                "amount_paid": 1,
                "payments_received": 1,
                "paid_at": 1,
                "updated_at": 1,
                "created_at": 1,
                "_id": 0,
            })
            collected_today = 0.0
            async for inv in _stream_cursor(collected_cursor):
                collected_today += _calc_collected_since(inv, today_start)
            collected_today = round(collected_today, 2)

            # Pending & overdue counts
            pending_count = await db.invoices.count_documents({
                "operator_id": op_id, "status": "pending", "deleted_at": None
            })
            overdue_count = await db.invoices.count_documents({
                "operator_id": op_id, "status": "overdue", "deleted_at": None
            })

            # Wallet balance
            wallet = await db.operator_wallets.find_one({"operator_id": op_id}, {"_id": 0})
            balance = (wallet or {}).get("balance", 0)

            tmpl_doc = await db.whatsapp_templates.find_one(
                {"template_name": report_tpl, "deleted_at": None}, {"_id": 0}
            )
            variables = _resolve_operator_variables(
                (tmpl_doc or {}).get("body_variables") or [],
                op,
                balance=balance,
                report_date=today_str,
                total_invoices=total_invoices,
                collected_today=f"₹{collected_today:,.2f}",
                pending_count=pending_count,
                overdue_count=overdue_count,
            )

            wa_result = await wa_service.send_template_message(
                recipient_phone=op["phone"],
                template_name=report_tpl,
                language_code=(tmpl_doc or {}).get("language_code", "en"),
                variables=variables,
            )
            wa_msg_id = (wa_result.get("messages") or [{}])[0].get("id", "") if wa_result else ""
            wa_wa_id = (wa_result.get("contacts") or [{}])[0].get("wa_id", "") if wa_result else ""
            await log_whatsapp_message(
                db, operator_id=op_id, template_name=report_tpl,
                template_category="operator_daily_report",
                recipient_phone=op["phone"], status="sent",
                message_id=wa_msg_id, wa_id=wa_wa_id, trigger="cron_report",
            )
            results["sent"] += 1

        except Exception as e:
            results["errors"].append(f"Operator {op.get('id', '?')}: {str(e)}")

    logger.info(f"Daily operator report: {results}")
    await log_cron_execution(db, "daily_operator_report", "success", results)
    return results


WHATSAPP_LOG_RETENTION_MONTHS = 3
AUDIT_LOG_RETENTION_MONTHS = 3


async def _delete_docs_older_than_months(
    collection,
    *,
    months: int,
    now_utc: datetime = None,
) -> Dict[str, Any]:
    """Delete documents whose `created_at` ISO timestamp is older than `months`."""
    ref_now = now_utc or datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)
    cutoff_dt = ref_now - relativedelta(months=months)
    cutoff_iso = cutoff_dt.isoformat()

    res = await collection.delete_many({"created_at": {"$lt": cutoff_iso}})
    deleted_count = int(getattr(res, "deleted_count", 0) or 0)
    return {
        "deleted_count": deleted_count,
        "retention_months": months,
        "cutoff_iso": cutoff_iso,
    }


async def cleanup_old_whatsapp_logs(
    db,
    months: int = WHATSAPP_LOG_RETENTION_MONTHS,
    now_utc: datetime = None,
) -> Dict[str, Any]:
    """Delete WhatsApp message logs older than `months` (default 3 months)."""
    results = await _delete_docs_older_than_months(
        db.whatsapp_message_logs,
        months=months,
        now_utc=now_utc,
    )
    if results["deleted_count"] > 0:
        try:
            await db.global_settings.delete_many({"type": "whatsapp_stats_cache"})
        except Exception:
            pass
    return results


async def cleanup_old_audit_logs(
    db,
    months: int = AUDIT_LOG_RETENTION_MONTHS,
    now_utc: datetime = None,
) -> Dict[str, Any]:
    """Delete audit logs older than `months` (default 3 months)."""
    return await _delete_docs_older_than_months(
        db.audit_logs,
        months=months,
        now_utc=now_utc,
    )


async def run_daily_whatsapp_log_cleanup(db):
    """Daily cron job to purge WhatsApp message logs older than 3 months."""
    results = await cleanup_old_whatsapp_logs(db, months=WHATSAPP_LOG_RETENTION_MONTHS)
    logger.info(
        "Daily WhatsApp log retention cleanup (retention=%d months, cutoff=%s): deleted=%d",
        results["retention_months"],
        results["cutoff_iso"],
        results["deleted_count"],
    )
    await log_cron_execution(db, "daily_whatsapp_log_cleanup", "success", results)
    return results


async def run_daily_audit_log_cleanup(db):
    """Daily cron job to purge audit logs older than 3 months."""
    results = await cleanup_old_audit_logs(db, months=AUDIT_LOG_RETENTION_MONTHS)
    logger.info(
        "Daily audit log retention cleanup (retention=%d months, cutoff=%s): deleted=%d",
        results["retention_months"],
        results["cutoff_iso"],
        results["deleted_count"],
    )
    await log_cron_execution(db, "daily_audit_log_cleanup", "success", results)
    return results


async def run_daily_monthly_estimates(db):
    """Daily cron job (00:15 IST) to recompute and cache next 3-month operator invoice estimates."""
    from services.monthly_estimates_service import refresh_all_operator_monthly_estimates

    results = await refresh_all_operator_monthly_estimates(db)
    logger.info(
        "Daily monthly estimates cache refreshed (date=%s, operators=%d)",
        results["computed_for_date"],
        results["operators_processed"],
    )
    await log_cron_execution(db, "daily_monthly_estimates", "success", results)
    return results


async def run_daily_staff_salary_sync(db):
    """Daily cron job (00:20 IST) to ensure current-month staff salaries are recorded in expenses."""
    from services.expense_service import sync_all_operators_monthly_salaries

    results = await sync_all_operators_monthly_salaries(db)
    logger.info(
        "Daily staff salary sync (month=%s, operators=%d, created=%d, updated=%d)",
        results["salary_month"],
        results["operators_processed"],
        results["salaries_created"],
        results["salaries_updated"],
    )
    await log_cron_execution(db, "daily_staff_salary_sync", "success", results)
    return results
