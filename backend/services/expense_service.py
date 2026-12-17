"""Operator expenses, automatic monthly staff salary sync, and category aggregations."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Optional

from utils import generate_id

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
EXPENSE_CATEGORIES = ("daily_expense", "material_cost", "salary")
STAFF_ALLOWED_CATEGORIES = ("daily_expense", "material_cost")
EXPENSE_PAYMENT_MODES = ("cash", "upi", "bank_transfer", "card", "other")


def ist_today(now_utc: Optional[datetime] = None):
    """Return current date in Asia/Kolkata IST."""
    dt = now_utc or datetime.now(timezone.utc)
    return dt.astimezone(IST).date()


def _initial_salary_expense_date(staff_doc: dict, salary_month: str) -> str:
    """Default monthly salary visibility date to 1st of month (or hire date in first month)."""
    month_first = f"{salary_month}-01"
    created_raw = str(staff_doc.get("created_at") or "")
    if created_raw.startswith(salary_month) and len(created_raw) >= 10:
        ymd = created_raw[:10]
        if len(ymd) == 10 and ymd[4] == "-" and ymd[7] == "-":
            return ymd
    return month_first


async def sync_staff_monthly_salary_for_member(
    db: Any,
    operator_id: str,
    staff_doc: dict,
    target_month: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> Optional[str]:
    """Idempotently create or update the monthly salary expense for one active staff member."""
    if not hasattr(db, "operator_expenses") or not staff_doc:
        return None
    staff_id = staff_doc.get("id")
    if not staff_id or staff_doc.get("deleted_at") is not None:
        return None

    now_dt = now_utc or datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    salary_month = target_month or ist_today(now_dt).strftime("%Y-%m")
    salary_amount = round(float(staff_doc.get("salary") or 0.0), 2)
    is_active = (staff_doc.get("status") or "active") == "active"

    existing = await db.operator_expenses.find_one(
        {
            "operator_id": operator_id,
            "staff_id": staff_id,
            "salary_month": salary_month,
            "is_auto_salary": True,
            "deleted_at": None,
        },
        {"_id": 0},
    )

    if not is_active or salary_amount <= 0:
        if existing and not existing.get("is_manual_override") and salary_month == ist_today(now_dt).strftime("%Y-%m"):
            await db.operator_expenses.update_one(
                {"id": existing["id"]},
                {"$set": {"deleted_at": now_iso, "updated_at": now_iso}},
            )
            return "removed"
        return None

    title = f"Staff Salary - {staff_doc.get('name') or 'Staff'} ({salary_month})"
    if existing:
        if existing.get("is_manual_override"):
            return "preserved_override"
        if round(float(existing.get("amount") or 0), 2) != salary_amount or existing.get("title") != title:
            await db.operator_expenses.update_one(
                {"id": existing["id"]},
                {"$set": {"amount": salary_amount, "title": title, "updated_at": now_iso}},
            )
            return "updated"
        return "unchanged"

    expense_doc = {
        "id": generate_id(),
        "operator_id": operator_id,
        "category": "salary",
        "title": title,
        "amount": salary_amount,
        "expense_date": _initial_salary_expense_date(staff_doc, salary_month),
        "payment_mode": "bank_transfer",
        "notes": "Auto-added monthly staff salary",
        "staff_id": staff_id,
        "salary_month": salary_month,
        "is_auto_salary": True,
        "is_manual_override": False,
        "created_by_id": "system",
        "created_by_name": "Auto Salary",
        "created_by_role": "system",
        "created_at": now_iso,
        "updated_at": now_iso,
        "deleted_at": None,
    }
    try:
        await db.operator_expenses.insert_one(expense_doc)
        return "created"
    except Exception as exc:
        if "duplicate" in str(exc).lower() or "E11000" in str(exc):
            return "unchanged"
        raise


async def ensure_operator_monthly_salaries(
    db: Any,
    operator_id: str,
    target_month: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> dict[str, int]:
    """Ensure every active salaried staff member has an auto salary entry for target_month."""
    summary = {"created": 0, "updated": 0, "unchanged": 0}
    if not hasattr(db, "users") or not hasattr(db, "operator_expenses"):
        return summary

    staff_list = await db.users.find(
        {
            "operator_id": operator_id,
            "role": "staff",
            "status": "active",
            "deleted_at": None,
        },
        {"_id": 0, "password": 0},
    ).to_list(500)

    for member in staff_list:
        if float(member.get("salary") or 0) <= 0:
            continue
        status = await sync_staff_monthly_salary_for_member(
            db, operator_id, member, target_month=target_month, now_utc=now_utc
        )
        if status in summary:
            summary[status] += 1
    return summary


async def sync_all_operators_monthly_salaries(
    db: Any,
    now_utc: Optional[datetime] = None,
) -> dict[str, Any]:
    """Daily/monthly cron helper syncing current-month staff salaries across all active operators."""
    now_dt = now_utc or datetime.now(timezone.utc)
    target_month = ist_today(now_dt).strftime("%Y-%m")
    operators = await db.operators.find({"deleted_at": None}, {"_id": 0, "id": 1}).to_list(None)
    operators_processed = 0
    created_total = 0
    updated_total = 0
    for op in operators:
        op_id = op.get("id")
        if not op_id:
            continue
        res = await ensure_operator_monthly_salaries(db, op_id, target_month=target_month, now_utc=now_dt)
        operators_processed += 1
        created_total += res["created"]
        updated_total += res["updated"]
    return {
        "salary_month": target_month,
        "operators_processed": operators_processed,
        "salaries_created": created_total,
        "salaries_updated": updated_total,
    }


async def aggregate_expenses_by_category(
    db: Any,
    operator_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    include_salary: bool = True,
) -> dict[str, float]:
    """Aggregate expense amounts by category via MongoDB $group (with safe in-memory fallback for tests)."""
    totals = {"daily_expense": 0.0, "material_cost": 0.0, "salary": 0.0, "total": 0.0}
    if not hasattr(db, "operator_expenses"):
        return totals

    match_filter: dict[str, Any] = {
        "operator_id": operator_id,
        "deleted_at": None,
    }
    if not include_salary:
        match_filter["category"] = {"$in": list(STAFF_ALLOWED_CATEGORIES)}
    if start_date or end_date:
        date_q: dict[str, str] = {}
        if start_date:
            date_q["$gte"] = start_date[:10]
        if end_date:
            date_q["$lte"] = end_date[:10]
        match_filter["expense_date"] = date_q

    coll = db.operator_expenses
    if hasattr(coll, "aggregate"):
        pipeline = [
            {"$match": match_filter},
            {"$group": {"_id": "$category", "total": {"$sum": "$amount"}}},
        ]
        grouped = await coll.aggregate(pipeline).to_list(10)
        for row in grouped:
            cat = row.get("_id")
            if cat in ("daily_expense", "material_cost", "salary"):
                totals[cat] = round(float(row.get("total") or 0.0), 2)
    else:
        docs = await coll.find(match_filter, {"_id": 0, "category": 1, "amount": 1}).to_list(None)
        for d in docs:
            cat = d.get("category")
            if cat in ("daily_expense", "material_cost", "salary"):
                totals[cat] = round(totals[cat] + float(d.get("amount") or 0.0), 2)

    if not include_salary:
        totals["salary"] = 0.0
    totals["total"] = round(
        totals["daily_expense"] + totals["material_cost"] + totals["salary"],
        2,
    )
    return totals
