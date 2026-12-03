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

    async def update_one(self, query, update):
        for doc in self.docs:
            if self._match(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                break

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
