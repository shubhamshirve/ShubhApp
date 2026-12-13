"""Offline tests for FLOW-02 (dead WebJS/gateway cleanup), FLOW-03 (backup templates & restore indexes), and FLOW-04 (unbounded cron streaming)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_overdue_pagination_sorting import _FakeColl, _FakeDB


class _CronColl(_FakeColl):
    def __init__(self, docs=None):
        super().__init__(docs)
        self.indexes_created = []

    def _match(self, doc, query):
        for key, val in query.items():
            if key in ("$or",):
                if not super()._match(doc, {key: val}):
                    return False
                continue
            doc_val = doc.get(key)
            if isinstance(val, dict):
                if "$elemMatch" in val:
                    if not isinstance(doc_val, list):
                        return False
                    sub_q = val["$elemMatch"]
                    if not any(self._match(elem, sub_q) for elem in doc_val if isinstance(elem, dict)):
                        return False
                    continue
                if "$exists" in val:
                    exists = key in doc
                    if exists != bool(val["$exists"]):
                        return False
                    continue
                if not super()._match(doc, {key: val}):
                    return False
            elif doc_val != val:
                return False
        return True

    async def create_index(self, keys, **kwargs):
        self.indexes_created.append((list(keys), kwargs))
        return "idx_ok"


class _CronDB(_FakeDB):
    def __init__(self, **collections):
        super().__init__(**collections)
        for name, docs in collections.items():
            setattr(self, name, _CronColl(docs))

    def __getitem__(self, name):
        if not hasattr(self, name):
            setattr(self, name, _CronColl([]))
        return getattr(self, name)


def test_flow02_webjs_routes_and_config_removed():
    import config
    import routers.operator as op_router

    route_paths = {getattr(r, "path", "") for r in op_router.router.routes}
    assert not any("whatsapp-webjs" in p for p in route_paths)
    assert not hasattr(config, "WHATSAPP_WEBJS_URL")


def test_flow03_backup_includes_whatsapp_web_templates_and_rebuilds_indexes():
    import routers.backup as backup_router

    assert "whatsapp_web_templates" in backup_router.COLLECTIONS

    fake_db = _CronDB(
        whatsapp_web_templates=[],
        whatsapp_message_logs=[],
        webhook_events=[],
    )
    payload = {
        "collections": {
            "whatsapp_web_templates": [
                {"operator_id": "op1", "pending_template": "Hi {subscriber_name} 👋"}
            ],
            "whatsapp_message_logs": [{"message_id": "wamid.1"}],
            "webhook_events": [{"received_at": "2026-12-01T00:00:00+00:00"}],
        }
    }

    async def _run():
        res = await backup_router._do_restore("bk-1", payload, target_db=fake_db)
        assert "whatsapp_web_templates" in res["collections_restored"]
        assert len(fake_db.whatsapp_web_templates.docs) == 1
        assert fake_db.whatsapp_web_templates.docs[0]["pending_template"] == "Hi {subscriber_name} 👋"
        assert len(fake_db.whatsapp_message_logs.indexes_created) >= 1
        assert any(keys[0][0] == "message_id" for keys, _ in fake_db.whatsapp_message_logs.indexes_created)
        assert len(fake_db.webhook_events.indexes_created) == 1
        assert fake_db.webhook_events.indexes_created[0][0][0][0] == "received_at"

    asyncio.run(_run())


def test_flow04_cron_processes_over_1000_subscribers_and_operators(monkeypatch):
    import services.cron_service as cron_mod
    from services.cron_service import CronJobService, run_daily_wallet_check

    async def fake_maintenance(_db):
        return {"maintenance_mode": False, "maintenance_message": ""}

    monkeypatch.setattr(cron_mod, "get_maintenance_state", fake_maintenance)

    now = datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    subscribers = [
        {
            "id": f"sub-{i}",
            "operator_id": "op1",
            "name": f"Subscriber {i}",
            "status": "active",
            "deleted_at": None,
            "plans": [
                {
                    "plan_id": "p1",
                    "status": "active",
                    "plan_expiry_date": tomorrow,
                }
            ],
        }
        for i in range(1205)
    ]

    fake_db = _CronDB(
        operators=[{"id": "op1", "company_name": "Big ISP", "status": "active", "wallet_suspended": False, "deleted_at": None}],
        operator_wallets=[{"operator_id": "op1", "balance": 500.0}],
        subscribers=subscribers,
        global_settings=[{"type": "platform", "maintenance_mode": False}],
    )

    svc = CronJobService(fake_db)
    billed_ids = []

    async def fake_auto_invoice(operator, subscriber, plans):
        billed_ids.append(subscriber["id"])
        return {"invoice_number": f"INV-{subscriber['id']}"}

    monkeypatch.setattr(svc, "_create_auto_invoice", fake_auto_invoice)

    async def _run():
        res = await svc.generate_upcoming_invoices(days_before=3)
        assert res["total_checked"] == 1205
        assert res["invoices_generated"] == 1205
        assert len(billed_ids) == 1205

        # Also verify operator-level streaming beyond 1000 in run_daily_wallet_check
        ops = [
            {"id": f"op-{i}", "company_name": f"Op {i}", "status": "active", "wallet_suspended": False, "deleted_at": None}
            for i in range(1050)
        ]
        wallets = [{"operator_id": f"op-{i}", "balance": 200.0} for i in range(1050)]
        op_db = _CronDB(
            operators=ops,
            operator_wallets=wallets,
            global_settings=[{"type": "platform", "maintenance_mode": False}],
            audit_logs=[],
        )
        import services.whatsapp_service as wa_mod

        async def no_wa():
            return None

        monkeypatch.setattr(wa_mod, "get_whatsapp_service_async", no_wa)
        wallet_res = await run_daily_wallet_check(op_db)
        assert wallet_res["checked"] == 1050

    asyncio.run(_run())
