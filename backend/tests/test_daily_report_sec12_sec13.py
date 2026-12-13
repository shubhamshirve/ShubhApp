"""Offline unit tests for daily WhatsApp report partial payments, SEC-12 (30m impersonation TTL), and SEC-13."""
import asyncio
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException, Response
from starlette.requests import Request

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _resolve_field(doc: dict, path: str):
    if "." not in path:
        return doc.get(path)
    cur = doc
    for part in path.split("."):
        if isinstance(cur, list):
            return [item.get(part) for item in cur if isinstance(item, dict)]
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _matches_filter(doc: dict, filt: dict) -> bool:
    for key, val in (filt or {}).items():
        if key == "$or":
            if not any(_matches_filter(doc, sub) for sub in val):
                return False
            continue
        dv = _resolve_field(doc, key)
        if isinstance(val, dict):
            if "$in" in val and dv not in val["$in"]:
                return False
            if "$gte" in val:
                target = val["$gte"]
                if isinstance(dv, list):
                    if not any(x is not None and x >= target for x in dv):
                        return False
                elif dv is None or dv < target:
                    return False
        else:
            if dv != val:
                return False
    return True


class _FakeCursor:
    def __init__(self, docs: list[dict]):
        self._docs = docs
        self._batch = 500

    def batch_size(self, n: int):
        self._batch = n
        return self

    async def to_list(self, length=None):
        items = self._docs if length is None else self._docs[:length]
        return [copy.deepcopy(d) for d in items]


class _FakeCollection:
    def __init__(self, initial=None):
        self.docs: list[dict] = list(initial or [])

    async def find_one(self, filt: dict, proj=None):
        for d in self.docs:
            if _matches_filter(d, filt):
                out = copy.deepcopy(d)
                if proj and proj.get("_id") == 0:
                    out.pop("_id", None)
                return out
        return None

    def find(self, filt: dict = None, proj=None):
        matched = [copy.deepcopy(d) for d in self.docs if _matches_filter(d, filt or {})]
        if proj and proj.get("_id") == 0:
            for d in matched:
                d.pop("_id", None)
        return _FakeCursor(matched)

    async def count_documents(self, filt: dict = None):
        return sum(1 for d in self.docs if _matches_filter(d, filt or {}))

    async def insert_one(self, doc: dict):
        self.docs.append(copy.deepcopy(doc))
        return SimpleNamespace(inserted_id=doc.get("id", "1"))

    async def update_one(self, filt: dict, update: dict, upsert: bool = False):
        for d in self.docs:
            if _matches_filter(d, filt):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)


# ── Daily WhatsApp Operator Report (partial + paid) ───────────────────────────

def test_daily_operator_report_includes_partial_and_multi_installment_payments(monkeypatch):
    import services.cron_service as cron_mod
    import services.invoice_helpers as inv_helpers
    import services.whatsapp_service as wa_mod

    now = datetime.now(timezone.utc)
    today_ts = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=30)).isoformat()
    old_ts = (now - timedelta(days=3)).isoformat()

    sent_payloads = []

    class FakeWAService:
        async def send_template_message(self, recipient_phone, template_name, language_code="en", variables=None):
            sent_payloads.append({
                "phone": recipient_phone,
                "template": template_name,
                "variables": list(variables or []),
            })
            return {"messages": [{"id": "wamid.test1"}], "contacts": [{"wa_id": "919999999999"}]}

    async def fake_maint(db):
        return {"maintenance_mode": False, "maintenance_message": ""}

    async def fake_sync_overdue(db):
        return 0

    async def fake_get_wa():
        return FakeWAService()

    async def fake_log_wa(*args, **kwargs):
        return None

    async def fake_log_cron(*args, **kwargs):
        return None

    monkeypatch.setattr(cron_mod, "get_maintenance_state", fake_maint)
    monkeypatch.setattr(cron_mod, "log_cron_execution", fake_log_cron)
    monkeypatch.setattr(inv_helpers, "sync_overdue_invoices", fake_sync_overdue)
    monkeypatch.setattr(wa_mod, "get_whatsapp_service_async", fake_get_wa)
    monkeypatch.setattr(wa_mod, "log_whatsapp_message", fake_log_wa)

    fake_db = SimpleNamespace(
        global_settings=_FakeCollection([
            {"type": "whatsapp_template_settings", "operator_daily_report_template": "op_daily_tpl"},
        ]),
        whatsapp_templates=_FakeCollection([
            {
                "template_name": "op_daily_tpl",
                "language_code": "en",
                "body_variables": ["operator_name", "collected_today", "pending_count", "overdue_count"],
                "deleted_at": None,
            }
        ]),
        operators=_FakeCollection([
            {"id": "op-1", "company_name": "FiberNet", "phone": "9999988888", "status": "active", "deleted_at": None}
        ]),
        operator_wallets=_FakeCollection([{"operator_id": "op-1", "balance": 120.0}]),
        invoices=_FakeCollection([
            # 1. Partial payment received today via payments_received (no paid_at field!) -> +350
            {
                "id": "inv-partial-1",
                "operator_id": "op-1",
                "status": "partial",
                "final_amount": 1000.0,
                "amount_paid": 350.0,
                "payments_received": [{"amount": 350.0, "mode": "cash", "date": today_ts}],
                "created_at": old_ts,
                "updated_at": today_ts,
                "deleted_at": None,
            },
            # 2. Multi-installment invoice completed today: 300 yesterday + 200 today -> +200 only
            {
                "id": "inv-multi-paid",
                "operator_id": "op-1",
                "status": "paid",
                "final_amount": 500.0,
                "amount_paid": 500.0,
                "payments_received": [
                    {"amount": 300.0, "mode": "cash", "date": old_ts},
                    {"amount": 200.0, "mode": "own_upi", "date": today_ts},
                ],
                "paid_at": today_ts,
                "created_at": old_ts,
                "updated_at": today_ts,
                "deleted_at": None,
            },
            # 3. Full paid invoice paid today without payments_received -> +450
            {
                "id": "inv-full-today",
                "operator_id": "op-1",
                "status": "paid",
                "final_amount": 450.0,
                "paid_at": today_ts,
                "created_at": old_ts,
                "updated_at": today_ts,
                "deleted_at": None,
            },
            # 4. Legacy partial invoice without payments_received updated today -> +125.50
            {
                "id": "inv-legacy-partial",
                "operator_id": "op-1",
                "status": "partial",
                "final_amount": 500.0,
                "amount_paid": 125.50,
                "updated_at": today_ts,
                "created_at": old_ts,
                "deleted_at": None,
            },
            # 5. Old paid invoice from 3 days ago -> +0
            {
                "id": "inv-old-paid",
                "operator_id": "op-1",
                "status": "paid",
                "final_amount": 999.0,
                "paid_at": old_ts,
                "created_at": old_ts,
                "updated_at": old_ts,
                "deleted_at": None,
            },
            # 6. Pending & Overdue for counts
            {
                "id": "inv-pend",
                "operator_id": "op-1",
                "status": "pending",
                "created_at": old_ts,
                "deleted_at": None,
            },
            {
                "id": "inv-over",
                "operator_id": "op-1",
                "status": "overdue",
                "created_at": old_ts,
                "deleted_at": None,
            },
        ]),
    )

    res = asyncio.run(cron_mod.run_daily_operator_report(fake_db))
    assert res["sent"] == 1
    assert len(sent_payloads) == 1
    # Expected collected_today = 350 + 200 + 450 + 125.50 = 1125.50
    assert sent_payloads[0]["variables"] == ["FiberNet", "₹1,125.50", "1", "1"]


# ── SEC-12 Tests (30-minute impersonation TTL) ────────────────────────────────

def test_sec12_impersonation_token_enforces_30_minute_ttl(monkeypatch):
    import routers.admin as admin_router
    import dependencies as deps
    from utils import IMPERSONATION_TOKEN_TTL_MINUTES, JWT_SECRET, JWT_ALGORITHM, create_token

    assert IMPERSONATION_TOKEN_TTL_MINUTES == 30

    # create_token caps impersonated_by tokens even when caller requests 24 hours
    capped = create_token(
        {"id": "op-user-1", "email": "op@test.com", "role": "operator", "operator_id": "op-1", "impersonated_by": "adm-1"},
        expiration_hours=24.0,
    )
    decoded = jwt.decode(capped, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    assert int(decoded["exp"] - decoded["iat"]) == 1800

    # End-to-end impersonate_operator enforces 30m TTL + cookie max_age=1800 despite session_timeout_hours=24
    fake_db = SimpleNamespace(
        operators=_FakeCollection([{"id": "op-1", "company_name": "FiberNet", "owner_name": "Owner", "deleted_at": None}]),
        users=_FakeCollection([
            {"id": "adm-1", "email": "admin@test.com", "role": "admin", "deleted_at": None},
            {"id": "op-user-1", "email": "op@test.com", "role": "operator", "operator_id": "op-1", "deleted_at": None},
        ]),
        global_settings=_FakeCollection([{"type": "platform", "session_timeout_hours": 24}]),
    )
    monkeypatch.setattr(admin_router, "db", fake_db)
    monkeypatch.setattr(deps, "db", fake_db)

    async def _run():
        resp = Response()
        res = await admin_router.impersonate_operator(
            "op-1", resp, current_user={"id": "adm-1", "role": "admin"}
        )
        assert res["expires_in"] == 1800
        set_cookie_hdr = resp.headers.get("set-cookie", "")
        assert "Max-Age=1800" in set_cookie_hdr

        tok_payload = jwt.decode(res["access_token"], JWT_SECRET, algorithms=[JWT_ALGORITHM])
        assert int(tok_payload["exp"] - tok_payload["iat"]) == 1800

        req = Request({"type": "http", "headers": [(b"authorization", f"Bearer {res['access_token']}".encode())]})
        authed = await deps.get_current_user(req, access_token=res["access_token"])
        assert authed["id"] == "op-user-1"
        assert authed["impersonated_by"] == "adm-1"

        # Forged long-lived impersonation token (> 30 min) is rejected even before expiration
        now = datetime.now(timezone.utc)
        long_token = jwt.encode(
            {
                "sub": "op-user-1",
                "email": "op@test.com",
                "role": "operator",
                "operator_id": "op-1",
                "impersonated_by": "adm-1",
                "iat": now,
                "exp": now + timedelta(hours=2),
            },
            JWT_SECRET,
            algorithm=JWT_ALGORITHM,
        )
        with pytest.raises(HTTPException) as exc:
            await deps.get_current_user(req, access_token=long_token)
        assert exc.value.status_code == 401

    asyncio.run(_run())


# ── SEC-13 Tests (Non-root Docker user) ───────────────────────────────────────

def test_sec13_backend_dockerfile_runs_as_non_root_user():
    dockerfile_text = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
    init_sh_text = (REPO_DIR / "docker" / "init-env.sh").read_text(encoding="utf-8")

    assert "useradd" in dockerfile_text
    assert "USER appuser" in dockerfile_text
    assert "--chown=appuser:appuser" in dockerfile_text
    assert dockerfile_text.index("USER appuser") < dockerfile_text.index("CMD ")
    assert "10001:10001" in init_sh_text
