"""
Shared invoice and WhatsApp helper functions.
"""
from datetime import datetime, timezone, timedelta, date as date_type
from typing import Optional
from fastapi import HTTPException

from database import db
from models import InvoiceCreate, InvoiceUpdate

_VALIDITY_MONTHS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}
IST = timezone(timedelta(hours=5, minutes=30))


def is_due_date_passed(due_date_val, now_utc: Optional[datetime] = None) -> bool:
    """Return True when the invoice's IST calendar due date is strictly before today (IST)."""
    if not due_date_val:
        return False
    ref_now = now_utc or datetime.now(timezone.utc)
    today_ist = ref_now.astimezone(IST).date()
    try:
        if isinstance(due_date_val, datetime):
            dt = due_date_val
        elif isinstance(due_date_val, date_type):
            return due_date_val < today_ist
        else:
            dt = datetime.fromisoformat(str(due_date_val).replace("Z", "+00:00"))
        due_local_date = dt.astimezone(IST).date() if dt.tzinfo is not None else dt.date()
        return due_local_date < today_ist
    except Exception:
        return False


async def sync_overdue_invoices(
    database=None,
    operator_id: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> int:
    """Transition all pending invoices whose due date has passed to 'overdue'. Returns count updated."""
    target_db = database if database is not None else db
    ref_now = now_utc or datetime.now(timezone.utc)
    query: dict = {"status": "pending", "deleted_at": None}
    if operator_id:
        query["operator_id"] = operator_id

    pending_docs = await target_db.invoices.find(
        query, {"_id": 0, "id": 1, "due_date": 1}
    ).to_list(None)
    overdue_ids = [
        doc["id"]
        for doc in pending_docs
        if doc.get("id") and is_due_date_passed(doc.get("due_date"), now_utc=ref_now)
    ]
    if not overdue_ids:
        return 0

    await target_db.invoices.update_many(
        {"id": {"$in": overdue_ids}, "status": "pending"},
        {"$set": {"status": "overdue", "updated_at": ref_now.isoformat()}},
    )
    return len(overdue_ids)


def _price_for_tenure(base_price: float, base_validity: str, selected_validity: str) -> float:
    """Scale plan base_price to the selected tenure."""
    base_m = _VALIDITY_MONTHS.get(base_validity, 1)
    sel_m = _VALIDITY_MONTHS.get(selected_validity, base_m)
    if base_m == 0:
        return round(base_price, 2)
    return round(base_price / base_m * sel_m, 2)


def get_applicable_plan_discount(
    p_info: dict,
    invoice_validity: str,
    base_amount: float,
    plan_base_validity: str = "monthly",
) -> float:
    """
    Apply a subscriber plan's discount only when its configured tenure matches
    the invoice tenure being billed, clamped cleanly to [0, base_amount].
    """
    raw_discount = float(p_info.get("discount") or 0)
    if raw_discount <= 0 or base_amount <= 0:
        return 0.0
    discount_validity = (
        p_info.get("discount_validity")
        or p_info.get("selected_validity")
        or plan_base_validity
    )
    if discount_validity != invoice_validity:
        return 0.0
    return round(min(float(base_amount), raw_discount), 2)


# ─── WhatsApp config helpers ──────────────────────────────────────────────────

async def get_platform_whatsapp_config():
    """Return the global platform WhatsApp Cloud API config, or None if not set."""
    config = await db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0})
    if not config or not config.get("access_token"):
        return None
    return config


async def get_whatsapp_template_settings():
    """Return template assignment settings from admin config."""
    settings = await db.global_settings.find_one(
        {"type": "whatsapp_template_settings"}, {"_id": 0}
    )
    return settings or {}


# ─── Invoice payload builder ──────────────────────────────────────────────────

async def build_invoice_payload(operator_id: str, data: InvoiceCreate | InvoiceUpdate):
    """Build and validate the common invoice payload dict for create / update flows."""
    subscriber = await db.subscribers.find_one(
        {"id": data.subscriber_id, "operator_id": operator_id, "deleted_at": None}, {"_id": 0}
    )
    if not subscriber:
        raise HTTPException(status_code=404, detail="Subscriber not found")

    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    can_charge_gst = operator.get("charge_gst") and operator.get("gst_number")

    total_base = 0.0
    total_discount = 0.0
    total_tax = 0.0
    total_final = 0.0
    line_items = []

    for item in data.line_items:
        # Handle custom items (no plan linked)
        if item.is_custom:
            if not item.description:
                raise HTTPException(status_code=400, detail="Custom items require a description")

            final_amount = item.base_amount - item.discount
            enriched_item = item.model_dump()
            enriched_item["plan_name"] = item.description  # Use description as plan_name for display
            enriched_item["plan_description"] = None
            enriched_item["tax_amount"] = 0.0
            enriched_item["final_amount"] = round(final_amount, 2)
            enriched_item["service_start_date"] = item.service_start_date.isoformat()
            enriched_item["service_end_date"] = item.service_end_date.isoformat()
            line_items.append(enriched_item)

            total_base += item.base_amount
            total_discount += item.discount
            total_final += final_amount
            continue

        # Standard plan-based item
        if not item.plan_id:
            raise HTTPException(status_code=400, detail="Plan-based items require a plan_id")

        plan = await db.operator_plans.find_one({"id": item.plan_id, "deleted_at": None}, {"_id": 0})
        if not plan:
            raise HTTPException(status_code=404, detail=f"Plan {item.plan_id} not found")

        # Auto-calculate base_amount when selected_validity is provided
        effective_validity = item.selected_validity or plan.get("validity", "monthly")
        if item.selected_validity and item.selected_validity != plan.get("validity"):
            computed_price = _price_for_tenure(plan["price"], plan.get("validity", "monthly"), item.selected_validity)
        else:
            computed_price = item.base_amount  # use what the client sent (may already be correct)

        tax_amount = 0.0
        if can_charge_gst and plan.get("tax_percentage", 0) > 0:
            taxable = computed_price - item.discount
            if plan.get("tax_type") == "exclusive":
                tax_amount = taxable * (plan["tax_percentage"] / 100)
            elif plan.get("tax_type") == "inclusive":
                tax_amount = taxable - (taxable / (1 + plan["tax_percentage"] / 100))

        final_amount = computed_price - item.discount + (
            tax_amount if plan.get("tax_type") == "exclusive" else 0
        )

        plan_buying = plan.get("buying_cost")
        snap_buying = None
        if plan_buying is not None:
            snap_buying = _price_for_tenure(
                float(plan_buying),
                plan.get("validity", "monthly"),
                effective_validity,
            )

        enriched_item = item.model_dump()
        enriched_item["base_amount"] = round(computed_price, 2)
        enriched_item["buying_cost"] = round(snap_buying, 2) if snap_buying is not None else None
        enriched_item["plan_name"] = plan["name"]
        enriched_item["plan_description"] = plan.get("description")
        enriched_item["selected_validity"] = effective_validity
        enriched_item["tax_amount"] = round(tax_amount, 2)
        enriched_item["final_amount"] = round(final_amount, 2)
        enriched_item["service_start_date"] = item.service_start_date.isoformat()
        enriched_item["service_end_date"] = item.service_end_date.isoformat()
        line_items.append(enriched_item)

        total_base += computed_price
        total_discount += item.discount
        total_tax += tax_amount
        total_final += final_amount

    return {
        "subscriber": subscriber,
        "line_items": line_items,
        "base_amount": round(total_base, 2),
        "discount": round(total_discount, 2),
        "tax_amount": round(total_tax, 2),
        "final_amount": round(total_final, 2),
        "due_date": data.due_date.isoformat(),
    }


# ─── Previous-pending balance helper ─────────────────────────────────────────

async def get_pending_balance_for_subscriber(
    db,
    subscriber_id: str,
    operator_id: str,
    exclude_invoice_id: str | None = None,
) -> tuple[float, list[str]]:
    """
    Return (total_remaining_amount, [invoice_numbers]) for all unpaid invoices
    (status = pending | overdue | partial) belonging to this subscriber.
    For partial invoices, only the remaining balance (final_amount - amount_paid) is summed.

    Pass `exclude_invoice_id` to skip a specific invoice (safety guard).
    """
    query: dict = {
        "subscriber_id": subscriber_id,
        "operator_id": operator_id,
        "status": {"$in": ["pending", "overdue", "partial"]},
        "deleted_at": None,
    }
    if exclude_invoice_id:
        query["id"] = {"$ne": exclude_invoice_id}

    cursor = db.invoices.find(query, {"_id": 0, "final_amount": 1, "amount_paid": 1, "invoice_number": 1})
    docs = await cursor.to_list(None)

    total = 0.0
    numbers: list[str] = []
    for d in docs:
        remaining = d.get("final_amount", 0) - (d.get("amount_paid") or 0)
        if remaining > 0:
            total += remaining
            if d.get("invoice_number"):
                numbers.append(d["invoice_number"])

    return round(total, 2), numbers


async def mark_invoices_consolidated(
    db,
    invoice_numbers: list[str],
    operator_id: str,
    new_invoice_id: str,
) -> None:
    """
    Mark a list of invoices (by invoice_number + operator_id) as 'consolidated'.
    Sets status='consolidated' and consolidated_into=new_invoice_id so they cannot
    be paid separately. Only affects pending / overdue / partial invoices.
    """
    if not invoice_numbers:
        return
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    await db.invoices.update_many(
        {
            "invoice_number": {"$in": invoice_numbers},
            "operator_id": operator_id,
            "status": {"$in": ["pending", "overdue", "partial"]},
            "deleted_at": None,
        },
        {
            "$set": {
                "status": "consolidated",
                "consolidated_into": new_invoice_id,
                "updated_at": now,
            }
        },
    )


def make_previous_pending_line_item(pending_amount: float, invoice_numbers: list[str], now_iso: str) -> dict:
    """
    Build a custom line-item dict representing a previous-pending balance carryover.
    `invoice_numbers` — list of unpaid invoice numbers whose amounts are rolled up.
    `now_iso`         — ISO timestamp string used for service_start/end dates.
    """
    description = ", ".join(invoice_numbers) if invoice_numbers else "Previous invoices"
    return {
        "plan_id": None,
        "plan_name": "Previous Pending",
        "plan_description": None,
        "is_custom": True,
        "description": description,
        "base_amount": round(pending_amount, 2),
        "discount": 0.0,
        "tax_amount": 0.0,
        "final_amount": round(pending_amount, 2),
        "service_start_date": now_iso,
        "service_end_date": now_iso,
    }


# ─── Date parsing helper ──────────────────────────────────────────────────────

def parse_bulk_invoice_date(value: str, field_name: str) -> datetime:
    """
    Parse a date string in various common formats used in bulk CSV uploads.
    Raises ValueError with a descriptive message on failure.
    """
    raw = (value or "").strip()
    if not raw:
        raise ValueError(f"{field_name} is required")

    normalized = raw.replace("T", " ")
    for fmt in (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
    ):
        try:
            parsed = datetime.strptime(normalized, fmt)
            return parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    raise ValueError(
        f"Invalid date format for {field_name}: '{value}'. "
        "Expected formats: YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY"
    )


# ─── Payment collection helpers (shared by Dashboard & Payments) ──────────────

def get_invoice_collected_amount(inv: dict) -> float:
    """Return the actual cash/payment received for a paid or partial invoice."""
    status = inv.get("status")
    if status == "paid":
        return round(float(inv.get("final_amount") or 0), 2)
    if status == "partial":
        pr = inv.get("payments_received") or []
        if pr:
            return round(sum(float(rec.get("amount") or 0) for rec in pr), 2)
        return round(float(inv.get("amount_paid") or 0), 2)
    return 0.0


def get_invoice_pending_amount(inv: dict) -> float:
    """Return the remaining unpaid amount for a pending, overdue, or partial invoice."""
    status = inv.get("status")
    if status not in ("pending", "overdue", "partial"):
        return 0.0
    final_amount = float(inv.get("final_amount") or 0)
    if status == "partial":
        paid = get_invoice_collected_amount(inv)
    else:
        paid = float(inv.get("amount_paid") or 0)
    return round(max(0.0, final_amount - paid), 2)


def build_payment_records(invoices: list[dict]) -> list[dict]:
    """
    Expand paid and partial invoices into individual payment records.
    Shared by /operator/payments and /operator/dashboard so Total Collected always matches.
    """
    payments: list[dict] = []
    for inv in invoices:
        status = inv.get("status")
        if status == "paid":
            paid_at = inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at") or ""
            final_amt = round(float(inv.get("final_amount") or 0), 2)
            payments.append({
                "id": inv["id"],
                "invoice_number": inv.get("invoice_number", ""),
                "subscriber_id": inv.get("subscriber_id", ""),
                "subscriber_name": inv.get("subscriber_name", ""),
                "amount": final_amt,
                "amount_paid": final_amt,
                "payment_mode": inv.get("payment_mode", ""),
                "payment_id": inv.get("payment_id", ""),
                "paid_at": paid_at,
                "created_at": inv.get("created_at", ""),
                "status": "paid",
                "line_items": inv.get("line_items", []),
            })
        elif status == "partial":
            pr = inv.get("payments_received") or []
            if pr:
                for idx, rec in enumerate(pr):
                    amt = round(float(rec.get("amount") or 0), 2)
                    if amt <= 0:
                        continue
                    payments.append({
                        "id": f"{inv['id']}_partial_{idx}_{rec.get('date', '')}",
                        "invoice_number": inv.get("invoice_number", ""),
                        "subscriber_id": inv.get("subscriber_id", ""),
                        "subscriber_name": inv.get("subscriber_name", ""),
                        "amount": round(float(inv.get("final_amount") or 0), 2),
                        "amount_paid": amt,
                        "payment_mode": rec.get("mode", "") or inv.get("payment_mode", ""),
                        "payment_id": "",
                        "paid_at": rec.get("date") or inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at") or "",
                        "created_at": inv.get("created_at", ""),
                        "status": "partial",
                        "line_items": inv.get("line_items", []),
                    })
            else:
                amt = round(float(inv.get("amount_paid") or 0), 2)
                if amt > 0:
                    payments.append({
                        "id": inv["id"],
                        "invoice_number": inv.get("invoice_number", ""),
                        "subscriber_id": inv.get("subscriber_id", ""),
                        "subscriber_name": inv.get("subscriber_name", ""),
                        "amount": round(float(inv.get("final_amount") or 0), 2),
                        "amount_paid": amt,
                        "payment_mode": inv.get("payment_mode", ""),
                        "payment_id": inv.get("payment_id", ""),
                        "paid_at": inv.get("paid_at") or inv.get("updated_at") or inv.get("created_at") or "",
                        "created_at": inv.get("created_at", ""),
                        "status": "partial",
                        "line_items": inv.get("line_items", []),
                    })

    payments.sort(key=lambda x: x.get("paid_at") or x.get("created_at") or "", reverse=True)
    return payments


# ─── Subscriber plan sync & cancellation revert helpers ──────────────────────

def _to_ymd(value) -> Optional[str]:
    """Coerce a date/datetime/ISO-string to a YYYY-MM-DD string."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().strftime("%Y-%m-%d")
    if isinstance(value, date_type):
        return value.strftime("%Y-%m-%d")
    s = str(value)
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date().strftime("%Y-%m-%d")
    except ValueError:
        return s[:10] if len(s) >= 10 else None


async def _revert_plan_ids_for_subscriber(
    db,
    subscriber: dict,
    operator_id: str,
    exclude_invoice_id: str,
    plan_ids: list[str],
    cancelled_invoice: dict,
) -> bool:
    """
    Recompute or restore subscriber.plans[] entries for `plan_ids` after an invoice
    is cancelled (or a plan line item is removed during invoice edit).
    Returns True if subscriber.plans[] changed.
    """
    if not plan_ids or not subscriber:
        return False

    plans_updated = [dict(sp) for sp in (subscriber.get("plans") or [])]
    snapshot = cancelled_invoice.get("plan_sync_snapshot") or {}

    # Find all remaining non-cancelled, non-deleted invoices for this subscriber
    other_invoices = await db.invoices.find(
        {
            "subscriber_id": subscriber["id"],
            "operator_id": operator_id,
            "id": {"$ne": exclude_invoice_id},
            "status": {"$nin": ["cancelled"]},
            "deleted_at": None,
        },
        {"_id": 0, "id": 1, "plan_id": 1, "line_items": 1, "created_at": 1, "plan_sync_snapshot": 1},
    ).to_list(None)

    # Map plan_id -> cancelled invoice's line item (to match legacy expiry when snapshot is absent)
    cancelled_items_by_pid: dict[str, dict] = {}
    for li in (cancelled_invoice.get("line_items") or []):
        if not li.get("is_custom") and li.get("plan_id"):
            cancelled_items_by_pid[li["plan_id"]] = li

    changed = False
    for pid in plan_ids:
        existing_idx = next(
            (idx for idx, sp in enumerate(plans_updated) if sp.get("plan_id") == pid),
            None,
        )
        # Find the latest remaining active invoice line item for this plan_id
        best_end = ""
        best_start = ""
        best_validity = None
        for oinv in other_invoices:
            for li in (oinv.get("line_items") or []):
                if li.get("is_custom") or li.get("plan_id") != pid:
                    continue
                end_ymd = _to_ymd(li.get("service_end_date")) or ""
                start_ymd = _to_ymd(li.get("service_start_date")) or ""
                if end_ymd > best_end:
                    best_end = end_ymd
                    best_start = start_ymd
                    best_validity = li.get("selected_validity")

        snap_entry = snapshot.get(pid)

        if best_end:
            # Propagate our earlier baseline snapshot to any active invoice whose snapshot
            # recorded the state created by this cancelled invoice, so chained cancellations
            # still revert all the way back to the true baseline.
            c_end = _to_ymd((cancelled_items_by_pid.get(pid) or {}).get("service_end_date"))
            if snap_entry is not None and c_end:
                for oinv in other_invoices:
                    o_snap = dict(oinv.get("plan_sync_snapshot") or {})
                    o_pid_snap = o_snap.get(pid)
                    if o_pid_snap and o_pid_snap.get("existed"):
                        o_snap_expiry = (o_pid_snap.get("plan") or {}).get("plan_expiry_date")
                        if o_snap_expiry == c_end:
                            o_snap[pid] = (
                                {"existed": True, "plan": dict(snap_entry["plan"])}
                                if snap_entry.get("existed")
                                else {"existed": False}
                            )
                            await db.invoices.update_one(
                                {"id": oinv["id"]},
                                {"$set": {"plan_sync_snapshot": o_snap}},
                            )

            # Other non-cancelled invoices still cover this plan; use max(best_end, pre-invoice snapshot)
            snap_plan = (snap_entry or {}).get("plan") if (snap_entry or {}).get("existed") else None
            snap_expiry = (snap_plan or {}).get("plan_expiry_date") or ""
            if snap_plan and snap_expiry > best_end:
                target_start = snap_plan.get("plan_start_date")
                target_expiry = snap_expiry
                target_validity = snap_plan.get("selected_validity")
                target_status = snap_plan.get("status", "active")
            else:
                target_start = best_start or None
                target_expiry = best_end
                target_validity = best_validity
                target_status = "active"

            if existing_idx is not None:
                sp = plans_updated[existing_idx]
                if (
                    sp.get("plan_expiry_date") != target_expiry
                    or (target_start and sp.get("plan_start_date") != target_start)
                    or (target_validity and sp.get("selected_validity") != target_validity)
                    or sp.get("status") != target_status
                ):
                    sp["plan_expiry_date"] = target_expiry
                    if target_start:
                        sp["plan_start_date"] = target_start
                    if target_validity:
                        sp["selected_validity"] = target_validity
                    sp["status"] = target_status
                    changed = True
            continue

        # No other active invoices exist for this plan_id
        if snap_entry is not None:
            if not snap_entry.get("existed"):
                # This invoice originally added the plan to the subscriber — remove it
                if existing_idx is not None:
                    plans_updated.pop(existing_idx)
                    changed = True
            else:
                snap_plan = snap_entry.get("plan") or {}
                if existing_idx is not None:
                    plans_updated[existing_idx] = dict(snap_plan)
                    changed = True
        else:
            # Legacy fallback (no plan_sync_snapshot stored on the invoice)
            if existing_idx is not None:
                sp = plans_updated[existing_idx]
                c_li = cancelled_items_by_pid.get(pid) or {}
                c_end = _to_ymd(c_li.get("service_end_date"))
                c_start = _to_ymd(c_li.get("service_start_date"))
                if c_end and sp.get("plan_expiry_date") == c_end and c_start and not cancelled_invoice.get("is_first_invoice"):
                    if cancelled_invoice.get("is_auto_generated"):
                        reverted_expiry = c_start
                    else:
                        reverted_expiry = (date_type.fromisoformat(c_start) - timedelta(days=1)).strftime("%Y-%m-%d")
                    sp["plan_expiry_date"] = reverted_expiry
                    changed = True

    if changed:
        await db.subscribers.update_one(
            {"id": subscriber["id"]},
            {"$set": {"plans": plans_updated, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
    return changed


async def sync_subscriber_plans_from_invoice(
    db,
    subscriber_id: str,
    line_items: list,
    force: bool = False,
    invoice_id: Optional[str] = None,
    removed_plan_ids: Optional[list[str]] = None,
) -> None:
    """
    Sync subscriber.plans[] from an invoice's line_items (creation/update path)
    and persist pre-sync snapshots on the invoice so cancellation can revert accurately.
    """
    if not subscriber_id:
        return

    subscriber = await db.subscribers.find_one(
        {"id": subscriber_id, "deleted_at": None}, {"_id": 0}
    )
    if not subscriber:
        return

    existing_snapshot: dict = {}
    invoice_doc = None
    if invoice_id:
        invoice_doc = await db.invoices.find_one(
            {"id": invoice_id}, {"_id": 0, "id": 1, "operator_id": 1, "plan_sync_snapshot": 1, "line_items": 1, "is_auto_generated": 1, "is_first_invoice": 1}
        )
        if invoice_doc:
            existing_snapshot = dict(invoice_doc.get("plan_sync_snapshot") or {})

    # If a plan was removed during invoice edit, revert it first
    if removed_plan_ids and invoice_doc:
        reverted = await _revert_plan_ids_for_subscriber(
            db,
            subscriber,
            invoice_doc.get("operator_id", ""),
            invoice_id,
            removed_plan_ids,
            invoice_doc,
        )
        for pid in removed_plan_ids:
            existing_snapshot.pop(pid, None)
        if reverted:
            subscriber = await db.subscribers.find_one(
                {"id": subscriber_id, "deleted_at": None}, {"_id": 0}
            ) or subscriber

    plans_updated: list = [dict(sp) for sp in (subscriber.get("plans") or [])]
    changed = False
    snapshot_changed = bool(removed_plan_ids)

    for item in (line_items or []):
        if item.get("is_custom"):
            continue
        pid = item.get("plan_id")
        if not pid:
            continue

        new_start_str = _to_ymd(item.get("service_start_date"))
        new_expiry_str = _to_ymd(item.get("service_end_date"))
        if not new_expiry_str:
            continue

        existing_sp = next((sp for sp in plans_updated if sp.get("plan_id") == pid), None)

        if existing_sp:
            old_expiry_str = existing_sp.get("plan_expiry_date") or ""
            should_update = force or not old_expiry_str or new_expiry_str > old_expiry_str
            if should_update:
                if pid not in existing_snapshot:
                    existing_snapshot[pid] = {"existed": True, "plan": dict(existing_sp)}
                    snapshot_changed = True
                # Preserve the tenure that an existing discount belongs to before selected_validity shifts
                if float(existing_sp.get("discount") or 0) > 0 and not existing_sp.get("discount_validity"):
                    prior_validity = existing_sp.get("selected_validity")
                    if not prior_validity:
                        op_plan_doc = await db.operator_plans.find_one(
                            {"id": pid, "deleted_at": None}, {"_id": 0, "validity": 1}
                        )
                        prior_validity = (op_plan_doc or {}).get("validity")
                    if prior_validity:
                        existing_sp["discount_validity"] = prior_validity
                existing_sp["plan_expiry_date"] = new_expiry_str
                old_start_str = existing_sp.get("plan_start_date") or ""
                if new_start_str and (force or not old_start_str or new_start_str > old_start_str):
                    existing_sp["plan_start_date"] = new_start_str
                if existing_sp.get("status") != "active":
                    existing_sp["status"] = "active"
                if item.get("selected_validity"):
                    existing_sp["selected_validity"] = item["selected_validity"]
                changed = True
        else:
            if pid not in existing_snapshot:
                existing_snapshot[pid] = {"existed": False}
                snapshot_changed = True
            op_plan = await db.operator_plans.find_one(
                {"id": pid, "deleted_at": None}, {"_id": 0}
            )
            plan_name = (op_plan or {}).get("name") or item.get("plan_name") or ""
            new_sp = {
                "plan_id": pid,
                "plan_name": plan_name,
                "selected_validity": item.get("selected_validity") or (op_plan or {}).get("validity"),
                "plan_start_date": new_start_str,
                "plan_expiry_date": new_expiry_str,
                "billing_date": None,
                "discount": 0,
                "status": "active",
            }
            plans_updated.append(new_sp)
            changed = True

    if changed:
        await db.subscribers.update_one(
            {"id": subscriber_id},
            {"$set": {"plans": plans_updated, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )

    if invoice_id and snapshot_changed:
        await db.invoices.update_one(
            {"id": invoice_id},
            {"$set": {"plan_sync_snapshot": existing_snapshot}},
        )


async def revert_invoice_changes_on_cancel(
    db,
    invoice: dict,
    now_iso: Optional[str] = None,
) -> dict:
    """
    Revert all side-effects caused by an invoice when it is cancelled:
      1. Revert subscriber.plans[] expiry dates / start dates / status / added plans.
      2. Un-consolidate any older invoices that were rolled into this invoice.
    """
    now_str = now_iso or datetime.now(timezone.utc).isoformat()
    operator_id = invoice.get("operator_id", "")
    subscriber_id = invoice.get("subscriber_id")
    plans_reverted = False

    if subscriber_id:
        subscriber = await db.subscribers.find_one(
            {"id": subscriber_id, "deleted_at": None}, {"_id": 0}
        )
        if subscriber:
            affected_pids: list[str] = []
            for li in (invoice.get("line_items") or []):
                if not li.get("is_custom") and li.get("plan_id") and li["plan_id"] not in affected_pids:
                    affected_pids.append(li["plan_id"])
            for pid in (invoice.get("plan_sync_snapshot") or {}).keys():
                if pid not in affected_pids:
                    affected_pids.append(pid)
            if invoice.get("plan_id") and invoice["plan_id"] not in affected_pids:
                affected_pids.append(invoice["plan_id"])

            plans_reverted = await _revert_plan_ids_for_subscriber(
                db,
                subscriber,
                operator_id,
                invoice["id"],
                affected_pids,
                invoice,
            )

    # Revert consolidated older invoices rolled into this cancelled invoice
    consolidated_docs = await db.invoices.find(
        {
            "consolidated_into": invoice["id"],
            "operator_id": operator_id,
            "status": "consolidated",
            "deleted_at": None,
        },
        {"_id": 0, "id": 1, "amount_paid": 1, "due_date": 1},
    ).to_list(None)

    consolidated_reverted = 0
    for c_doc in consolidated_docs:
        if (c_doc.get("amount_paid") or 0) > 0:
            restored_status = "partial"
        elif c_doc.get("due_date") and c_doc["due_date"] < now_str:
            restored_status = "overdue"
        else:
            restored_status = "pending"

        await db.invoices.update_one(
            {"id": c_doc["id"]},
            {
                "$set": {
                    "status": restored_status,
                    "consolidated_into": None,
                    "updated_at": now_str,
                }
            },
        )
        consolidated_reverted += 1

    return {
        "plans_reverted": plans_reverted,
        "consolidated_reverted": consolidated_reverted,
    }
