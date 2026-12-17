"""Operator expenses management (daily expenses, material costs, and staff salaries)."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from models import ExpenseCreate, ExpenseResponse, ExpenseUpdate
from routers._module_proxy import ModuleFacadeProxy
from sanitization import sanitize_text
from services.expense_service import (
    EXPENSE_CATEGORIES,
    EXPENSE_PAYMENT_MODES,
    STAFF_ALLOWED_CATEGORIES,
    aggregate_expenses_by_category,
    ensure_operator_monthly_salaries,
)

router = APIRouter()
_op = ModuleFacadeProxy("routers.operator")


def _require_manage_expenses(current_user: dict) -> dict:
    """Enforce operator role or staff with explicit manage_expenses permission."""
    if current_user.get("role") == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot access operator expenses")
    if current_user.get("role") == "staff":
        perms = current_user.get("permissions") or []
        if "manage_expenses" not in perms:
            raise HTTPException(status_code=403, detail="Permission 'manage_expenses' required")
    return current_user


def _validate_expense_date(raw_date: str) -> str:
    clean = sanitize_text(raw_date or "").strip()[:10]
    try:
        datetime.strptime(clean, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid expense_date format; expected YYYY-MM-DD") from exc
    return clean


def _parse_expense_response(doc: dict) -> ExpenseResponse:
    return ExpenseResponse(
        **{
            **doc,
            "created_at": datetime.fromisoformat(doc["created_at"]) if isinstance(doc.get("created_at"), str) else doc["created_at"],
            "updated_at": datetime.fromisoformat(doc["updated_at"]) if isinstance(doc.get("updated_at"), str) else doc.get("updated_at"),
        }
    )


@router.get("/expenses")
async def get_expenses(
    page: int = Query(1, ge=1),
    limit: int = Query(15, ge=1, le=200),
    category: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: Optional[str] = "expense_date",
    sort_order: Optional[str] = "desc",
    current_user: dict = Depends(_op.require_operator),
):
    """List paginated operator expenses and $group category totals (staff hidden from salaries)."""
    _require_manage_expenses(current_user)
    operator_id = current_user["operator_id"]
    is_staff = current_user.get("role") == "staff"

    # Keep current-month active staff salaries synced for operator views
    if not is_staff:
        await ensure_operator_monthly_salaries(_op.db, operator_id)

    category_clean = sanitize_text(category).strip() if category else None
    if category_clean and category_clean != "all":
        if is_staff and category_clean == "salary":
            raise HTTPException(status_code=403, detail="Staff users cannot view salary expenses")
        if category_clean not in EXPENSE_CATEGORIES:
            raise HTTPException(status_code=400, detail=f"Invalid category '{category_clean}'")

    start_clean = sanitize_text(start_date).strip()[:10] if start_date else None
    end_clean = sanitize_text(end_date).strip()[:10] if end_date else None
    search_clean = sanitize_text(search).strip() if search else None

    query: dict = {"operator_id": operator_id, "deleted_at": None}
    if category_clean and category_clean != "all":
        query["category"] = category_clean
    elif is_staff:
        query["category"] = {"$in": list(STAFF_ALLOWED_CATEGORIES)}

    if start_clean or end_clean:
        date_q: dict = {}
        if start_clean:
            date_q["$gte"] = start_clean
        if end_clean:
            date_q["$lte"] = end_clean
        query["expense_date"] = date_q

    if search_clean:
        rx = {"$regex": search_clean, "$options": "i"}
        query["$or"] = [{"title": rx}, {"notes": rx}, {"payment_mode": rx}]

    page = page if isinstance(page, int) else 1
    limit = limit if isinstance(limit, int) else 15
    sort_field = "amount" if sort_by == "amount" else "expense_date"
    sort_dir = 1 if (sort_order or "").lower() == "asc" else -1
    sort_spec = [(sort_field, sort_dir), ("created_at", -1)]

    total = await _op.db.operator_expenses.count_documents(query)
    skip = (page - 1) * limit
    cursor = _op.db.operator_expenses.find(query, {"_id": 0})
    if hasattr(cursor, "sort"):
        cursor = cursor.sort(sort_spec)
    if hasattr(cursor, "skip"):
        cursor = cursor.skip(skip).limit(limit)
        docs = await cursor.to_list(limit)
    else:
        all_docs = await cursor.to_list(None)
        all_docs.sort(
            key=lambda d: (d.get(sort_field) or (0 if sort_field == "amount" else ""), d.get("created_at") or ""),
            reverse=(sort_dir == -1),
        )
        docs = all_docs[skip: skip + limit]

    summary = await aggregate_expenses_by_category(
        _op.db,
        operator_id,
        start_date=start_clean,
        end_date=end_clean,
        include_salary=(not is_staff),
    )

    return {
        "expenses": [_parse_expense_response(d).model_dump() for d in docs],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": max(1, (total + limit - 1) // limit),
        "summary": summary,
    }


@router.post("/expenses", response_model=ExpenseResponse)
async def create_expense(
    data: ExpenseCreate,
    current_user: dict = Depends(_op.require_operator),
):
    """Create a daily expense, material cost, or manual salary record."""
    _require_manage_expenses(current_user)
    operator_id = current_user["operator_id"]
    if await _op.check_operator_read_only(operator_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    if data.category not in EXPENSE_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Invalid category '{data.category}'")
    if current_user.get("role") == "staff" and data.category == "salary":
        raise HTTPException(status_code=403, detail="Staff users cannot add or view salary expenses")

    payment_mode = (data.payment_mode or "cash").strip().lower()
    if payment_mode not in EXPENSE_PAYMENT_MODES:
        payment_mode = "other"

    title = (data.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Expense title is required")

    expense_date = _validate_expense_date(data.expense_date)
    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "id": _op.generate_id(),
        "operator_id": operator_id,
        "category": data.category,
        "title": title,
        "amount": round(float(data.amount), 2),
        "expense_date": expense_date,
        "payment_mode": payment_mode,
        "notes": data.notes,
        "staff_id": data.staff_id,
        "salary_month": data.salary_month or (expense_date[:7] if data.category == "salary" else None),
        "is_auto_salary": False,
        "is_manual_override": False,
        "created_by_id": current_user.get("id"),
        "created_by_name": current_user.get("name"),
        "created_by_role": current_user.get("role"),
        "created_at": now_iso,
        "updated_at": now_iso,
        "deleted_at": None,
    }
    await _op.db.operator_expenses.insert_one(doc)
    await _op.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "expense_created", "expenses", None,
        {"id": doc["id"], "category": doc["category"], "title": doc["title"], "amount": doc["amount"], "expense_date": expense_date},
        operator_id=operator_id, ip_address=current_user.get("_ip_address"),
    )
    return _parse_expense_response(doc)


@router.put("/expenses/{expense_id}", response_model=ExpenseResponse)
async def update_expense(
    expense_id: str,
    data: ExpenseUpdate,
    current_user: dict = Depends(_op.require_operator),
):
    """Update an existing expense; marks auto-salary edits as manual overrides."""
    _require_manage_expenses(current_user)
    operator_id = current_user["operator_id"]
    if await _op.check_operator_read_only(operator_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    existing = await _op.db.operator_expenses.find_one(
        {"id": expense_id, "operator_id": operator_id, "deleted_at": None},
        {"_id": 0},
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Expense not found")

    is_staff = current_user.get("role") == "staff"
    if is_staff and existing.get("category") == "salary":
        raise HTTPException(status_code=403, detail="Staff users cannot modify salary expenses")

    updates: dict = {"updated_at": datetime.now(timezone.utc).isoformat()}
    payload = data.model_dump(exclude_unset=True)

    if "category" in payload and payload["category"] is not None:
        if payload["category"] not in EXPENSE_CATEGORIES:
            raise HTTPException(status_code=400, detail=f"Invalid category '{payload['category']}'")
        if is_staff and payload["category"] == "salary":
            raise HTTPException(status_code=403, detail="Staff users cannot set salary category")
        updates["category"] = payload["category"]

    if "title" in payload and payload["title"] is not None:
        clean_title = payload["title"].strip()
        if not clean_title:
            raise HTTPException(status_code=400, detail="Expense title is required")
        updates["title"] = clean_title

    if "amount" in payload and payload["amount"] is not None:
        updates["amount"] = round(float(payload["amount"]), 2)

    if "expense_date" in payload and payload["expense_date"] is not None:
        updates["expense_date"] = _validate_expense_date(payload["expense_date"])

    if "payment_mode" in payload and payload["payment_mode"] is not None:
        pm = payload["payment_mode"].strip().lower()
        updates["payment_mode"] = pm if pm in EXPENSE_PAYMENT_MODES else "other"

    if "notes" in payload:
        updates["notes"] = payload["notes"]

    if existing.get("is_auto_salary"):
        updates["is_manual_override"] = True

    await _op.db.operator_expenses.update_one({"id": expense_id}, {"$set": updates})
    updated = await _op.db.operator_expenses.find_one({"id": expense_id}, {"_id": 0})
    await _op.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "expense_updated", "expenses",
        {"title": existing.get("title"), "amount": existing.get("amount"), "category": existing.get("category")},
        {"title": updated.get("title"), "amount": updated.get("amount"), "category": updated.get("category")},
        operator_id=operator_id, ip_address=current_user.get("_ip_address"),
    )
    return _parse_expense_response(updated)


@router.delete("/expenses/{expense_id}")
async def delete_expense(
    expense_id: str,
    current_user: dict = Depends(_op.require_operator_no_staff),
):
    """Soft-delete an expense record (operator only)."""
    operator_id = current_user["operator_id"]
    if await _op.check_operator_read_only(operator_id):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")

    existing = await _op.db.operator_expenses.find_one(
        {"id": expense_id, "operator_id": operator_id, "deleted_at": None},
        {"_id": 0},
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Expense not found")

    now_iso = datetime.now(timezone.utc).isoformat()
    await _op.db.operator_expenses.update_one(
        {"id": expense_id},
        {"$set": {"deleted_at": now_iso, "updated_at": now_iso}},
    )
    await _op.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "expense_deleted", "expenses",
        {"id": expense_id, "title": existing.get("title"), "amount": existing.get("amount"), "category": existing.get("category")},
        None,
        operator_id=operator_id, ip_address=current_user.get("_ip_address"),
    )
    return {"message": "Expense deleted"}
