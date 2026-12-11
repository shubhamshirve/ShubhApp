"""Offline tests for SEC-04 (legacy /auth/register disabled), SEC-08 (atomic wallet ops), and SEC-10 (support SanitizedModel)."""
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_overdue_pagination_sorting import _FakeColl, _FakeDB


def test_sec04_legacy_register_disabled():
    import routers.auth as auth_router

    app = FastAPI()
    app.include_router(auth_router.router, prefix="/api")
    client = TestClient(app)

    res = client.post(
        "/api/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "Password@123",
            "company_name": "Bypass ISP",
            "owner_name": "Attacker",
            "phone": "9876543210",
        },
    )
    assert res.status_code == 410
    assert "otp" in res.json()["detail"].lower()

    # Route should also be hidden from OpenAPI schema
    schema = app.openapi()
    assert "/api/auth/register" not in schema.get("paths", {})


def test_sec08_atomic_wallet_concurrent_updates_and_overdraft_guard(monkeypatch):
    import routers.wallet as wallet_router

    now_iso = datetime.now(timezone.utc).isoformat()
    fake_db = _FakeDB(
        operators=[{"id": "op1", "status": "active", "wallet_suspended": False, "is_read_only": False, "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 100.0, "created_at": now_iso, "updated_at": now_iso}],
        wallet_transactions=[],
    )
    monkeypatch.setattr(wallet_router, "db", fake_db)

    async def _run():
        # 10 concurrent credits of Rs.5 -> 100 + 50 = 150 (zero lost updates)
        await asyncio.gather(*(wallet_router.credit_wallet("op1", 5.0, f"c{i}") for i in range(10)))
        wallet = await wallet_router.get_or_create_wallet("op1")
        assert wallet["balance"] == 150.0

        # Concurrent deductions across threshold 50: 11 * Rs.10 = 110 -> final balance 40, suspended triggered ONCE
        results = await asyncio.gather(*(wallet_router.deduct_wallet("op1", 10.0, f"d{i}") for i in range(11)))
        wallet = await wallet_router.get_or_create_wallet("op1")
        assert wallet["balance"] == 40.0
        suspended_flags = [flag for _, flag in results]
        assert suspended_flags.count(True) == 1

        # Overdraft blocked atomically (never drops below 0)
        with pytest.raises(HTTPException) as exc:
            await wallet_router.deduct_wallet("op1", 45.0, "overdraft", allow_negative=False)
        assert exc.value.status_code == 400
        wallet_after = await wallet_router.get_or_create_wallet("op1")
        assert wallet_after["balance"] == 40.0

    asyncio.run(_run())


def test_sec08_verify_topup_payment_is_idempotent_under_race(monkeypatch):
    import routers.wallet as wallet_router
    import services.payment_gateway_service as pg_svc
    import services.cashfree_service as cf_svc

    now_iso = datetime.now(timezone.utc).isoformat()
    fake_db = _FakeDB(
        operators=[{"id": "op1", "status": "active", "wallet_suspended": True, "is_read_only": True, "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 10.0, "created_at": now_iso, "updated_at": now_iso}],
        checkout_orders=[
            {
                "id": "ord-1",
                "operator_id": "op1",
                "cashfree_order_id": "cf_ord_123",
                "base_amount": 100.0,
                "gst_amount": 18.0,
                "gst_rate": 18.0,
                "total_amount": 118.0,
                "status": "pending",
            }
        ],
        wallet_transactions=[],
    )
    monkeypatch.setattr(wallet_router, "db", fake_db)

    async def fake_gateway(database, preferred_type=None):
        return {"gateway_type": "cashfree", "api_key": "k", "api_secret": "s", "environment": "sandbox"}

    class FakeCF:
        def __init__(self, *args, **kwargs):
            pass

        async def verify_order_paid(self, order_id):
            return True, {"cf_payment_id": "cf_pay_999"}

    monkeypatch.setattr(pg_svc, "get_platform_payment_gateway", fake_gateway)
    monkeypatch.setattr(cf_svc, "CashfreeService", FakeCF)

    user = {"id": "u1", "role": "operator", "operator_id": "op1", "name": "Op"}

    async def _run():
        outcomes = await asyncio.gather(
            wallet_router.verify_topup_payment(cashfree_order_id="cf_ord_123", gateway_type="cashfree", current_user=user),
            wallet_router.verify_topup_payment(cashfree_order_id="cf_ord_123", gateway_type="cashfree", current_user=user),
            return_exceptions=True,
        )
        successes = [o for o in outcomes if isinstance(o, dict)]
        errors = [o for o in outcomes if isinstance(o, HTTPException)]
        assert len(successes) == 1
        assert len(errors) == 1
        assert errors[0].status_code == 400

        wallet = await wallet_router.get_or_create_wallet("op1")
        assert wallet["balance"] == 110.0
        op = await fake_db.operators.find_one({"id": "op1"})
        assert op["wallet_suspended"] is False

    asyncio.run(_run())


def test_sec10_support_sanitized_models_and_400_compatibility(monkeypatch):
    import audit as audit_mod
    import routers.support as support_router
    from dependencies import require_admin, require_operator
    from models import SupportTicketCreate, SupportTicketReplyCreate, SupportTicketStatusUpdate

    # Control characters & surrounding spaces stripped; unexpected fields dropped
    ticket_payload = SupportTicketCreate(
        title="  Outage\x00 Alert\x07  ",
        description="\x1fDetails line\t1\nline 2  ",
        priority=" high ",
        injected_field="should_drop",
    )
    assert ticket_payload.title == "Outage Alert"
    assert ticket_payload.description == "Details line\t1\nline 2"
    assert ticket_payload.priority == "high"
    assert not hasattr(ticket_payload, "injected_field")

    reply_payload = SupportTicketReplyCreate(message="  Hello\x7f Support  ")
    assert reply_payload.message == "Hello Support"
    status_payload = SupportTicketStatusUpdate(status="  resolved\x00 ")
    assert status_payload.status == "resolved"

    fake_db = _FakeDB()
    fake_db.support_tickets = _FakeColl([])
    fake_db.support_replies = _FakeColl([])
    fake_db.operators = _FakeColl([{"id": "op1", "company_name": "Test ISP"}])
    fake_db.audit_logs = _FakeColl([])
    monkeypatch.setattr(support_router, "db", fake_db)
    monkeypatch.setattr(audit_mod, "db", fake_db)

    app = FastAPI()
    app.include_router(support_router.router, prefix="/api")
    app.dependency_overrides[require_operator] = lambda: {
        "id": "u1",
        "name": "Operator One",
        "role": "operator",
        "operator_id": "op1",
    }
    app.dependency_overrides[require_admin] = lambda: {
        "id": "a1",
        "name": "Admin",
        "role": "admin",
    }
    client = TestClient(app)

    # Preserve HTTP 400 on missing/invalid fields
    assert client.post("/api/operator/support/tickets", json={"description": "x"}).status_code == 400
    assert client.post("/api/operator/support/tickets", json={"title": "x"}).status_code == 400
    assert client.post("/api/operator/support/tickets", json={"title": "x", "description": "y", "priority": "bad"}).status_code == 400

    created = client.post(
        "/api/operator/support/tickets",
        json={"title": "  Billing\x00 Bug  ", "description": "  Need\x07 fix  ", "priority": "high"},
    )
    assert created.status_code == 200
    ticket = created.json()
    assert ticket["title"] == "Billing Bug"
    assert ticket["description"] == "Need fix"

    assert client.post(f"/api/operator/support/tickets/{ticket['id']}/reply", json={"message": "   "}).status_code == 400
    rep = client.post(f"/api/operator/support/tickets/{ticket['id']}/reply", json={"message": "  Reply\x00 text "})
    assert rep.status_code == 200
    assert rep.json()["message"] == "Reply text"

    assert client.post(f"/api/admin/support/tickets/{ticket['id']}/reply", json={"message": ""}).status_code == 400
    admin_rep = client.post(f"/api/admin/support/tickets/{ticket['id']}/reply", json={"message": "  Admin\x07 reply "})
    assert admin_rep.status_code == 200
    assert admin_rep.json()["message"] == "Admin reply"
    assert admin_rep.json()["ticket_status"] == "in_progress"

    assert client.put(f"/api/admin/support/tickets/{ticket['id']}/status", json={"status": "bad"}).status_code == 400
    upd = client.put(f"/api/admin/support/tickets/{ticket['id']}/status", json={"status": " resolved "})
    assert upd.status_code == 200
    assert upd.json()["status"] == "resolved"
