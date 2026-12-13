"""Offline tests for FLOW-05 (complete tenant purge on operator delete & system reset) and FLOW-06 (RBAC & read-only support access)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_overdue_pagination_sorting import _FakeColl, _FakeDB


class _ResetFakeColl(_FakeColl):
    def _match(self, doc, query):
        for key, val in query.items():
            if isinstance(val, dict) and "$exists" in val:
                exists = key in doc
                if exists != bool(val["$exists"]):
                    return False
                if "$ne" in val and doc.get(key) == val["$ne"]:
                    return False
                continue
            if not super()._match(doc, {key: val}):
                return False
        return True

    async def update_many(self, query, update):
        count = 0
        for doc in self.docs:
            if self._match(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = v
                count += 1
        return type("Res", (), {"modified_count": count})()


class _ResetFakeDB(_FakeDB):
    def __init__(self, **collections):
        super().__init__(**collections)
        for name, docs in collections.items():
            setattr(self, name, _ResetFakeColl(docs))

    def __getitem__(self, name):
        if not hasattr(self, name):
            setattr(self, name, _ResetFakeColl([]))
        return getattr(self, name)


def test_flow05_delete_operator_purges_all_tenant_collections(monkeypatch):
    import audit as audit_mod
    import routers.admin as admin_router

    fake_db = _ResetFakeDB(
        operators=[
            {"id": "op1", "company_name": "One ISP", "email": "op1@test.com", "deleted_at": None},
            {"id": "op2", "company_name": "Two ISP", "email": "op2@test.com", "deleted_at": None},
        ],
        users=[{"id": "u1", "operator_id": "op1", "deleted_at": None}],
        subscribers=[{"id": "s1", "operator_id": "op1", "deleted_at": None}],
        deleted_subscribers=[{"id": "s_del", "operator_id": "op1"}, {"id": "s_other", "operator_id": "op2"}],
        operator_plans=[{"id": "p1", "operator_id": "op1", "deleted_at": None}],
        invoices=[{"id": "i1", "operator_id": "op1", "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 100.0}],
        wallet_transactions=[{"id": "wt1", "operator_id": "op1"}],
        payment_gateways=[{"id": "pg1", "operator_id": "op1"}],
        invoice_settings=[{"operator_id": "op1"}],
        operator_theme=[{"operator_id": "op1"}],
        notification_queue=[{"id": "nq1", "operator_id": "op1"}],
        checkout_orders=[{"id": "co1", "operator_id": "op1"}],
        whatsapp_message_logs=[{"id": "wl1", "operator_id": "op1"}],
        announcements=[{"id": "a1", "operator_id": "op1"}],
        saas_payments=[{"id": "sp1", "operator_id": "op1"}],
        whatsapp_web_templates=[{"operator_id": "op1", "pending_template": "hi"}, {"operator_id": "op2", "pending_template": "keep"}],
        support_tickets=[{"id": "t1", "operator_id": "op1"}, {"id": "t2", "operator_id": "op2"}],
        support_replies=[{"id": "r1", "operator_id": "op1"}, {"id": "r2", "operator_id": "op2"}],
        background_jobs=[{"id": "j1", "operator_id": "op1"}, {"id": "j2", "operator_id": "op2"}],
        audit_logs=[],
    )
    monkeypatch.setattr(admin_router, "db", fake_db)
    monkeypatch.setattr(audit_mod, "db", fake_db)

    admin_user = {"id": "admin1", "name": "Admin", "role": "admin"}

    async def _run():
        res = await admin_router.delete_operator("op1", current_user=admin_user)
        assert res["operator_id"] == "op1"
        assert await fake_db.whatsapp_web_templates.count_documents({"operator_id": "op1"}) == 0
        assert await fake_db.support_tickets.count_documents({"operator_id": "op1"}) == 0
        assert await fake_db.support_replies.count_documents({"operator_id": "op1"}) == 0
        assert await fake_db.background_jobs.count_documents({"operator_id": "op1"}) == 0
        assert await fake_db.deleted_subscribers.count_documents({"operator_id": "op1"}) == 0
        # Other operator untouched
        assert await fake_db.whatsapp_web_templates.count_documents({"operator_id": "op2"}) == 1
        assert await fake_db.support_tickets.count_documents({"operator_id": "op2"}) == 1
        assert await fake_db.support_replies.count_documents({"operator_id": "op2"}) == 1
        assert await fake_db.background_jobs.count_documents({"operator_id": "op2"}) == 1

    asyncio.run(_run())


def test_flow05_system_reset_clears_all_tenant_and_transient_collections(monkeypatch):
    import audit as audit_mod
    import routers.admin as admin_router
    from models import SystemResetOTPRequest

    now = datetime.now(timezone.utc)
    fake_db = _ResetFakeDB(
        global_settings=[
            {
                "type": "admin_reset_otp",
                "otp": "654321",
                "admin_id": "admin1",
                "used": False,
                "expires_at": (now + timedelta(minutes=5)).isoformat(),
            },
            {"type": "platform", "gst_rate": 18},
        ],
        operators=[{"id": "op1", "deleted_at": None}],
        users=[{"id": "u1", "role": "operator", "deleted_at": None}],
        subscribers=[{"id": "s1", "deleted_at": None}],
        deleted_subscribers=[{"id": "ds1"}],
        operator_plans=[{"id": "p1", "deleted_at": None}],
        invoices=[{"id": "i1", "deleted_at": None}],
        support_tickets=[{"id": "t1"}],
        support_replies=[{"id": "r1"}],
        whatsapp_web_templates=[{"operator_id": "op1"}],
        whatsapp_message_logs=[{"id": "wl1"}],
        background_jobs=[{"id": "j1"}],
        pending_registrations=[{"email": "x@y.com"}],
        password_recovery=[{"email": "x@y.com"}],
        payment_gateways=[
            {"id": "pg_plat", "operator_id": None},
            {"id": "pg_op", "operator_id": "op1"},
        ],
        saas_plans=[{"id": "saas1"}],
        audit_logs=[],
    )
    monkeypatch.setattr(admin_router, "db", fake_db)
    monkeypatch.setattr(audit_mod, "db", fake_db)

    admin_user = {"id": "admin1", "name": "Admin", "role": "admin"}

    async def _run():
        res = await admin_router.execute_system_reset(SystemResetOTPRequest(otp="654321"), current_user=admin_user)
        summary = res["summary"]
        for key in (
            "support_replies",
            "deleted_subscribers",
            "whatsapp_web_templates",
            "whatsapp_message_logs",
            "background_jobs",
            "pending_registrations",
            "password_recovery",
        ):
            assert summary[key] == 1
        assert await fake_db.saas_plans.count_documents({}) == 1
        assert await fake_db.payment_gateways.count_documents({"id": "pg_plat"}) == 1

    asyncio.run(_run())


def test_flow06_readonly_operator_keeps_support_access_and_staff_blocked_from_subscription(monkeypatch):
    import dependencies as deps
    import routers.operator as op_router
    import routers.support as support_router
    from dependencies import require_operator, require_operator_no_staff

    fake_db = _ResetFakeDB(
        operators=[{"id": "op1", "status": "expired", "is_read_only": True, "wallet_suspended": True, "deleted_at": None}],
        support_tickets=[],
        support_replies=[],
        audit_logs=[],
    )
    monkeypatch.setattr(support_router, "db", fake_db)
    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(deps, "db", fake_db)

    # Read-only operator must still view, create, and reply to support tickets
    app_op = FastAPI()
    app_op.include_router(support_router.router, prefix="/api")
    app_op.dependency_overrides[require_operator] = lambda: {
        "id": "u_op",
        "name": "Expired Op",
        "role": "operator",
        "operator_id": "op1",
    }
    client_op = TestClient(app_op)
    created = client_op.post(
        "/api/operator/support/tickets",
        json={"title": "Need renewal help", "description": "Account is read-only", "priority": "high"},
    )
    assert created.status_code == 200
    tid = created.json()["id"]
    listed = client_op.get("/api/operator/support/tickets")
    assert listed.status_code == 200 and listed.json()["total"] == 1
    replied = client_op.post(f"/api/operator/support/tickets/{tid}/reply", json={"message": "Following up"})
    assert replied.status_code == 200

    # Staff user must receive 403 on operator subscription/checkout endpoints while keeping support access
    app_staff = FastAPI()
    app_staff.include_router(op_router.router, prefix="/api")
    app_staff.include_router(support_router.router, prefix="/api")

    async def fake_staff_user():
        return {"id": "u_staff", "name": "Staff User", "role": "staff", "operator_id": "op1"}

    app_staff.dependency_overrides[deps.get_current_user] = fake_staff_user
    app_staff.dependency_overrides[require_operator] = fake_staff_user
    client_staff = TestClient(app_staff)

    assert client_staff.get("/api/operator/subscription").status_code == 403
    assert client_staff.get("/api/operator/addons/store").status_code == 403
    assert client_staff.post("/api/operator/checkout/create-order?item_type=subscription&plan_id=p1").status_code == 403
    assert client_staff.post("/api/operator/renew-subscription").status_code == 403
    assert client_staff.get("/api/operator/support/tickets").status_code == 200
