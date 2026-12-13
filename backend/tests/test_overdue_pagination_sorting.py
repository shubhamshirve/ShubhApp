"""Offline unit tests for automatic overdue status transitions, pagination (limit=15), and amount sorting."""
import asyncio
import copy
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.invoice_helpers import is_due_date_passed, sync_overdue_invoices
from services.cron_service import CronJobService, run_daily_overdue_check


class _FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, field, direction=1):
        reverse = direction == -1
        self._docs.sort(key=lambda d: (d.get(field) is None, d.get(field)), reverse=reverse)
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        if n is not None:
            self._docs = self._docs[:n]
        return self

    def batch_size(self, _n):
        return self

    async def __aiter__(self):
        for doc in self._docs:
            yield copy.deepcopy(doc)

    async def to_list(self, length=None):
        docs = self._docs if length is None else self._docs[:length]
        return [copy.deepcopy(d) for d in docs]


class _FakeColl:
    def __init__(self, docs=None):
        self.docs = docs or []

    def _match(self, doc, query):
        for key, val in query.items():
            if key == "$or":
                if not any(self._match(doc, sub) for sub in val):
                    return False
                continue
            doc_val = doc.get(key)
            if isinstance(val, dict):
                if "$ne" in val and doc_val == val["$ne"]:
                    return False
                if "$nin" in val and doc_val in val["$nin"]:
                    return False
                if "$in" in val and doc_val not in val["$in"]:
                    return False
                if "$gte" in val and (doc_val is None or doc_val < val["$gte"]):
                    return False
                if "$lt" in val and (doc_val is None or doc_val >= val["$lt"]):
                    return False
                if "$lte" in val and (doc_val is None or doc_val > val["$lte"]):
                    return False
                if "$regex" in val:
                    import re
                    if doc_val is None:
                        return False
                    flags = re.IGNORECASE if "i" in val.get("$options", "") else 0
                    if not re.search(val["$regex"], str(doc_val), flags):
                        return False
            elif doc_val != val:
                return False
        return True

    async def find_one(self, query, projection=None):
        for doc in self.docs:
            if self._match(doc, query):
                return copy.deepcopy(doc)
        return None

    def find(self, query, projection=None):
        return _FakeCursor([d for d in self.docs if self._match(d, query)])

    async def count_documents(self, query):
        return sum(1 for d in self.docs if self._match(d, query))

    async def insert_one(self, doc):
        self.docs.append(copy.deepcopy(doc))

    async def insert_many(self, docs):
        for doc in docs:
            self.docs.append(copy.deepcopy(doc))

    async def update_one(self, query, update, upsert=False):
        for doc in self.docs:
            if self._match(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                if "$push" in update:
                    for k, v in update["$push"].items():
                        doc.setdefault(k, []).append(copy.deepcopy(v))
                return
        if upsert:
            new_doc = {k: copy.deepcopy(v) for k, v in query.items() if not isinstance(v, dict)}
            if "$setOnInsert" in update:
                for k, v in update["$setOnInsert"].items():
                    new_doc[k] = copy.deepcopy(v)
            if "$set" in update:
                for k, v in update["$set"].items():
                    new_doc[k] = copy.deepcopy(v)
            if "$inc" in update:
                for k, v in update["$inc"].items():
                    new_doc[k] = new_doc.get(k, 0) + v
            if "$push" in update:
                for k, v in update["$push"].items():
                    new_doc.setdefault(k, []).append(copy.deepcopy(v))
            self.docs.append(new_doc)

    async def find_one_and_update(self, query, update, upsert=False, return_document=None, projection=None):
        from pymongo import ReturnDocument
        for doc in self.docs:
            if self._match(doc, query):
                before = copy.deepcopy(doc)
                if "$inc" in update:
                    for k, v in update["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                if "$push" in update:
                    for k, v in update["$push"].items():
                        doc.setdefault(k, []).append(copy.deepcopy(v))
                res = copy.deepcopy(doc) if return_document == ReturnDocument.AFTER else before
                if projection and projection.get("_id") == 0:
                    res.pop("_id", None)
                return res
        if upsert:
            new_doc = {k: copy.deepcopy(v) for k, v in query.items() if not isinstance(v, dict)}
            if "$setOnInsert" in update:
                for k, v in update["$setOnInsert"].items():
                    new_doc[k] = copy.deepcopy(v)
            if "$inc" in update:
                for k, v in update["$inc"].items():
                    new_doc[k] = new_doc.get(k, 0) + v
            if "$set" in update:
                for k, v in update["$set"].items():
                    new_doc[k] = copy.deepcopy(v)
            if "$push" in update:
                for k, v in update["$push"].items():
                    new_doc.setdefault(k, []).append(copy.deepcopy(v))
            self.docs.append(new_doc)
            if return_document == ReturnDocument.AFTER:
                res = copy.deepcopy(new_doc)
                if projection and projection.get("_id") == 0:
                    res.pop("_id", None)
                return res
        return None

    async def delete_one(self, query):
        for idx, doc in enumerate(self.docs):
            if self._match(doc, query):
                self.docs.pop(idx)
                return type("Res", (), {"deleted_count": 1})()
        return type("Res", (), {"deleted_count": 0})()

    async def delete_many(self, query):
        kept = [d for d in self.docs if not self._match(d, query)]
        deleted = len(self.docs) - len(kept)
        self.docs = kept
        return type("Res", (), {"deleted_count": deleted})()

    def aggregate(self, pipeline):
        docs = [copy.deepcopy(d) for d in self.docs]

        def _eval_expr(doc, expr):
            if isinstance(expr, str):
                if expr.startswith("$"):
                    return doc.get(expr[1:])
                return expr
            if isinstance(expr, dict):
                if "$substr" in expr:
                    field_expr, start, length = expr["$substr"]
                    val = str(_eval_expr(doc, field_expr) or "")
                    return val[start : start + length]
                if "$cond" in expr:
                    cond_expr, t_val, f_val = expr["$cond"]
                    return t_val if _eval_expr(doc, cond_expr) else f_val
                if "$eq" in expr:
                    lhs, rhs = expr["$eq"]
                    return _eval_expr(doc, lhs) == _eval_expr(doc, rhs)
            return expr

        for stage in pipeline:
            if "$match" in stage:
                docs = [d for d in docs if self._match(d, stage["$match"])]
            elif "$group" in stage:
                spec = stage["$group"]
                groups = {}
                for d in docs:
                    gid = _eval_expr(d, spec["_id"])
                    if gid not in groups:
                        groups[gid] = {"_id": gid}
                        for fld, op in spec.items():
                            if fld != "_id":
                                groups[gid][fld] = 0
                    for fld, op in spec.items():
                        if fld == "_id":
                            continue
                        if isinstance(op, dict) and "$sum" in op:
                            groups[gid][fld] += _eval_expr(d, op["$sum"])
                docs = list(groups.values())
            elif "$sort" in stage:
                for fld, direction in reversed(list(stage["$sort"].items())):
                    docs.sort(key=lambda d: (d.get(fld) is None, d.get(fld)), reverse=(direction == -1))
            elif "$limit" in stage:
                docs = docs[: stage["$limit"]]
        return _FakeCursor(docs)

    async def update_many(self, query, update):
        matched = 0
        for doc in self.docs:
            if self._match(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                matched += 1
        return type("Res", (), {"modified_count": matched})()


class _FakeDB:
    def __init__(self, **collections):
        self.invoices = _FakeColl(collections.get("invoices"))
        self.global_settings = _FakeColl(collections.get("global_settings"))
        self.audit_logs = _FakeColl(collections.get("audit_logs"))
        self.saas_payments = _FakeColl(collections.get("saas_payments"))
        self.operators = _FakeColl(collections.get("operators"))
        self.saas_plans = _FakeColl(collections.get("saas_plans"))
        self.wallet_transactions = _FakeColl(collections.get("wallet_transactions"))
        self.subscribers = _FakeColl(collections.get("subscribers"))
        self.users = _FakeColl(collections.get("users"))
        self.announcements = _FakeColl(collections.get("announcements"))
        self.notification_queue = _FakeColl(collections.get("notification_queue"))
        self.whatsapp_templates = _FakeColl(collections.get("whatsapp_templates"))
        self.operator_wallets = _FakeColl(collections.get("operator_wallets"))
        self.operator_plans = _FakeColl(collections.get("operator_plans"))
        self.payment_gateways = _FakeColl(collections.get("payment_gateways"))
        self.whatsapp_message_logs = _FakeColl(collections.get("whatsapp_message_logs"))
        self.checkout_orders = _FakeColl(collections.get("checkout_orders"))
        self.whatsapp_web_templates = _FakeColl(collections.get("whatsapp_web_templates"))


def test_is_due_date_passed_respects_ist_calendar_day():
    # Reference: 2026-12-04 01:45 IST = 2026-12-03 20:15 UTC
    ref_now = datetime(2026, 12, 3, 20, 15, tzinfo=timezone.utc)

    # UI-selected Dec 3 in IST -> 2026-12-02T18:30:00.000Z (due date passed!)
    assert is_due_date_passed("2026-12-02T18:30:00.000Z", now_utc=ref_now) is True
    # UI-selected Dec 4 in IST -> 2026-12-03T18:30:00.000Z (due today, NOT passed)
    assert is_due_date_passed("2026-12-03T18:30:00.000Z", now_utc=ref_now) is False
    # Naive date strings from auto-invoice / bulk upload
    assert is_due_date_passed("2026-12-03T00:00:00", now_utc=ref_now) is True
    assert is_due_date_passed("2026-12-04T00:00:00", now_utc=ref_now) is False
    assert is_due_date_passed("2026-12-05T00:00:00+00:00", now_utc=ref_now) is False
    assert is_due_date_passed(None, now_utc=ref_now) is False


def test_sync_overdue_invoices_transitions_only_eligible_pending():
    ref_now = datetime(2026, 12, 3, 20, 15, tzinfo=timezone.utc)  # 2026-12-04 IST
    db = _FakeDB(
        invoices=[
            {"id": "inv_past", "operator_id": "op1", "status": "pending", "due_date": "2026-12-03T00:00:00+00:00", "deleted_at": None},
            {"id": "inv_today", "operator_id": "op1", "status": "pending", "due_date": "2026-12-03T18:30:00.000Z", "deleted_at": None},
            {"id": "inv_future", "operator_id": "op1", "status": "pending", "due_date": "2026-12-10T00:00:00+00:00", "deleted_at": None},
            {"id": "inv_paid", "operator_id": "op1", "status": "paid", "due_date": "2026-12-01T00:00:00+00:00", "deleted_at": None},
            {"id": "inv_partial", "operator_id": "op1", "status": "partial", "due_date": "2026-12-01T00:00:00+00:00", "deleted_at": None},
            {"id": "inv_cancelled", "operator_id": "op1", "status": "cancelled", "due_date": "2026-12-01T00:00:00+00:00", "deleted_at": None},
            {"id": "inv_deleted", "operator_id": "op1", "status": "pending", "due_date": "2026-12-01T00:00:00+00:00", "deleted_at": "2026-12-02T00:00:00"},
            {"id": "inv_op2", "operator_id": "op2", "status": "pending", "due_date": "2026-12-01T00:00:00+00:00", "deleted_at": None},
        ]
    )

    async def _run():
        count_op1 = await sync_overdue_invoices(db, operator_id="op1", now_utc=ref_now)
        assert count_op1 == 1
        statuses = {d["id"]: d["status"] for d in db.invoices.docs}
        assert statuses["inv_past"] == "overdue"
        assert statuses["inv_today"] == "pending"
        assert statuses["inv_future"] == "pending"
        assert statuses["inv_paid"] == "paid"
        assert statuses["inv_partial"] == "partial"
        assert statuses["inv_cancelled"] == "cancelled"
        assert statuses["inv_deleted"] == "pending"
        assert statuses["inv_op2"] == "pending"  # scoped to op1

        # Global sync picks up op2
        count_all = await sync_overdue_invoices(db, now_utc=ref_now)
        assert count_all == 1
        assert (await db.invoices.find_one({"id": "inv_op2"}))["status"] == "overdue"

    asyncio.run(_run())


def test_cron_daily_overdue_check_and_maintenance(monkeypatch):
    import services.cron_service as cron_mod

    past_due = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    db = _FakeDB(
        invoices=[
            {"id": "inv1", "operator_id": "op1", "status": "pending", "due_date": past_due, "deleted_at": None},
        ],
    )
    maint_flag = {"active": False}

    async def fake_maint(_db):
        return {"maintenance_mode": maint_flag["active"], "maintenance_message": "Maintenance"}

    monkeypatch.setattr(cron_mod, "get_maintenance_state", fake_maint)

    async def _run():
        res = await run_daily_overdue_check(db)
        assert res["marked_overdue"] == 1
        assert (await db.invoices.find_one({"id": "inv1"}))["status"] == "overdue"
        assert len(db.audit_logs.docs) == 1
        assert db.audit_logs.docs[0]["new_value"]["job_id"] == "daily_overdue_check"

        # Maintenance mode skips
        db.invoices.docs.append(
            {"id": "inv2", "operator_id": "op1", "status": "pending", "due_date": past_due, "deleted_at": None}
        )
        maint_flag["active"] = True
        res_maint = await CronJobService(db).mark_overdue_invoices()
        assert res_maint["skipped"] is True
        assert (await db.invoices.find_one({"id": "inv2"}))["status"] == "pending"

    asyncio.run(_run())


def test_operator_payments_pagination_15_and_amount_sorting(monkeypatch):
    import routers.operator as op_router

    invoices = [
        {
            "id": f"inv-{i}",
            "invoice_number": f"INV-{i:03d}",
            "operator_id": "op1",
            "subscriber_id": f"sub-{i}",
            "subscriber_name": f"User {i}",
            "status": "partial" if i % 2 == 0 else "paid",
            "final_amount": float((i + 1) * 100),
            "amount_paid": float((i + 1) * 50) if i % 2 == 0 else float((i + 1) * 100),
            "payments_received": [{"amount": float((i + 1) * 50), "mode": "cash", "date": f"2026-12-01T00:{i:02d}:00+00:00"}] if i % 2 == 0 else [],
            "payment_mode": "cash",
            "paid_at": f"2026-12-01T00:{i:02d}:00+00:00",
            "created_at": f"2026-12-01T00:{i:02d}:00+00:00",
            "deleted_at": None,
        }
        for i in range(20)
    ]
    fake_db = _FakeDB(invoices=invoices)
    monkeypatch.setattr(op_router, "db", fake_db)

    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        res = await op_router.get_received_payments(
            sort_by="amount_paid", sort_order="desc", current_user=user
        )
        assert res["total"] == 20
        assert len(res["payments"]) == 15  # default limit 15
        paid_amounts = [p["amount_paid"] for p in res["payments"]]
        assert paid_amounts == sorted(paid_amounts, reverse=True)
        assert paid_amounts[0] == 2000.0

        res_asc = await op_router.get_received_payments(
            skip=15, limit=15, sort_by="amount", sort_order="asc", current_user=user
        )
        assert len(res_asc["payments"]) == 5
        assert [p["amount"] for p in res_asc["payments"]] == [1600.0, 1700.0, 1800.0, 1900.0, 2000.0]

    asyncio.run(_run())


def test_admin_saas_subscriptions_limit_15_and_amount_sorting(monkeypatch):
    import routers.admin as admin_router

    payments = [
        {
            "id": f"sp-{i}",
            "operator_id": "op1",
            "item_type": "subscription",
            "item_code": "plan1",
            "months": 1,
            "base_amount": float((20 - i) * 100),
            "discount_amount": float(i * 10),
            "gst_amount": float((20 - i) * 18),
            "total_amount": float((20 - i) * 118 - i * 10),
            "status": "completed",
            "created_at": f"2026-12-01T00:{i:02d}:00+00:00",
            "deleted_at": None,
        }
        for i in range(18)
    ]
    fake_db = _FakeDB(
        saas_payments=payments,
        operators=[{"id": "op1", "company_name": "Acme", "owner_name": "Alice", "email": "a@b.com"}],
        saas_plans=[{"id": "plan1", "name": "Pro"}],
    )
    monkeypatch.setattr(admin_router, "db", fake_db)
    admin_user = {"role": "admin", "id": "admin1", "name": "Admin"}

    async def _run():
        res = await admin_router.get_saas_subscriptions(
            sort_by="total_amount", sort_order="asc", current_user=admin_user
        )
        assert res["limit"] == 15
        assert res["total"] == 18
        assert res["total_pages"] == 2
        assert len(res["subscriptions"]) == 15
        totals = [s["total_amount"] for s in res["subscriptions"]]
        assert totals == sorted(totals)

    asyncio.run(_run())


def test_wallet_transactions_limit_15_and_amount_sorting(monkeypatch):
    import routers.wallet as wallet_router

    txs = [
        {
            "id": f"tx-{i}",
            "operator_id": "op1",
            "amount": float((i + 1) * 50),
            "balance_after": float(1000 + i * 50),
            "created_at": f"2026-12-01T00:{i:02d}:00+00:00",
        }
        for i in range(20)
    ]
    fake_db = _FakeDB(wallet_transactions=txs)
    monkeypatch.setattr(wallet_router, "db", fake_db)
    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        res = await wallet_router.get_wallet_transactions(
            sort_by="amount", sort_order="desc", current_user=user
        )
        assert res["total"] == 20
        assert len(res["transactions"]) == 15
        amounts = [t["amount"] for t in res["transactions"]]
        assert amounts == sorted(amounts, reverse=True)
        assert amounts[0] == 1000.0

    asyncio.run(_run())


def test_operator_audit_logs_handles_string_values_and_legacy_docs(monkeypatch):
    import routers.operator as op_router

    fake_db = _FakeDB(
        audit_logs=[
            {
                "id": "log-1",
                "user_id": "admin-1",
                "user_name": "Super Admin",
                "role": "admin",
                "action": "reply",
                "module": "support_tickets",
                "old_value": "ticket-uuid-string",
                "new_value": {"preview": "We are checking"},
                "operator_id": "op1",
                "created_at": "2026-12-03T18:30:00Z",
            },
            {
                "id": "log-2",
                "user_id": "u1",
                "user_name": None,
                "role": None,
                "action": "update",
                "module": "invoice",
                "old_value": None,
                "new_value": "plain-string-new-value",
                "operator_id": "op1",
                "created_at": "2026-12-03T19:00:00+00:00",
            },
        ]
    )
    # Add audit_logs collection to _FakeDB
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_has_addon(op_id, code):
        return code == "audit_log"

    monkeypatch.setattr(op_router, "_has_addon", fake_has_addon)

    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        logs = await op_router.get_operator_audit_logs(limit=500, current_user=user)
        assert len(logs) == 2
        by_id = {l.id: l for l in logs}
        assert by_id["log-1"].old_value == {"value": "ticket-uuid-string"}
        assert by_id["log-2"].new_value == {"value": "plain-string-new-value"}
        assert by_id["log-2"].user_name == "System"

    asyncio.run(_run())


def test_operator_dashboard_pending_value_includes_overdue_and_partial(monkeypatch):
    import routers.operator as op_router
    from services.invoice_helpers import get_invoice_pending_amount

    now = datetime.now(timezone.utc)
    month_iso = now.replace(day=1, hour=10, minute=0, second=0, microsecond=0).isoformat()
    prev_month_iso = (now.replace(day=1, hour=10, minute=0, second=0, microsecond=0) - timedelta(days=5)).isoformat()
    future_due = (now + timedelta(days=10)).isoformat()
    past_due = (now - timedelta(days=3)).isoformat()

    invoices = [
        # This month pending: 500
        {"id": "i1", "operator_id": "op1", "status": "pending", "final_amount": 500.0, "due_date": future_due, "created_at": month_iso, "deleted_at": None},
        # Previous month pending with due date passed -> transitions to overdue in dashboard sync: 300
        {"id": "i2", "operator_id": "op1", "status": "pending", "final_amount": 300.0, "due_date": past_due, "created_at": prev_month_iso, "deleted_at": None},
        # This month already overdue: 450
        {"id": "i3", "operator_id": "op1", "status": "overdue", "final_amount": 450.0, "due_date": past_due, "created_at": month_iso, "deleted_at": None},
        # This month partial: 1000 final, 350 paid -> 650 pending
        {"id": "i4", "operator_id": "op1", "status": "partial", "final_amount": 1000.0, "amount_paid": 350.0, "payments_received": [{"amount": 350.0, "date": month_iso}], "due_date": past_due, "created_at": month_iso, "deleted_at": None},
        # Previous month legacy partial (amount_paid only): 800 final, 200 paid -> 600 pending
        {"id": "i5", "operator_id": "op1", "status": "partial", "final_amount": 800.0, "amount_paid": 200.0, "due_date": past_due, "created_at": prev_month_iso, "deleted_at": None},
        # Excluded statuses
        {"id": "i6", "operator_id": "op1", "status": "paid", "final_amount": 900.0, "paid_at": month_iso, "created_at": month_iso, "deleted_at": None},
        {"id": "i7", "operator_id": "op1", "status": "cancelled", "final_amount": 700.0, "created_at": month_iso, "deleted_at": None},
        {"id": "i8", "operator_id": "op1", "status": "consolidated", "final_amount": 400.0, "created_at": month_iso, "deleted_at": None},
    ]

    assert get_invoice_pending_amount(invoices[3]) == 650.0
    assert get_invoice_pending_amount(invoices[4]) == 600.0
    assert get_invoice_pending_amount(invoices[5]) == 0.0
    assert get_invoice_pending_amount(invoices[7]) == 0.0

    fake_db = _FakeDB(
        invoices=invoices,
        operators=[{"id": "op1", "status": "active", "deleted_at": None}],
    )
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_access_state(_op_id):
        return {"is_read_only": False, "maintenance_mode": False, "maintenance_message": ""}

    monkeypatch.setattr(op_router, "get_operator_access_state", fake_access_state)

    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        stats = await op_router.get_operator_dashboard(current_user=user)
        # All pending + overdue + partial unpaid: 500 + 300 + 450 + 650 + 600 = 2500.0
        assert stats["total_pending_value"] == 2500.0
        # This month pending + overdue + partial unpaid: 500 + 450 + 650 = 1600.0
        assert stats["total_value_pending_this_month"] == 1600.0
        # Collected revenue: 350 + 200 + 900 = 1450.0
        assert stats["total_revenue"] == 1450.0

    asyncio.run(_run())


def test_update_invoice_allows_overdue_and_recalculates_status(monkeypatch):
    import pytest
    from fastapi import HTTPException
    import routers.operator as op_router
    from models import InvoiceUpdate, InvoiceLineItem

    now = datetime.now(timezone.utc)
    past_due = (now - timedelta(days=4)).isoformat()
    future_due = (now + timedelta(days=7)).isoformat()
    start_d = now - timedelta(days=34)
    end_d = now - timedelta(days=4)

    fake_db = _FakeDB(
        invoices=[
            {
                "id": "inv-overdue",
                "invoice_number": "INV-100",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "subscriber_name": "Alice",
                "line_items": [{"plan_id": "p1", "plan_name": "Basic", "is_custom": False, "base_amount": 500.0, "discount": 0.0, "tax_amount": 0.0, "final_amount": 500.0, "service_start_date": start_d.isoformat(), "service_end_date": end_d.isoformat()}],
                "base_amount": 500.0,
                "discount": 0.0,
                "tax_amount": 0.0,
                "final_amount": 500.0,
                "status": "overdue",
                "due_date": past_due,
                "created_at": start_d.isoformat(),
                "deleted_at": None,
            },
            {
                "id": "inv-paid",
                "invoice_number": "INV-101",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "subscriber_name": "Alice",
                "line_items": [],
                "base_amount": 500.0,
                "discount": 0.0,
                "tax_amount": 0.0,
                "final_amount": 500.0,
                "status": "paid",
                "due_date": past_due,
                "created_at": start_d.isoformat(),
                "deleted_at": None,
            },
        ],
        subscribers=[{"id": "sub1", "name": "Alice", "operator_id": "op1", "plans": [], "deleted_at": None}],
    )
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_build_payload(_op_id, data):
        item = data.line_items[0]
        final = item.base_amount - item.discount
        return {
            "subscriber": {"id": data.subscriber_id, "name": "Alice"},
            "line_items": [{
                "plan_id": None,
                "plan_name": item.description,
                "description": item.description,
                "is_custom": True,
                "base_amount": item.base_amount,
                "discount": item.discount,
                "tax_amount": 0.0,
                "final_amount": final,
                "service_start_date": item.service_start_date.isoformat(),
                "service_end_date": item.service_end_date.isoformat(),
            }],
            "base_amount": item.base_amount,
            "discount": item.discount,
            "tax_amount": 0.0,
            "final_amount": final,
            "due_date": data.due_date.isoformat(),
        }

    async def fake_sync(*_args, **_kwargs):
        return None

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "_build_invoice_payload", fake_build_payload)
    monkeypatch.setattr(op_router, "_sync_subscriber_plans_from_invoice", fake_sync)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)

    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        # 1. Editing overdue invoice with past due date keeps status="overdue"
        res_past = await op_router.update_invoice(
            "inv-overdue",
            InvoiceUpdate(
                subscriber_id="sub1",
                line_items=[InvoiceLineItem(is_custom=True, description="Adjusted Plan", base_amount=650.0, discount=50.0, service_start_date=start_d, service_end_date=end_d)],
                due_date=datetime.fromisoformat(past_due),
            ),
            current_user=user,
        )
        assert res_past.status == "overdue"
        assert res_past.final_amount == 600.0

        # 2. Moving due_date into the future transitions edited overdue invoice back to "pending"
        res_future = await op_router.update_invoice(
            "inv-overdue",
            InvoiceUpdate(
                subscriber_id="sub1",
                line_items=[InvoiceLineItem(is_custom=True, description="Extended Plan", base_amount=700.0, discount=0.0, service_start_date=start_d, service_end_date=end_d)],
                due_date=datetime.fromisoformat(future_due),
            ),
            current_user=user,
        )
        assert res_future.status == "pending"
        assert res_future.final_amount == 700.0

        # 3. Paid invoice must still be blocked
        with pytest.raises(HTTPException) as exc:
            await op_router.update_invoice(
                "inv-paid",
                InvoiceUpdate(
                    subscriber_id="sub1",
                    line_items=[InvoiceLineItem(is_custom=True, description="X", base_amount=100.0, discount=0.0, service_start_date=start_d, service_end_date=end_d)],
                    due_date=datetime.fromisoformat(future_due),
                ),
                current_user=user,
            )
        assert exc.value.status_code == 400

    asyncio.run(_run())


def test_manual_cron_triggers_execute_in_background_thread(monkeypatch):
    import threading
    import time
    import routers.admin as admin_router
    import services.cron_service as cron_mod
    from services.background_runner import get_background_run_status

    fake_db = _FakeDB()
    monkeypatch.setattr(admin_router, "db", fake_db)

    observed = {"done": False, "is_main_thread": None}

    async def fake_audit(*_args, **_kwargs):
        return None

    async def fake_wallet_cron(worker_db):
        time.sleep(0.05)
        observed["is_main_thread"] = threading.current_thread() is threading.main_thread()
        observed["done"] = True
        assert worker_db is fake_db
        return {"checked": 3, "reminders_sent": 1, "suspended": 0, "errors": []}

    monkeypatch.setattr(admin_router, "log_audit", fake_audit)
    monkeypatch.setattr(cron_mod, "run_daily_wallet_check", fake_wallet_cron)

    admin_user = {"role": "admin", "id": "admin1", "name": "Admin"}

    async def _run():
        t0 = time.monotonic()
        res = await admin_router.trigger_wallet_check(current_user=admin_user)
        elapsed = time.monotonic() - t0
        assert res["status"] == "started"
        assert res["queued"] is True
        assert res["action"] == "check_wallet"
        assert res["run_id"]
        assert elapsed < 0.04  # Returned immediately without awaiting the cron work

        # Wait briefly for background worker thread to finish
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            st = get_background_run_status(res["run_id"])
            if st and st.get("status") == "completed":
                break
            await asyncio.sleep(0.02)

        final_st = get_background_run_status(res["run_id"])
        assert final_st["status"] == "completed"
        assert observed["done"] is True
        assert observed["is_main_thread"] is False

    asyncio.run(_run())


def test_create_announcement_dispatches_to_background_thread(monkeypatch):
    import threading
    import time
    import routers.operator as op_router
    from models import AnnouncementCreate
    from services.background_runner import get_background_run_status

    fake_db = _FakeDB(
        subscribers=[
            {"id": "s1", "operator_id": "op1", "name": "Sub 1", "whatsapp_number": "919999999901", "status": "active", "deleted_at": None},
            {"id": "s2", "operator_id": "op1", "name": "Sub 2", "whatsapp_number": "919999999902", "status": "active", "deleted_at": None},
        ],
    )
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_false(_op_id):
        return False

    async def fake_addon(_op_id, code):
        return code == "announcement"

    thread_flags = {"is_main_thread": None}
    orig_sender = op_router._send_announcement_notifications

    async def tracked_sender(**kwargs):
        time.sleep(0.05)
        thread_flags["is_main_thread"] = threading.current_thread() is threading.main_thread()
        return await orig_sender(**kwargs)

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_false)
    monkeypatch.setattr(op_router, "_has_addon", fake_addon)
    monkeypatch.setattr(op_router, "_send_announcement_notifications", tracked_sender)

    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        t0 = time.monotonic()
        res = await op_router.create_announcement(
            AnnouncementCreate(
                title="Maintenance Notice",
                message="Scheduled upgrade tonight at 11 PM.",
                send_whatsapp=True,
                send_email=False,
                send_to_all=True,
            ),
            current_user=user,
        )
        elapsed = time.monotonic() - t0
        assert res["status"] == "started"
        assert res["recipients"] == 2
        assert res["run_id"]
        assert elapsed < 0.04

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            st = get_background_run_status(res["run_id"])
            if st and st.get("status") == "completed":
                break
            await asyncio.sleep(0.02)

        assert get_background_run_status(res["run_id"])["status"] == "completed"
        assert thread_flags["is_main_thread"] is False
        assert len(fake_db.announcements.docs) == 1
        assert len(fake_db.notification_queue.docs) == 2

    asyncio.run(_run())


def test_backup_create_and_purge_execute_in_background_thread(monkeypatch):
    import threading
    import time
    import routers.backup as backup_router
    from services.background_runner import get_background_run_status

    fake_db = _FakeDB()
    monkeypatch.setattr(backup_router, "db", fake_db)

    observed = {"backup_main": None, "purge_main": None}

    async def fake_do_backup(backup_type="manual", target_db=None):
        time.sleep(0.05)
        observed["backup_main"] = threading.current_thread() is threading.main_thread()
        return {"id": "b1", "filename": "b1.json.gz", "type": backup_type}

    async def fake_purge(max_age_days=30, target_db=None):
        time.sleep(0.05)
        observed["purge_main"] = threading.current_thread() is threading.main_thread()
        return {"purged_count": 2, "files_removed": 2}

    monkeypatch.setattr(backup_router, "_do_backup", fake_do_backup)
    monkeypatch.setattr(backup_router, "_purge_old_backups", fake_purge)

    admin_user = {"role": "admin", "id": "admin1", "name": "Admin"}

    async def _run():
        t0 = time.monotonic()
        res = await backup_router.create_backup(current_user=admin_user)
        assert time.monotonic() - t0 < 0.04
        assert res["status"] == "started"
        assert res["queued"] is True

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            st = get_background_run_status(res["run_id"])
            if st and st.get("status") == "completed":
                break
            await asyncio.sleep(0.02)
        assert get_background_run_status(res["run_id"])["status"] == "completed"
        assert observed["backup_main"] is False

        res_purge = await backup_router.purge_old_backups(retention_days=30, current_user=admin_user)
        assert res_purge["status"] == "started"
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            st = get_background_run_status(res_purge["run_id"])
            if st and st.get("status") == "completed":
                break
            await asyncio.sleep(0.02)
        assert get_background_run_status(res_purge["run_id"])["status"] == "completed"
        assert observed["purge_main"] is False

    asyncio.run(_run())


def test_pdf_renders_off_main_thread_and_mark_paid_wa_runs_in_background(monkeypatch):
    import threading
    import time
    import routers.operator as op_router
    import services.pdf_service as pdf_mod
    import services.whatsapp_service as wa_mod
    from models import InvoiceStatusUpdate

    now = datetime.now(timezone.utc)
    fake_db = _FakeDB(
        invoices=[
            {
                "id": "inv-1",
                "invoice_number": "INV-001",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "subscriber_name": "Alice",
                "plan_id": "p1",
                "line_items": [],
                "final_amount": 500.0,
                "status": "pending",
                "due_date": now.isoformat(),
                "created_at": now.isoformat(),
                "deleted_at": None,
            }
        ],
        operators=[{"id": "op1", "company_name": "Acme", "deleted_at": None}],
        subscribers=[{"id": "sub1", "name": "Alice", "whatsapp_number": "919999999999", "deleted_at": None}],
        global_settings=[{"type": "whatsapp_template_settings", "payment_confirmation_template": "payment_confirmation"}],
    )
    fake_db.operator_plans = _FakeColl([{"id": "p1", "name": "Basic"}])
    fake_db.invoice_settings = _FakeColl([])
    fake_db.payment_gateways = _FakeColl([])
    fake_db.whatsapp_templates = _FakeColl([])

    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_false(_op_id):
        return False

    async def fake_audit(*_args, **_kwargs):
        return None

    async def fake_public_url(_inv):
        return "https://example.com/invoice/INV-001"

    observed = {"pdf_main": None, "wa_main": None, "wa_done": False}

    class FakePDFService:
        def generate_invoice_pdf(self, **_kwargs):
            observed["pdf_main"] = threading.current_thread() is threading.main_thread()
            return b"%PDF-1.4\n"

    class FakeWAService:
        async def send_payment_confirmation(self, **_kwargs):
            time.sleep(0.05)
            observed["wa_main"] = threading.current_thread() is threading.main_thread()
            observed["wa_done"] = True
            return {"messages": [{"id": "wamid.1"}], "contacts": [{"wa_id": "919999999999"}]}

    async def fake_get_wa():
        return FakeWAService()

    async def fake_log_wa(*_args, **_kwargs):
        return None

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_false)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)
    monkeypatch.setattr(pdf_mod, "InvoicePDFService", FakePDFService)
    monkeypatch.setattr(wa_mod, "get_whatsapp_service_async", fake_get_wa)
    monkeypatch.setattr(wa_mod, "log_whatsapp_message", fake_log_wa)
    monkeypatch.setattr("services.invoice_view_service.build_public_invoice_url_from_env", fake_public_url)

    user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        pdf_resp = await op_router.get_invoice_pdf("inv-1", current_user=user)
        assert pdf_resp.body == b"%PDF-1.4\n"
        assert observed["pdf_main"] is False  # Rendered off the main event loop thread

        t0 = time.monotonic()
        res = await op_router.update_invoice_status(
            "inv-1",
            InvoiceStatusUpdate(status="paid", payment_mode="cash"),
            current_user=user,
        )
        assert time.monotonic() - t0 < 0.04  # Returned immediately without waiting on WhatsApp API
        assert res["message"] == "Invoice marked as paid"

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not observed["wa_done"]:
            await asyncio.sleep(0.02)
        assert observed["wa_done"] is True
        assert observed["wa_main"] is False

    asyncio.run(_run())


def test_operator_and_admin_audit_logs_filters(monkeypatch):
    import routers.operator as op_router
    import routers.admin as admin_router

    logs_seed = [
        {
            "id": "a1",
            "user_id": "u1",
            "user_name": "Alice Operator",
            "role": "operator",
            "action": "create",
            "module": "invoices",
            "old_value": None,
            "new_value": {"invoice_number": "INV-01"},
            "ip_address": "10.0.0.1",
            "operator_id": "op1",
            "created_at": "2026-12-01T10:00:00+00:00",
        },
        {
            "id": "a2",
            "user_id": "u2",
            "user_name": "Bob Staff",
            "role": "staff",
            "action": "status_change",
            "module": "invoice",
            "old_value": {"status": "pending"},
            "new_value": {"status": "paid"},
            "ip_address": "10.0.0.2",
            "operator_id": "op1",
            "created_at": "2026-12-03T15:30:00+00:00",
        },
        {
            "id": "a3",
            "user_id": "adm1",
            "user_name": "Super Admin",
            "role": "admin",
            "action": "reply",
            "module": "support_tickets",
            "old_value": {"ticket_id": "t1"},
            "new_value": {"preview": "Resolved"},
            "ip_address": "10.0.0.3",
            "operator_id": "op1",
            "created_at": "2026-12-04T23:59:59+00:00",
        },
    ]

    fake_db = _FakeDB(audit_logs=logs_seed)
    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(admin_router, "db", fake_db)

    async def fake_has_addon(_op_id, code):
        return code == "audit_log"

    monkeypatch.setattr(op_router, "_has_addon", fake_has_addon)

    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}
    admin_user = {"role": "admin", "id": "adm1", "name": "Super Admin"}

    async def _run():
        # Filter by action + module
        op_filtered = await op_router.get_operator_audit_logs(
            action="status_change", module="invoice", current_user=op_user
        )
        assert [l.id for l in op_filtered] == ["a2"]

        # Filter by role + date_from + date_to inclusive of end-of-day
        op_date = await op_router.get_operator_audit_logs(
            role="admin", date_from="2026-12-04", date_to="2026-12-04", current_user=op_user
        )
        assert [l.id for l in op_date] == ["a3"]

        # Filter by search + module combined in admin endpoint
        adm_res = await admin_router.get_all_audit_logs(
            search="Bob", module="invoice", current_user=admin_user
        )
        assert adm_res["total"] == 1
        assert [l["id"] for l in adm_res["logs"]] == ["a2"]

        # Admin date_to inclusive of 23:59:59
        adm_end = await admin_router.get_all_audit_logs(
            date_from="2026-12-04", date_to="2026-12-04", current_user=admin_user
        )
        assert [l["id"] for l in adm_end["logs"]] == ["a3"]

    asyncio.run(_run())


def test_subscriber_discount_scoped_by_tenure_in_sync_and_cron(monkeypatch):
    from services.invoice_helpers import get_applicable_plan_discount, sync_subscriber_plans_from_invoice
    import utils as utils_mod

    # 1. Direct helper checks
    p_yearly = {"plan_id": "p1", "selected_validity": "yearly", "discount": 500.0, "discount_validity": "yearly"}
    assert get_applicable_plan_discount(p_yearly, "yearly", 6000.0, "monthly") == 500.0
    assert get_applicable_plan_discount(p_yearly, "monthly", 500.0, "monthly") == 0.0
    assert get_applicable_plan_discount(p_yearly, "quarterly", 1500.0, "monthly") == 0.0

    # Clamp discount to base_amount if discount exceeds plan price on matching tenure
    p_capped = {"plan_id": "p1", "selected_validity": "monthly", "discount": 800.0, "discount_validity": "monthly"}
    assert get_applicable_plan_discount(p_capped, "monthly", 500.0, "monthly") == 500.0

    # 2. Legacy subscriber without discount_validity gets a manual monthly invoice -> preserves discount_validity="yearly"
    fake_db = _FakeDB(
        operators=[{"id": "op1", "company_name": "Acme", "charge_gst": False, "deleted_at": None}],
        operator_plans=[{"id": "p1", "name": "Broadband 500", "price": 500.0, "validity": "monthly", "tax_percentage": 0, "tax_type": "none", "deleted_at": None}],
        subscribers=[{
            "id": "sub1",
            "operator_id": "op1",
            "name": "User A",
            "whatsapp_number": "919999999999",
            "plans": [{
                "plan_id": "p1",
                "plan_name": "Broadband 500",
                "selected_validity": "yearly",
                "plan_start_date": "2025-12-01",
                "plan_expiry_date": "2026-11-30",
                "discount": 500.0,
                "status": "active",
            }],
            "deleted_at": None,
        }],
        invoices=[{"id": "inv-manual-m", "operator_id": "op1", "line_items": [], "plan_sync_snapshot": {}}],
        operator_wallets=[{"operator_id": "op1", "balance": 1000.0}],
    )

    counter = {"n": 1}

    async def fake_inv_num(_db):
        counter["n"] += 1
        return f"INV-AUTO-{counter['n']}"

    monkeypatch.setattr(utils_mod, "generate_invoice_number_atomic", fake_inv_num)

    async def _run():
        # Manual monthly invoice updates selected_validity to "monthly", must retain discount_validity="yearly"
        await sync_subscriber_plans_from_invoice(
            fake_db,
            "sub1",
            [{
                "plan_id": "p1",
                "plan_name": "Broadband 500",
                "is_custom": False,
                "selected_validity": "monthly",
                "service_start_date": "2026-12-01T00:00:00+00:00",
                "service_end_date": "2026-12-31T00:00:00+00:00",
            }],
            force=True,
            invoice_id="inv-manual-m",
        )
        updated_sub = await fake_db.subscribers.find_one({"id": "sub1"})
        sp = updated_sub["plans"][0]
        assert sp["selected_validity"] == "monthly"
        assert sp["discount"] == 500.0
        assert sp["discount_validity"] == "yearly"

        # Auto-invoice generation for monthly must NOT apply Rs 500 yearly discount
        svc = CronJobService(fake_db)
        inv_monthly = await svc._create_auto_invoice(
            {"id": "op1", "company_name": "Acme", "charge_gst": False},
            updated_sub,
            [sp],
        )
        assert inv_monthly is not None
        assert inv_monthly["base_amount"] == 500.0
        assert inv_monthly["discount"] == 0.0
        assert inv_monthly["final_amount"] == 500.0

        # Mark monthly invoice paid so previous-pending carry-forward isn't added onto the next check
        await fake_db.invoices.update_one({"id": inv_monthly["id"]}, {"$set": {"status": "paid"}})

        # Auto-invoice generation when billed on yearly MUST still apply Rs 500 discount
        sp_yearly = {**sp, "selected_validity": "yearly"}
        inv_yearly = await svc._create_auto_invoice(
            {"id": "op1", "company_name": "Acme", "charge_gst": False},
            updated_sub,
            [sp_yearly],
        )
        assert inv_yearly is not None
        assert inv_yearly["base_amount"] == 6000.0
        assert inv_yearly["discount"] == 500.0
        assert inv_yearly["final_amount"] == 5500.0

    asyncio.run(_run())


def test_whatsapp_template_settings_persists_partial_payment_template(monkeypatch):
    import routers.admin as admin_router
    from models import WhatsAppTemplateSettings

    fake_db = _FakeDB()
    monkeypatch.setattr(admin_router, "db", fake_db)

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(admin_router, "log_audit", fake_audit)
    admin_user = {"role": "admin", "id": "adm1", "name": "Admin"}

    async def _run():
        # Empty settings includes partial_payment_template default
        initial = await admin_router.get_whatsapp_template_settings(current_user=admin_user)
        assert initial["partial_payment_template"] == ""

        # Saving partial_payment_template persists and returns on GET
        await admin_router.update_whatsapp_template_settings(
            WhatsAppTemplateSettings(
                invoice_template="inv_tpl",
                partial_payment_template="partial_payment_v1",
            ),
            current_user=admin_user,
        )
        loaded = await admin_router.get_whatsapp_template_settings(current_user=admin_user)
        assert loaded["invoice_template"] == "inv_tpl"
        assert loaded["partial_payment_template"] == "partial_payment_v1"

    asyncio.run(_run())


def test_cleanup_old_whatsapp_logs_deletes_older_than_3_months():
    from services.cron_service import cleanup_old_whatsapp_logs

    ref_now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    # 3 months before 2026-12-10 is 2026-09-10T12:00:00+00:00
    logs = [
        {"id": "old-1", "created_at": "2026-08-01T10:00:00+00:00", "status": "sent"},
        {"id": "old-2", "created_at": "2026-09-10T11:59:59+00:00", "status": "failed"},
        {"id": "keep-1", "created_at": "2026-09-10T12:00:00+00:00", "status": "sent"},
        {"id": "keep-2", "created_at": "2026-12-09T09:00:00+00:00", "status": "sent"},
    ]
    fake_db = _FakeDB(
        whatsapp_message_logs=logs,
        global_settings=[{"type": "whatsapp_stats_cache", "scope": "admin", "stats": {"total": 4}}],
    )

    async def _run():
        res = await cleanup_old_whatsapp_logs(fake_db, months=3, now_utc=ref_now)
        assert res["deleted_count"] == 2
        assert res["retention_months"] == 3
        remaining_ids = [d["id"] for d in fake_db.whatsapp_message_logs.docs]
        assert remaining_ids == ["keep-1", "keep-2"]
        # Stats cache should be invalidated when logs were deleted
        assert len(fake_db.global_settings.docs) == 0

    asyncio.run(_run())


def test_whatsapp_stats_background_only_vs_manual_refresh(monkeypatch):
    import time
    import routers.operator as op_router

    now = datetime.now(timezone.utc)
    fake_db = _FakeDB(
        whatsapp_message_logs=[
            {
                "id": "w1",
                "operator_id": "op1",
                "template_category": "reminder",
                "trigger": "cron",
                "status": "sent",
                "created_at": now.isoformat(),
            }
        ]
    )
    monkeypatch.setattr(op_router, "db", fake_db)
    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        # Initial load populates cache
        initial = await op_router.get_operator_whatsapp_stats(refresh=False, background_only=False, current_user=op_user)
        assert initial["total"] == 1
        assert initial["retention_months"] == 3

        # Add a second log; background_only triggers daemon thread and returns status immediately
        await fake_db.whatsapp_message_logs.insert_one({
            "id": "w2",
            "operator_id": "op1",
            "template_category": "announcement",
            "trigger": "manual",
            "status": "failed",
            "created_at": now.isoformat(),
        })
        bg = await op_router.get_operator_whatsapp_stats(refresh=False, background_only=True, current_user=op_user)
        assert bg["status"] == "refreshing_in_background"
        assert bg["background"] is True

        # Wait briefly for background worker thread to finish caching updated total=2
        for _ in range(40):
            cached = await fake_db.global_settings.find_one({"type": "whatsapp_stats_cache", "scope": "operator:op1"})
            if cached and cached.get("stats", {}).get("total") == 2:
                break
            time.sleep(0.05)

        # Manual refresh=True returns latest values
        refreshed = await op_router.get_operator_whatsapp_stats(refresh=True, background_only=False, current_user=op_user)
        assert refreshed["total"] == 2
        assert refreshed["sent"] == 1
        assert refreshed["failed"] == 1
        assert refreshed["by_category"]["reminder"] == 1
        assert refreshed["by_category"]["announcement"] == 1

    asyncio.run(_run())


def test_remind_all_preview_and_background_execution_deducts_wallet(monkeypatch):
    import time
    import pytest
    from fastapi import HTTPException
    from starlette.requests import Request
    import routers.operator as op_router
    import routers.wallet as wallet_router
    from services.whatsapp_service import WhatsAppService

    now = datetime.now(timezone.utc)
    future_due = (now + timedelta(days=5)).isoformat()
    past_due = (now - timedelta(days=5)).isoformat()

    fake_db = _FakeDB(
        operators=[{"id": "op1", "status": "active", "active_addons": ["whatsapp_notifications"], "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 100.0, "created_at": now.isoformat(), "updated_at": now.isoformat()}],
        subscribers=[
            {"id": "s1", "name": "Alice", "whatsapp_number": "919876543210", "deleted_at": None},
            {"id": "s2", "name": "Bob", "whatsapp_number": "919876543211", "deleted_at": None},
            {"id": "s3", "name": "NoPhone", "whatsapp_number": "", "deleted_at": None},
        ],
        invoices=[
            {"id": "inv-pend", "invoice_number": "INV-1", "operator_id": "op1", "subscriber_id": "s1", "status": "pending", "due_date": future_due, "final_amount": 500.0, "amount_paid": 0.0, "deleted_at": None},
            {"id": "inv-part", "invoice_number": "INV-2", "operator_id": "op1", "subscriber_id": "s2", "status": "partial", "due_date": future_due, "final_amount": 600.0, "amount_paid": 200.0, "deleted_at": None},
            {"id": "inv-over", "invoice_number": "INV-3", "operator_id": "op1", "subscriber_id": "s1", "status": "overdue", "due_date": past_due, "final_amount": 700.0, "amount_paid": 0.0, "deleted_at": None},
            {"id": "inv-paid", "invoice_number": "INV-4", "operator_id": "op1", "subscriber_id": "s2", "status": "paid", "due_date": past_due, "final_amount": 300.0, "amount_paid": 300.0, "deleted_at": None},
            {"id": "inv-nophone", "invoice_number": "INV-5", "operator_id": "op1", "subscriber_id": "s3", "status": "pending", "due_date": future_due, "final_amount": 400.0, "amount_paid": 0.0, "deleted_at": None},
        ],
    )
    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(wallet_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_wa_cfg():
        return {"phone_number_id": "pn-1", "access_token": "tok-1"}

    async def fake_tpl_cfg():
        return {"reminder_template": "", "payment_due_reminder_template": ""}

    async def fake_audit(*_args, **_kwargs):
        return None

    sent_phones = []

    async def fake_send_payment_reminder(self, *, recipient_phone, invoice_number, **_kwargs):
        sent_phones.append((recipient_phone, invoice_number))
        return {"messages": [{"id": f"wamid-{invoice_number}"}], "contacts": [{"wa_id": recipient_phone}]}

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "_get_platform_whatsapp_config", fake_wa_cfg)
    monkeypatch.setattr(op_router, "_get_whatsapp_template_settings", fake_tpl_cfg)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)
    monkeypatch.setattr(WhatsAppService, "send_payment_reminder", fake_send_payment_reminder)

    dummy_request = Request({"type": "http", "headers": [(b"host", b"example.com")], "scheme": "https", "method": "POST", "path": "/"})
    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        preview = await op_router.preview_remind_all_invoices(current_user=op_user)
        assert preview["eligible_count"] == 3
        assert preview["skipped_no_phone"] == 1
        assert preview["status_counts"] == {"pending": 1, "partial": 1, "overdue": 1}
        assert preview["per_message_cost"] == 0.5
        assert preview["total_cost"] == 1.5
        assert preview["wallet_balance"] == 100.0
        assert preview["balance_after"] == 98.5
        assert preview["sufficient_balance"] is True

        # Low wallet balance blocks launch with HTTP 402
        await fake_db.operator_wallets.update_one({"operator_id": "op1"}, {"$set": {"balance": 1.0}})
        with pytest.raises(HTTPException) as exc:
            await op_router.remind_all_invoices(dummy_request, current_user=op_user)
        assert exc.value.status_code == 402

        # Restore sufficient balance and dispatch background remind-all
        await fake_db.operator_wallets.update_one({"operator_id": "op1"}, {"$set": {"balance": 100.0}})
        started = await op_router.remind_all_invoices(dummy_request, current_user=op_user)
        assert started["status"] == "started"
        assert started["eligible_count"] == 3
        assert started["estimated_cost"] == 1.5

        for _ in range(50):
            if len(fake_db.whatsapp_message_logs.docs) == 3:
                break
            time.sleep(0.05)

        assert len(sent_phones) == 3
        assert {inv_no for _, inv_no in sent_phones} == {"INV-1", "INV-2", "INV-3"}
        assert all(log["trigger"] == "remind_all" for log in fake_db.whatsapp_message_logs.docs)

        wallet_after = await fake_db.operator_wallets.find_one({"operator_id": "op1"})
        assert wallet_after["balance"] == 98.5
        assert len(fake_db.wallet_transactions.docs) == 3

    asyncio.run(_run())


def test_remind_all_status_filtering_and_partial_selection(monkeypatch):
    import time
    import pytest
    from fastapi import HTTPException
    from starlette.requests import Request
    import routers.operator as op_router
    import routers.wallet as wallet_router
    from services.whatsapp_service import WhatsAppService

    now = datetime.now(timezone.utc)
    future_due = (now + timedelta(days=5)).isoformat()
    past_due = (now - timedelta(days=5)).isoformat()

    fake_db = _FakeDB(
        operators=[{"id": "op1", "status": "active", "active_addons": ["whatsapp_notifications"], "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 50.0, "created_at": now.isoformat(), "updated_at": now.isoformat()}],
        subscribers=[
            {"id": "s1", "name": "Alice", "whatsapp_number": "919876543210", "deleted_at": None},
            {"id": "s2", "name": "Bob", "whatsapp_number": "919876543211", "deleted_at": None},
            {"id": "s3", "name": "NoPhone", "whatsapp_number": "", "deleted_at": None},
        ],
        invoices=[
            {"id": "inv-pend", "invoice_number": "INV-P", "operator_id": "op1", "subscriber_id": "s1", "status": "pending", "due_date": future_due, "final_amount": 500.0, "amount_paid": 0.0, "deleted_at": None},
            {"id": "inv-part", "invoice_number": "INV-PT", "operator_id": "op1", "subscriber_id": "s2", "status": "partial", "due_date": future_due, "final_amount": 600.0, "amount_paid": 200.0, "deleted_at": None},
            {"id": "inv-over", "invoice_number": "INV-O", "operator_id": "op1", "subscriber_id": "s1", "status": "overdue", "due_date": past_due, "final_amount": 700.0, "amount_paid": 0.0, "deleted_at": None},
            {"id": "inv-over-nophone", "invoice_number": "INV-ONP", "operator_id": "op1", "subscriber_id": "s3", "status": "overdue", "due_date": past_due, "final_amount": 400.0, "amount_paid": 0.0, "deleted_at": None},
        ],
    )
    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(wallet_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_wa_cfg():
        return {"phone_number_id": "pn-1", "access_token": "tok-1"}

    async def fake_tpl_cfg():
        return {"reminder_template": "", "payment_due_reminder_template": ""}

    async def fake_audit(*_args, **_kwargs):
        return None

    sent_invoices = []

    async def fake_send_payment_reminder(self, *, recipient_phone, invoice_number, **_kwargs):
        sent_invoices.append(invoice_number)
        return {"messages": [{"id": f"wamid-{invoice_number}"}], "contacts": [{"wa_id": recipient_phone}]}

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "_get_platform_whatsapp_config", fake_wa_cfg)
    monkeypatch.setattr(op_router, "_get_whatsapp_template_settings", fake_tpl_cfg)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)
    monkeypatch.setattr(WhatsAppService, "send_payment_reminder", fake_send_payment_reminder)

    dummy_request = Request({"type": "http", "headers": [(b"host", b"example.com")], "scheme": "https", "method": "POST", "path": "/"})
    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        preview = await op_router.preview_remind_all_invoices(statuses="partial,overdue", current_user=op_user)
        assert preview["selected_statuses"] == ["partial", "overdue"]
        assert preview["eligible_count"] == 2
        assert preview["skipped_no_phone"] == 1
        assert preview["skipped_by_status"] == {"pending": 0, "partial": 0, "overdue": 1}
        assert preview["total_cost"] == 1.0

        # Empty statuses fails validation
        with pytest.raises(HTTPException) as exc:
            await op_router.remind_all_invoices(
                dummy_request,
                payload=op_router.RemindAllRequest(statuses=[]),
                current_user=op_user,
            )
        assert exc.value.status_code == 400

        # Trigger only overdue + partial (excludes INV-P pending invoice)
        started = await op_router.remind_all_invoices(
            dummy_request,
            payload=op_router.RemindAllRequest(statuses=["overdue", "partial"]),
            current_user=op_user,
        )
        assert started["eligible_count"] == 2
        assert started["estimated_cost"] == 1.0
        assert started["selected_statuses"] == ["overdue", "partial"]

        for _ in range(50):
            if len(sent_invoices) == 2:
                break
            time.sleep(0.05)

        assert set(sent_invoices) == {"INV-PT", "INV-O"}
        wallet_after = await fake_db.operator_wallets.find_one({"operator_id": "op1"})
        assert wallet_after["balance"] == 49.0

    asyncio.run(_run())


def test_cleanup_old_audit_logs_deletes_older_than_3_months():
    from services.cron_service import cleanup_old_audit_logs

    ref_now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    logs = [
        {"id": "a-old-1", "action": "login", "created_at": "2026-07-15T10:00:00+00:00"},
        {"id": "a-old-2", "action": "update", "created_at": "2026-09-10T11:59:59+00:00"},
        {"id": "a-keep-1", "action": "create", "created_at": "2026-09-10T12:00:00+00:00"},
        {"id": "a-keep-2", "action": "payment", "created_at": "2026-12-10T09:00:00+00:00"},
    ]
    fake_db = _FakeDB(audit_logs=logs)

    async def _run():
        res = await cleanup_old_audit_logs(fake_db, months=3, now_utc=ref_now)
        assert res["deleted_count"] == 2
        assert res["retention_months"] == 3
        assert [d["id"] for d in fake_db.audit_logs.docs] == ["a-keep-1", "a-keep-2"]

    asyncio.run(_run())


def test_cashfree_gateway_wallet_topup_public_invoice_link_and_webhook(monkeypatch):
    import base64
    import hashlib
    import hmac
    import json
    from starlette.requests import Request
    import routers.operator as op_router
    import routers.wallet as wallet_router
    import routers.public as public_router
    import routers.webhooks as webhooks_router
    from services.cashfree_service import CashfreeService
    from services.payment_gateway_service import get_platform_payment_gateway

    now = datetime.now(timezone.utc)
    # 1. Environment resolution & webhook HMAC verification
    assert CashfreeService._resolve_environment(None, "cfsk_ma_test_secret") == "sandbox"
    assert CashfreeService._resolve_environment(None, "cfsk_ma_prod_secret") == "production"

    raw_payload = json.dumps({
        "type": "PAYMENT_SUCCESS_WEBHOOK",
        "data": {
            "order": {"order_id": "CF_ORD_WH_1", "order_tags": {"invoice_id": "inv-wh"}},
            "payment": {"cf_payment_id": "cf_pay_wh_99", "payment_status": "SUCCESS"},
        },
    }).encode("utf-8")
    ts = "1733900000"
    wh_secret = "cf_wh_secret_123"
    valid_sig = base64.b64encode(
        hmac.new(wh_secret.encode("utf-8"), ts.encode("utf-8") + raw_payload, hashlib.sha256).digest()
    ).decode("utf-8")
    assert CashfreeService.verify_webhook_signature(raw_payload, ts, valid_sig, wh_secret) is True
    assert CashfreeService.verify_webhook_signature(raw_payload, ts, "bad-sig", wh_secret) is False

    fake_db = _FakeDB(
        global_settings=[{"type": "platform", "active_payment_gateway": "cashfree", "gst_enabled_on_wallet_topup": False, "platform_name": "E-Bill"}],
        payment_gateways=[
            {"id": "pg-plat", "gateway_type": "cashfree", "api_key": "cf_app_plat", "api_secret": "cfsk_ma_test_plat", "is_platform_gateway": True, "is_active": True},
            {"id": "pg-op", "gateway_type": "cashfree", "api_key": "cf_app_op", "api_secret": "cfsk_ma_test_op", "webhook_secret": wh_secret, "operator_id": "op1", "is_platform_gateway": False, "is_active": True},
        ],
        operators=[{"id": "op1", "company_name": "FiberNet", "owner_name": "Op", "email": "op@example.com", "phone": "9876543210", "active_addons": ["payment_gateway"], "status": "active", "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 100.0, "created_at": now.isoformat(), "updated_at": now.isoformat()}],
        subscribers=[{"id": "sub1", "name": "Alice", "whatsapp_number": "919876543210", "email": "alice@example.com", "operator_id": "op1", "deleted_at": None}],
        invoices=[
            {"id": "inv-pub", "invoice_number": "INV-CF-1", "operator_id": "op1", "subscriber_id": "sub1", "final_amount": 500.0, "status": "pending", "due_date": (now + timedelta(days=5)).isoformat(), "created_at": now.isoformat(), "deleted_at": None},
            {"id": "inv-wh", "invoice_number": "INV-CF-WH", "operator_id": "op1", "subscriber_id": "sub1", "final_amount": 350.0, "cashfree_order_id": "CF_ORD_WH_1", "status": "pending", "due_date": (now + timedelta(days=5)).isoformat(), "created_at": now.isoformat(), "deleted_at": None},
        ],
    )
    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(wallet_router, "db", fake_db)
    monkeypatch.setattr(public_router, "db", fake_db)
    monkeypatch.setattr(webhooks_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_view_context(ref):
        inv = await fake_db.invoices.find_one({"id": ref})
        sub = await fake_db.subscribers.find_one({"id": inv["subscriber_id"]})
        op = await fake_db.operators.find_one({"id": inv["operator_id"]})
        return {"invoice": inv, "operator": op, "subscriber": sub, "plan": None, "invoice_settings": {}}

    async def fake_create_order(self, *, order_id, amount, **_kwargs):
        return {"id": order_id, "order_id": order_id, "cf_order_id": "123456", "payment_session_id": f"sess_{order_id}", "environment": self.environment}

    async def fake_verify_order_paid(self, order_id):
        return True, {"cf_payment_id": f"cfpay_{order_id}", "payment_status": "SUCCESS"}

    async def fake_create_link(self, *, link_id, amount, **_kwargs):
        return {"id": link_id, "link_id": link_id, "short_url": f"https://payments-test.cashfree.com/links/{link_id}", "link_url": f"https://payments-test.cashfree.com/links/{link_id}"}

    monkeypatch.setattr(wallet_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(public_router, "get_invoice_view_context", fake_view_context)
    monkeypatch.setattr(CashfreeService, "create_order", fake_create_order)
    monkeypatch.setattr(CashfreeService, "verify_order_paid", fake_verify_order_paid)
    monkeypatch.setattr(CashfreeService, "create_payment_link", fake_create_link)

    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        plat = await get_platform_payment_gateway(fake_db)
        assert plat["gateway_type"] == "cashfree"

        # 2. Wallet topup create + verify with Cashfree
        topup_ord = await wallet_router.create_topup_order(amount=200.0, current_user=op_user)
        assert topup_ord["gateway_type"] == "cashfree"
        assert topup_ord["cashfree_environment"] == "sandbox"
        assert topup_ord["payment_session_id"].startswith("sess_WALLET_")
        verify_res = await wallet_router.verify_topup_payment(
            cashfree_order_id=topup_ord["cashfree_order_id"],
            gateway_type="cashfree",
            current_user=op_user,
        )
        assert verify_res["status"] == "success"
        assert verify_res["new_balance"] == 300.0

        # 3. Public invoice order create + verify with Cashfree
        pub_info = await public_router.get_public_invoice("inv-pub")
        assert pub_info["payment"]["enabled"] is True
        assert pub_info["payment"]["gateway_type"] == "cashfree"
        pub_ord = await public_router.create_public_payment_order("inv-pub")
        assert pub_ord["gateway_type"] == "cashfree"
        pub_ver = await public_router.verify_public_payment(
            "inv-pub",
            cashfree_order_id=pub_ord["cashfree_order_id"],
            gateway_type="cashfree",
        )
        assert pub_ver["status"] == "paid"
        updated_pub_inv = await fake_db.invoices.find_one({"id": "inv-pub"})
        assert updated_pub_inv["status"] == "paid"
        assert updated_pub_inv["payment_gateway"] == "cashfree"

        # 4. Operator payment link creation with Cashfree
        link_res = await op_router.create_payment_link("inv-wh", current_user=op_user)
        assert "cashfree.com" in link_res.payment_link
        assert link_res.qr_code

        # 5. Cashfree webhook marks matching invoice as paid when signature valid
        async def _recv():
            return {"type": "http.request", "body": raw_payload, "more_body": False}

        wh_req = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/webhooks/cashfree",
                "headers": [
                    (b"x-webhook-signature", valid_sig.encode("utf-8")),
                    (b"x-webhook-timestamp", ts.encode("utf-8")),
                ],
            },
            receive=_recv,
        )
        wh_res = await webhooks_router.cashfree_webhook(wh_req)
        assert wh_res == {"status": "ok"}
        updated_wh_inv = await fake_db.invoices.find_one({"id": "inv-wh"})
        assert updated_wh_inv["status"] == "paid"
        assert updated_wh_inv["payment_id"] == "cf_pay_wh_99"

    asyncio.run(_run())


def test_subscriber_optional_hardware_ids_default_null_and_crud(monkeypatch):
    import routers.operator as op_router
    from models import SubscriberCreate, SubscriberPlan

    fake_db = _FakeDB(
        operator_plans=[{"id": "p1", "name": "Combo Plan", "validity": "monthly", "operator_id": "op1", "deleted_at": None}],
    )
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    counter = {"n": 0}

    async def fake_sub_id(_db):
        counter["n"] += 1
        return f"SUB-{counter['n']}"

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "generate_subscriber_id", fake_sub_id)
    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    # Empty strings / omitted fields become None
    model_blank = SubscriberCreate(
        name="User Blank",
        whatsapp_number="9876543210",
        cable_hardware_id="   ",
        internet_hardware_id="",
        plans=[SubscriberPlan(plan_id="p1", selected_validity="monthly")],
    )
    assert model_blank.cable_hardware_id is None
    assert model_blank.internet_hardware_id is None

    async def _run():
        # Create without hardware IDs -> null stored
        res_null = await op_router.create_subscriber(
            SubscriberCreate(
                name="Alice",
                whatsapp_number="9876543210",
                plans=[SubscriberPlan(plan_id="p1", selected_validity="monthly")],
            ),
            current_user=op_user,
        )
        assert res_null.cable_hardware_id is None
        assert res_null.internet_hardware_id is None
        stored_null = await fake_db.subscribers.find_one({"id": res_null.id})
        assert stored_null["cable_hardware_id"] is None
        assert stored_null["internet_hardware_id"] is None

        # Update with optional hardware IDs
        res_set = await op_router.update_subscriber(
            res_null.id,
            SubscriberCreate(
                name="Alice",
                whatsapp_number="9876543210",
                cable_hardware_id="STB-8844",
                internet_hardware_id="ONT-9922",
                plans=[SubscriberPlan(plan_id="p1", selected_validity="monthly")],
            ),
            current_user=op_user,
        )
        assert res_set.cable_hardware_id == "STB-8844"
        assert res_set.internet_hardware_id == "ONT-9922"

        # Clear internet_hardware_id back to None while keeping cable_hardware_id
        res_cleared = await op_router.update_subscriber(
            res_null.id,
            SubscriberCreate(
                name="Alice",
                whatsapp_number="9876543210",
                cable_hardware_id="STB-8844",
                internet_hardware_id="",
                plans=[SubscriberPlan(plan_id="p1", selected_validity="monthly")],
            ),
            current_user=op_user,
        )
        assert res_cleared.cable_hardware_id == "STB-8844"
        assert res_cleared.internet_hardware_id is None

    asyncio.run(_run())


def test_whatsapp_web_templates_get_and_update_preserves_emojis(monkeypatch):
    import routers.operator as op_router
    from models import WhatsAppWebTemplateConfig

    fake_db = _FakeDB()
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)
    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        empty = await op_router.get_whatsapp_web_templates(current_user=op_user)
        assert empty["pending_template"] == ""
        assert empty["overdue_template"] == ""
        assert empty["paid_template"] == ""

        custom_pending = "Hi {subscriber_name}! 👋\n🧾 Invoice #{invoice_number}: {amount}\n🙏 Thanks!"
        custom_overdue = "Reminder ⚠️ Invoice #{invoice_number} due {balance_due}"
        saved = await op_router.update_whatsapp_web_templates(
            WhatsAppWebTemplateConfig(
                pending_template=custom_pending,
                overdue_template=custom_overdue,
                paid_template="",
            ),
            current_user=op_user,
        )
        assert saved["pending_template"] == custom_pending
        assert saved["overdue_template"] == custom_overdue
        assert saved["paid_template"] == ""

        loaded = await op_router.get_whatsapp_web_templates(current_user=op_user)
        assert loaded["pending_template"] == custom_pending
        assert "👋" in loaded["pending_template"]
        assert "🧾" in loaded["pending_template"]
        assert "🙏" in loaded["pending_template"]

    asyncio.run(_run())


def test_operator_can_cancel_paid_invoice_and_revert_all_changes(monkeypatch):
    import pytest
    from fastapi import HTTPException
    import routers.operator as op_router
    from models import InvoiceStatusUpdate
    from services.invoice_helpers import sync_subscriber_plans_from_invoice

    now = datetime.now(timezone.utc)
    fake_db = _FakeDB(
        subscribers=[
            {
                "id": "sub1",
                "operator_id": "op1",
                "name": "Alice",
                "deleted_at": None,
                "plans": [
                    {
                        "plan_id": "p1",
                        "plan_name": "Fiber 50",
                        "selected_validity": "monthly",
                        "plan_start_date": "2026-08-01",
                        "plan_expiry_date": "2026-08-31",
                        "status": "active",
                    }
                ],
            }
        ],
        operator_plans=[
            {"id": "p1", "name": "Fiber 50", "validity": "monthly", "deleted_at": None},
            {"id": "p2", "name": "Cable Plus", "validity": "monthly", "deleted_at": None},
        ],
        invoices=[
            {
                "id": "inv_old",
                "invoice_number": "INV-100",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "status": "consolidated",
                "consolidated_into": "inv_paid",
                "amount_paid": 0.0,
                "final_amount": 300.0,
                "due_date": "2099-01-15T00:00:00+00:00",
                "deleted_at": None,
                "line_items": [],
            },
            {
                "id": "inv_paid",
                "invoice_number": "INV-101",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "subscriber_name": "Alice",
                "status": "paid",
                "final_amount": 800.0,
                "amount_paid": 800.0,
                "payments_received": [{"amount": 800.0, "mode": "cash", "date": now.isoformat()}],
                "paid_at": now.isoformat(),
                "payment_mode": "cash",
                "payment_id": "pay_123",
                "payment_link": "https://rzp.io/i/abc",
                "deleted_at": None,
                "line_items": [
                    {
                        "plan_id": "p1",
                        "is_custom": False,
                        "selected_validity": "monthly",
                        "service_start_date": "2026-09-01T00:00:00+00:00",
                        "service_end_date": "2026-09-30T00:00:00+00:00",
                    },
                    {
                        "plan_id": "p2",
                        "is_custom": False,
                        "selected_validity": "monthly",
                        "service_start_date": "2026-09-01T00:00:00+00:00",
                        "service_end_date": "2026-09-30T00:00:00+00:00",
                    },
                ],
            },
        ],
    )
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)
    op_user = {"role": "operator", "operator_id": "op1", "id": "u1", "name": "Op"}

    async def _run():
        # Simulate plan sync applied when inv_paid was created
        inv_paid = await fake_db.invoices.find_one({"id": "inv_paid"})
        await sync_subscriber_plans_from_invoice(fake_db, "sub1", inv_paid["line_items"], invoice_id="inv_paid")
        sub_synced = await fake_db.subscribers.find_one({"id": "sub1"})
        assert sub_synced["plans"][0]["plan_expiry_date"] == "2026-09-30"
        assert len(sub_synced["plans"]) == 2

        # Other transitions from paid (e.g. pending) remain blocked with 403
        with pytest.raises(HTTPException) as exc:
            await op_router.update_invoice_status("inv_paid", InvoiceStatusUpdate(status="pending"), current_user=op_user)
        assert exc.value.status_code == 403

        # Operator cancels paid invoice and reverts all changes made by it
        res = await op_router.update_invoice_status("inv_paid", InvoiceStatusUpdate(status="cancelled"), current_user=op_user)
        assert res["message"] == "Invoice marked as cancelled"
        assert res["reverted"]["plans_reverted"] is True
        assert res["reverted"]["consolidated_reverted"] == 1

        inv_after = await fake_db.invoices.find_one({"id": "inv_paid"})
        assert inv_after["status"] == "cancelled"
        assert inv_after["amount_paid"] == 0.0
        assert inv_after["payments_received"] == []
        assert inv_after["paid_at"] is None
        assert inv_after["payment_mode"] is None
        assert inv_after["payment_id"] is None
        assert inv_after["payment_link"] is None
        assert inv_after["cancelled_payment_snapshot"]["previous_status"] == "paid"
        assert inv_after["cancelled_payment_snapshot"]["amount_paid"] == 800.0

        # Subscriber plans reverted (p1 back to 2026-08-31, p2 removed)
        sub_after = await fake_db.subscribers.find_one({"id": "sub1"})
        assert len(sub_after["plans"]) == 1
        assert sub_after["plans"][0]["plan_id"] == "p1"
        assert sub_after["plans"][0]["plan_expiry_date"] == "2026-08-31"

        # Consolidated older invoice restored to pending
        old_after = await fake_db.invoices.find_one({"id": "inv_old"})
        assert old_after["status"] == "pending"
        assert old_after["consolidated_into"] is None

        # Payments endpoint no longer includes cancelled paid invoice
        payments_res = await op_router.get_received_payments(current_user=op_user)
        assert payments_res["total"] == 0
        assert payments_res["total_collected"] == 0.0

    asyncio.run(_run())
