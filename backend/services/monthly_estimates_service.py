"""Daily cached calculation of next 3-month operator invoice estimates."""
from __future__ import annotations

import calendar
from datetime import date as date_type, datetime, timedelta, timezone
from typing import Any, Optional

from dateutil.relativedelta import relativedelta

from services.invoice_helpers import (
    _VALIDITY_MONTHS,
    _price_for_tenure,
    _to_ymd,
    get_applicable_plan_discount,
)

IST = timezone(timedelta(hours=5, minutes=30))


def build_next_three_month_buckets(today_d: date_type) -> list[dict]:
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


async def _get_auto_invoice_days_before(db: Any) -> int:
    """Resolve clamped auto_invoice_days_before setting from global_settings."""
    days_before = 3
    if hasattr(db, "global_settings"):
        gs = await db.global_settings.find_one(
            {"type": "platform"},
            {"_id": 0, "auto_invoice_days_before": 1},
        ) or {}
        try:
            days_before = max(0, min(15, int(gs.get("auto_invoice_days_before", 3) or 0)))
        except (TypeError, ValueError):
            days_before = 3
    return days_before


async def compute_monthly_estimates_for_operator(
    db: Any,
    operator_id: str,
    operator: Optional[dict],
    today_d: date_type,
    days_before: Optional[int] = None,
) -> list[dict]:
    """Project total monthly invoice value to be generated across the next 3 calendar months."""
    buckets = build_next_three_month_buckets(today_d)
    window_start = buckets[0]["start"]
    window_end = buckets[-1]["end"]

    if days_before is None:
        days_before = await _get_auto_invoice_days_before(db)

    plan_map: dict[str, dict] = {}
    if hasattr(db, "operator_plans"):
        op_plans = await db.operator_plans.find(
            {"operator_id": operator_id, "deleted_at": None},
            {"_id": 0},
        ).to_list(None)
        plan_map = {p["id"]: p for p in op_plans if p.get("id")}

    subscribers: list[dict] = []
    if hasattr(db, "subscribers") and plan_map:
        subscribers = await db.subscribers.find(
            {"operator_id": operator_id, "status": "active", "deleted_at": None},
            {"_id": 0, "id": 1, "plans": 1},
        ).to_list(None)

    can_charge_gst = bool(operator and operator.get("charge_gst") and operator.get("gst_number"))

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
            svc_months = max(1, int(_VALIDITY_MONTHS.get(effective_validity, 1)))
            base_amount = _price_for_tenure(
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

            expiry_ymd = _to_ymd(p_info.get("plan_expiry_date"))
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


async def get_cached_monthly_estimates(
    db: Any,
    operator_id: str,
    operator: Optional[dict],
    now_utc: Optional[datetime] = None,
) -> tuple[list[dict], Optional[str]]:
    """Return cached daily monthly estimates; compute and persist once on initial cache miss."""
    if hasattr(db, "operator_monthly_estimates_cache"):
        cached = await db.operator_monthly_estimates_cache.find_one(
            {"operator_id": operator_id},
            {"_id": 0, "estimates": 1, "computed_at": 1},
        )
        if cached and isinstance(cached.get("estimates"), list):
            return cached["estimates"], cached.get("computed_at")

        now_dt = now_utc or datetime.now(timezone.utc)
        today_ist = now_dt.astimezone(IST).date()
        estimates = await compute_monthly_estimates_for_operator(db, operator_id, operator, today_ist)
        now_iso = now_dt.isoformat()
        await db.operator_monthly_estimates_cache.update_one(
            {"operator_id": operator_id},
            {
                "$set": {
                    "operator_id": operator_id,
                    "estimates": estimates,
                    "computed_at": now_iso,
                    "computed_for_date": today_ist.isoformat(),
                    "updated_at": now_iso,
                }
            },
            upsert=True,
        )
        return estimates, now_iso

    now_dt = now_utc or datetime.now(timezone.utc)
    today_ist = now_dt.astimezone(IST).date()
    estimates = await compute_monthly_estimates_for_operator(db, operator_id, operator, today_ist)
    return estimates, now_dt.isoformat()


async def refresh_all_operator_monthly_estimates(
    db: Any,
    now_utc: Optional[datetime] = None,
) -> dict[str, Any]:
    """Recompute and cache 3-month invoice estimates for all active operators once daily."""
    now_dt = now_utc or datetime.now(timezone.utc)
    today_ist = now_dt.astimezone(IST).date()
    now_iso = now_dt.isoformat()
    days_before = await _get_auto_invoice_days_before(db)

    operators = await db.operators.find({"deleted_at": None}, {"_id": 0}).to_list(None)
    processed = 0
    for op in operators:
        op_id = op.get("id")
        if not op_id:
            continue
        estimates = await compute_monthly_estimates_for_operator(
            db,
            op_id,
            op,
            today_ist,
            days_before=days_before,
        )
        await db.operator_monthly_estimates_cache.update_one(
            {"operator_id": op_id},
            {
                "$set": {
                    "operator_id": op_id,
                    "estimates": estimates,
                    "computed_at": now_iso,
                    "computed_for_date": today_ist.isoformat(),
                    "updated_at": now_iso,
                }
            },
            upsert=True,
        )
        processed += 1

    return {
        "operators_processed": processed,
        "computed_for_date": today_ist.isoformat(),
        "computed_at": now_iso,
    }
