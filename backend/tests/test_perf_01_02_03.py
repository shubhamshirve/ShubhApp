"""Offline tests for PERF-01, PERF-02 (batch operator lookup in support), and PERF-03 (compound & TTL indexes)."""
import asyncio
import gzip
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_overdue_pagination_sorting import _FakeColl, _FakeDB


class _SpyOperatorsColl(_FakeColl):
    def __init__(self, docs=None):
        super().__init__(docs)
        self.find_one_calls = 0
        self.find_calls = 0

    async def find_one(self, query, projection=None):
        self.find_one_calls += 1
        return await super().find_one(query, projection)

    def find(self, query, projection=None):
        self.find_calls += 1
        return super().find(query, projection)


class _IndexColl(_FakeColl):
    def __init__(self, docs=None):
        super().__init__(docs)
        self.created_indexes = []

    async def create_index(self, keys, **kwargs):
        self.created_indexes.append((list(keys), kwargs))
        return "idx"


class _PerfDB(_FakeDB):
    def __init__(self, **collections):
        super().__init__(**collections)
        for name, docs in collections.items():
            setattr(self, name, _IndexColl(docs))

    def __getitem__(self, name):
        if not hasattr(self, name):
            setattr(self, name, _IndexColl([]))
        return getattr(self, name)


def test_perf01_app_js_removes_focus_polling_and_caches_features():
    app_js = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "App.js").read_text(encoding="utf-8")
    assert 'addEventListener("focus"' not in app_js
    assert "setInterval(verifySession" not in app_js
    assert "FEATURES_STALE_MS" in app_js
    assert "featuresCacheRef" in app_js
    assert "loggingOutRef" in app_js


def test_perf02_admin_list_tickets_batches_operator_lookup(monkeypatch):
    import routers.support as support_router

    spy_ops = _SpyOperatorsColl([
        {"id": "op1", "company_name": "Alpha Fiber"},
        {"id": "op2", "company_name": "Beta Cable"},
    ])
    fake_db = _FakeDB()
    fake_db.operators = spy_ops
    fake_db.support_tickets = _FakeColl([
        {"id": "t1", "operator_id": "op1", "title": "T1", "description": "D1", "priority": "low", "status": "open", "created_at": "2026-12-01T00:00:00+00:00", "deleted_at": None},
        {"id": "t2", "operator_id": "op1", "title": "T2", "description": "D2", "priority": "high", "status": "open", "created_at": "2026-12-02T00:00:00+00:00", "deleted_at": None},
        {"id": "t3", "operator_id": "op2", "title": "T3", "description": "D3", "priority": "medium", "status": "open", "created_at": "2026-12-03T00:00:00+00:00", "deleted_at": None},
        {"id": "t4", "operator_id": "missing_op", "title": "T4", "description": "D4", "priority": "low", "status": "open", "created_at": "2026-12-04T00:00:00+00:00", "deleted_at": None},
    ])
    monkeypatch.setattr(support_router, "db", fake_db)

    admin_user = {"id": "a1", "name": "Admin", "role": "admin"}

    async def _run():
        res = await support_router.admin_list_tickets(current_user=admin_user)
        assert res["total"] == 4
        names = {t["id"]: t["company_name"] for t in res["tickets"]}
        assert names["t1"] == "Alpha Fiber"
        assert names["t2"] == "Alpha Fiber"
        assert names["t3"] == "Beta Cable"
        assert names["t4"] == "Unknown"
        # Zero N+1 find_one queries; single batch $in find call
        assert spy_ops.find_one_calls == 0
        assert spy_ops.find_calls == 1

    asyncio.run(_run())


def test_perf03_compound_and_ttl_indexes_and_backup_datetime_roundtrip(monkeypatch, tmp_path):
    import audit as audit_mod
    import database as db_mod
    import routers.backup as backup_router
    import services.whatsapp_service as wa_mod

    fake_db = _PerfDB(
        invoices=[],
        subscribers=[],
        deleted_subscribers=[],
        audit_logs=[],
        whatsapp_message_logs=[],
        webhook_events=[],
    )
    for col in backup_router.TRANSIENT_COLLECTIONS:
        setattr(fake_db, col, _IndexColl([]))

    monkeypatch.setattr(audit_mod, "db", fake_db)

    async def _run():
        await db_mod.ensure_indexes(fake_db)

        inv_indexes = [keys for keys, _ in fake_db.invoices.created_indexes]
        assert any(k[0][0] == "operator_id" and ("status", 1) in k for k in inv_indexes)
        assert any(("subscriber_id", 1) in k for k in inv_indexes)
        assert len(fake_db.subscribers.created_indexes) == 1
        assert len(fake_db.deleted_subscribers.created_indexes) == 1

        # Verify 90-day TTL indexes on audit_logs & whatsapp_message_logs
        audit_ttl = [kw for keys, kw in fake_db.audit_logs.created_indexes if keys == [("ttl_indexed_at", 1)]]
        wa_ttl = [kw for keys, kw in fake_db.whatsapp_message_logs.created_indexes if keys == [("ttl_indexed_at", 1)]]
        assert len(audit_ttl) == 1 and audit_ttl[0]["expireAfterSeconds"] == 90 * 24 * 60 * 60
        assert len(wa_ttl) == 1 and wa_ttl[0]["expireAfterSeconds"] == 90 * 24 * 60 * 60

        # Verify new log docs include BSON datetime ttl_indexed_at
        await audit_mod.log_audit("u1", "Op", "operator", "create", "invoice", operator_id="op1")
        await wa_mod.log_whatsapp_message(fake_db, operator_id="op1", status="sent", template_name="tpl1")
        assert isinstance(fake_db.audit_logs.docs[0]["ttl_indexed_at"], datetime)
        assert isinstance(fake_db.whatsapp_message_logs.docs[0]["ttl_indexed_at"], datetime)

        # Backup serialization handles datetime and restore converts ttl_indexed_at back to datetime
        payload = {
            "collections": {
                "audit_logs": fake_db.audit_logs.docs,
                "whatsapp_message_logs": fake_db.whatsapp_message_logs.docs,
            }
        }
        gz_path = tmp_path / "test_backup.json.gz"
        size = backup_router._write_backup_gzip(gz_path, payload)
        assert size > 0
        loaded = backup_router._read_backup_gzip(gz_path)
        await backup_router._do_restore("bk-ttl", loaded, target_db=fake_db)
        assert isinstance(fake_db.audit_logs.docs[0]["ttl_indexed_at"], datetime)
        assert isinstance(fake_db.whatsapp_message_logs.docs[0]["ttl_indexed_at"], datetime)

    asyncio.run(_run())
