"""Offline tests for SEC-06, SEC-07, invoice suspended subscriber search status, and suspended subscriber archive."""
import asyncio
import importlib
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_overdue_pagination_sorting import _FakeColl, _FakeDB


def test_sec06_size_limits_rate_limits_and_docs_flag(monkeypatch):
    import config as app_config
    import server

    client = TestClient(server.app)

    # Docs flag in config matches FastAPI configuration
    assert (server.app.docs_url is not None) == app_config.API_DOCS_ENABLED

    # Request size limit enforcement (413)
    monkeypatch.setattr(app_config, "MAX_JSON_SIZE", 64)
    oversized = client.post("/api/auth/login", json={"email": "a@b.com", "password": "x" * 200})
    assert oversized.status_code == 413

    # Sliding-window rate limit enforcement (429 + Retry-After) + health/webhook exemptions
    server._rate_limiter.reset()
    monkeypatch.setattr(app_config, "MAX_JSON_SIZE", 10 * 1024 * 1024)
    monkeypatch.setattr(app_config, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(app_config, "RATE_LIMIT_REQUESTS_PER_MINUTE", 2)

    r1 = client.get("/api/public/nonexistent-route", headers={"x-forwarded-for": "10.0.0.5"})
    r2 = client.get("/api/public/nonexistent-route", headers={"x-forwarded-for": "10.0.0.5"})
    r3 = client.get("/api/public/nonexistent-route", headers={"x-forwarded-for": "10.0.0.5"})
    assert r1.status_code != 429
    assert r2.status_code != 429
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers

    # Health check stays exempt even when IP bucket is saturated
    health_res = client.get("/api/health", headers={"x-forwarded-for": "10.0.0.5"})
    assert health_res.status_code != 429
    server._rate_limiter.reset()


def test_sec07_no_weak_hardcoded_secrets_and_unified_backup_password(monkeypatch):
    import config
    import routers.backup as backup_router
    import services.env_service as env_service

    # Ensure backup router no longer defines weak hardcoded module fallback
    assert not hasattr(backup_router, "BACKUP_PASSWORD")

    # Production config rejects weak/missing secrets
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("BACKUP_PASSWORD", "StrongBackupPass!999")
    with pytest.raises(ValueError):
        importlib.reload(config)

    monkeypatch.setenv("JWT_SECRET", "Shubham@123")
    with pytest.raises(ValueError):
        importlib.reload(config)

    # Valid production secrets succeed
    monkeypatch.setenv("JWT_SECRET", "StrongProdJwtSecretKey!1234567890")
    monkeypatch.setenv("BACKUP_PASSWORD", "StrongBackupPass!999")
    importlib.reload(config)
    assert config.IS_PRODUCTION is True
    assert config.API_DOCS_ENABLED is False

    # env_service.get_backup_password resolves DB first, else raises in production when missing everywhere
    async def fake_get_env_setting(key, default=None):
        return None

    monkeypatch.setattr(env_service, "get_env_setting", fake_get_env_setting)
    with pytest.raises(RuntimeError):
        asyncio.run(env_service.get_backup_password())

    # Restore clean dev config module state after reload test
    monkeypatch.setenv("ENV", "development")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("BACKUP_PASSWORD", raising=False)
    importlib.reload(config)
    assert config.JWT_SECRET != "dev-key-change-in-production-2024"
    assert config.BACKUP_PASSWORD != "dev-password"


def test_search_includes_status_and_suspended_subscriber_moves_to_deleted_users(monkeypatch):
    import routers.backup as backup_router
    import routers.operator as op_router

    assert "deleted_subscribers" in backup_router.COLLECTIONS

    fake_db = _FakeDB(
        subscribers=[
            {
                "id": "EB00000001",
                "operator_id": "op1",
                "name": "Active Alice",
                "whatsapp_number": "9876543210",
                "email": "alice@example.com",
                "status": "active",
                "plans": [],
                "deleted_at": None,
            },
            {
                "id": "EB00000002",
                "operator_id": "op1",
                "name": "Suspended Bob",
                "whatsapp_number": "9123456789",
                "email": "bob@example.com",
                "status": "inactive",
                "plans": [{"plan_id": "p1", "plan_name": "Fiber 100", "plan_expiry_date": "2026-12-31"}],
                "deleted_at": None,
            },
        ],
        audit_logs=[],
    )
    fake_db.deleted_subscribers = _FakeColl([])
    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_read_only(_op_id):
        return False

    async def fake_audit(*_args, **_kwargs):
        return None

    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)

    op1_user = {"id": "u1", "name": "Operator One", "role": "operator", "operator_id": "op1"}
    op2_user = {"id": "u2", "name": "Operator Two", "role": "operator", "operator_id": "op2"}

    async def _run():
        # Search results include status so invoice combobox can append (Suspended)
        results = await op_router.search_subscribers(q="", limit=50, current_user=op1_user)
        by_id = {r["id"]: r for r in results}
        assert by_id["EB00000001"]["status"] == "active"
        assert by_id["EB00000002"]["status"] == "inactive"

        # Active subscriber cannot be deleted directly
        with pytest.raises(HTTPException) as exc:
            await op_router.delete_subscriber("EB00000001", current_user=op1_user)
        assert exc.value.status_code == 400

        # Suspended subscriber CAN be deleted -> moved out of subscribers into deleted_subscribers
        del_res = await op_router.delete_subscriber("EB00000002", current_user=op1_user)
        assert del_res["subscriber_id"] == "EB00000002"
        assert await fake_db.subscribers.find_one({"id": "EB00000002"}) is None

        deleted_list_op1 = await op_router.get_deleted_subscribers(search=None, current_user=op1_user)
        assert len(deleted_list_op1) == 1
        assert deleted_list_op1[0]["name"] == "Suspended Bob"
        assert deleted_list_op1[0]["previous_status"] == "inactive"
        assert deleted_list_op1[0]["deleted_by_name"] == "Operator One"

        # Other operators do not see op1's deleted users
        deleted_list_op2 = await op_router.get_deleted_subscribers(search=None, current_user=op2_user)
        assert deleted_list_op2 == []

    asyncio.run(_run())
