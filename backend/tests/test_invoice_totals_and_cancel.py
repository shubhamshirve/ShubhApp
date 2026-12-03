"""Offline unit tests for payment total parity, partial payment counting, and invoice cancellation revert."""
import asyncio
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.invoice_helpers import (
    build_payment_records,
    get_invoice_collected_amount,
    revert_invoice_changes_on_cancel,
    sync_subscriber_plans_from_invoice,
)


class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    async def to_list(self, length=None):
        return [copy.deepcopy(d) for d in self._docs]


class _FakeColl:
    def __init__(self, docs):
        self.docs = docs

    def _match(self, doc, query):
        for key, val in query.items():
            doc_val = doc.get(key)
            if isinstance(val, dict):
                if "$ne" in val and doc_val == val["$ne"]:
                    return False
                if "$nin" in val and doc_val in val["$nin"]:
                    return False
                if "$in" in val and doc_val not in val["$in"]:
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

    async def update_one(self, query, update):
        for doc in self.docs:
            if self._match(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                break


class _FakeDB:
    def __init__(self, subscribers=None, operator_plans=None, invoices=None):
        self.subscribers = _FakeColl(subscribers or [])
        self.operator_plans = _FakeColl(operator_plans or [])
        self.invoices = _FakeColl(invoices or [])


def test_collected_totals_match_and_partial_uses_received_amount():
    invoices = [
        {
            "id": "i1",
            "invoice_number": "INV-1",
            "subscriber_id": "s1",
            "subscriber_name": "Alice",
            "status": "paid",
            "final_amount": 1000.0,
            "paid_at": "2026-09-05T10:00:00+00:00",
            "payment_mode": "cash",
        },
        {
            "id": "i2",
            "invoice_number": "INV-2",
            "subscriber_id": "s2",
            "subscriber_name": "Bob",
            "status": "paid",
            "final_amount": 500.0,
        },
        {
            "id": "i3",
            "invoice_number": "INV-3",
            "subscriber_id": "s3",
            "subscriber_name": "Carol",
            "status": "partial",
            "final_amount": 1200.0,
            "amount_paid": 450.0,
            "payments_received": [
                {"amount": 200.0, "mode": "cash", "date": "2026-09-02T00:00:00+00:00"},
                {"amount": 250.0, "mode": "own_upi", "date": "2026-09-04T00:00:00+00:00"},
            ],
        },
        {
            "id": "i4",
            "invoice_number": "INV-4",
            "subscriber_id": "s4",
            "subscriber_name": "Dave",
            "status": "partial",
            "final_amount": 800.0,
            "amount_paid": 300.0,
            "payments_received": [],
        },
        {
            "id": "i5",
            "invoice_number": "INV-5",
            "subscriber_id": "s5",
            "subscriber_name": "Eve",
            "status": "cancelled",
            "final_amount": 999.0,
            "amount_paid": 200.0,
        },
        {
            "id": "i6",
            "invoice_number": "INV-6",
            "subscriber_id": "s6",
            "subscriber_name": "Frank",
            "status": "pending",
            "final_amount": 700.0,
        },
    ]

    dashboard_total = round(sum(get_invoice_collected_amount(inv) for inv in invoices), 2)
    payment_records = build_payment_records(invoices)
    payments_total = round(sum(p["amount_paid"] for p in payment_records), 2)

    assert dashboard_total == 2250.0
    assert payments_total == dashboard_total
    assert len(payment_records) == 5


def test_cancel_reverts_expiry_new_plans_and_consolidated_invoices():
    async def _run():
        db = _FakeDB(
            subscribers=[
                {
                    "id": "sub1",
                    "operator_id": "op1",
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
                {"id": "p2", "name": "OTT Addon", "validity": "monthly", "deleted_at": None},
            ],
            invoices=[
                {
                    "id": "inv_old",
                    "operator_id": "op1",
                    "subscriber_id": "sub1",
                    "status": "consolidated",
                    "consolidated_into": "inv_new",
                    "amount_paid": 0.0,
                    "due_date": "2026-08-15T00:00:00+00:00",
                    "deleted_at": None,
                    "line_items": [],
                },
                {
                    "id": "inv_new",
                    "operator_id": "op1",
                    "subscriber_id": "sub1",
                    "status": "pending",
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

        inv_new = await db.invoices.find_one({"id": "inv_new"})
        await sync_subscriber_plans_from_invoice(
            db, "sub1", inv_new["line_items"], invoice_id="inv_new"
        )
        sub_after_sync = await db.subscribers.find_one({"id": "sub1"})
        assert len(sub_after_sync["plans"]) == 2
        assert sub_after_sync["plans"][0]["plan_expiry_date"] == "2026-09-30"

        inv_latest = await db.invoices.find_one({"id": "inv_new"})
        await db.invoices.update_one({"id": "inv_new"}, {"$set": {"status": "cancelled"}})
        inv_latest["status"] = "cancelled"

        result = await revert_invoice_changes_on_cancel(
            db, inv_latest, "2026-09-10T00:00:00+00:00"
        )
        sub_reverted = await db.subscribers.find_one({"id": "sub1"})
        old_inv_reverted = await db.invoices.find_one({"id": "inv_old"})

        assert result["plans_reverted"] is True
        assert result["consolidated_reverted"] == 1
        assert len(sub_reverted["plans"]) == 1
        assert sub_reverted["plans"][0]["plan_id"] == "p1"
        assert sub_reverted["plans"][0]["plan_expiry_date"] == "2026-08-31"
        assert old_inv_reverted["status"] == "overdue"
        assert old_inv_reverted["consolidated_into"] is None

    asyncio.run(_run())


def test_cancel_keeps_later_active_invoice_expiry():
    async def _run():
        db = _FakeDB(
            subscribers=[
                {
                    "id": "sub1",
                    "operator_id": "op1",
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
            invoices=[
                {
                    "id": "inv2",
                    "operator_id": "op1",
                    "subscriber_id": "sub1",
                    "status": "pending",
                    "deleted_at": None,
                    "line_items": [
                        {
                            "plan_id": "p1",
                            "is_custom": False,
                            "selected_validity": "monthly",
                            "service_start_date": "2026-09-01T00:00:00+00:00",
                            "service_end_date": "2026-09-30T00:00:00+00:00",
                        }
                    ],
                },
                {
                    "id": "inv3",
                    "operator_id": "op1",
                    "subscriber_id": "sub1",
                    "status": "pending",
                    "deleted_at": None,
                    "line_items": [
                        {
                            "plan_id": "p1",
                            "is_custom": False,
                            "selected_validity": "monthly",
                            "service_start_date": "2026-10-01T00:00:00+00:00",
                            "service_end_date": "2026-10-31T00:00:00+00:00",
                        }
                    ],
                },
            ],
        )

        inv2 = await db.invoices.find_one({"id": "inv2"})
        await sync_subscriber_plans_from_invoice(db, "sub1", inv2["line_items"], invoice_id="inv2")
        inv3 = await db.invoices.find_one({"id": "inv3"})
        await sync_subscriber_plans_from_invoice(db, "sub1", inv3["line_items"], invoice_id="inv3")

        # Cancel inv2 while inv3 is still active -> stays 2026-10-31
        inv2_latest = await db.invoices.find_one({"id": "inv2"})
        await db.invoices.update_one({"id": "inv2"}, {"$set": {"status": "cancelled"}})
        await revert_invoice_changes_on_cancel(db, inv2_latest)
        sub_mid = await db.subscribers.find_one({"id": "sub1"})
        assert sub_mid["plans"][0]["plan_expiry_date"] == "2026-10-31"

        # Cancel inv3 -> reverts to pre-inv2 baseline 2026-08-31
        inv3_latest = await db.invoices.find_one({"id": "inv3"})
        await db.invoices.update_one({"id": "inv3"}, {"$set": {"status": "cancelled"}})
        await revert_invoice_changes_on_cancel(db, inv3_latest)
        sub_final = await db.subscribers.find_one({"id": "sub1"})
        assert sub_final["plans"][0]["plan_expiry_date"] == "2026-08-31"

    asyncio.run(_run())

