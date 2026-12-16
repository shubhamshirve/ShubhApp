"""Tests for overdue payment plan-date restart option, responsive layout fixes, and AI token optimization."""
import asyncio
import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
FRONTEND_DIR = REPO_DIR / "frontend" / "src"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _matches_filter(doc: dict, filt: dict) -> bool:
    for key, val in (filt or {}).items():
        if key == "$ne":
            continue
        dv = doc.get(key)
        if isinstance(val, dict):
            if "$ne" in val and dv == val["$ne"]:
                return False
            if "$in" in val and dv not in val["$in"]:
                return False
        else:
            if dv != val:
                return False
    return True


class _FakeCursor:
    def __init__(self, docs: list[dict]):
        self._docs = docs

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

    async def update_one(self, filt: dict, update: dict, upsert: bool = False):
        for d in self.docs:
            if _matches_filter(d, filt):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)


def test_overdue_paid_optionally_restarts_plan_dates(monkeypatch):
    import routers.operator as op_router
    from models import InvoiceStatusUpdate

    now = datetime.now(timezone.utc)
    fake_db = SimpleNamespace(
        invoices=_FakeCollection([
            {
                "id": "inv-od-keep",
                "invoice_number": "EBILL-OD1",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "status": "overdue",
                "final_amount": 500.0,
                "amount_paid": 0.0,
                "service_start_date": "2026-11-01T00:00:00+00:00",
                "service_end_date": "2026-11-30T00:00:00+00:00",
                "line_items": [
                    {
                        "plan_id": "plan-m",
                        "plan_name": "Monthly 50M",
                        "selected_validity": "monthly",
                        "is_custom": False,
                        "base_amount": 500.0,
                        "service_start_date": "2026-11-01T00:00:00+00:00",
                        "service_end_date": "2026-11-30T00:00:00+00:00",
                    }
                ],
                "deleted_at": None,
            },
            {
                "id": "inv-od-restart",
                "invoice_number": "EBILL-OD2",
                "operator_id": "op1",
                "subscriber_id": "sub2",
                "status": "overdue",
                "final_amount": 1500.0,
                "amount_paid": 0.0,
                "service_start_date": "2026-11-01T00:00:00+00:00",
                "service_end_date": "2027-01-31T00:00:00+00:00",
                "line_items": [
                    {
                        "plan_id": "plan-q",
                        "plan_name": "Quarterly 100M",
                        "selected_validity": "quarterly",
                        "is_custom": False,
                        "base_amount": 1500.0,
                        "service_start_date": "2026-11-01T00:00:00+00:00",
                        "service_end_date": "2027-01-31T00:00:00+00:00",
                    }
                ],
                "deleted_at": None,
            },
        ]),
        subscribers=_FakeCollection([
            {
                "id": "sub1",
                "operator_id": "op1",
                "name": "Keep Dates User",
                "plans": [
                    {
                        "plan_id": "plan-m",
                        "plan_name": "Monthly 50M",
                        "selected_validity": "monthly",
                        "plan_start_date": "2026-11-01",
                        "plan_expiry_date": "2026-11-30",
                        "status": "active",
                    }
                ],
                "deleted_at": None,
            },
            {
                "id": "sub2",
                "operator_id": "op1",
                "name": "Restart Dates User",
                "plans": [
                    {
                        "plan_id": "plan-q",
                        "plan_name": "Quarterly 100M",
                        "selected_validity": "quarterly",
                        "plan_start_date": "2026-11-01",
                        "plan_expiry_date": "2027-01-31",
                        "status": "expired",
                    }
                ],
                "deleted_at": None,
            },
        ]),
        operator_plans=_FakeCollection([
            {"id": "plan-m", "validity": "monthly", "deleted_at": None},
            {"id": "plan-q", "validity": "quarterly", "deleted_at": None},
        ]),
    )

    async def fake_read_only(_op_id):
        return False

    async def fake_audit(*_a, **_k):
        return None

    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(op_router, "log_audit", fake_audit)
    monkeypatch.setattr(op_router, "spawn_background_thread", lambda *_a, **_k: ("run1", None))

    op_user = {"id": "u1", "name": "Operator", "role": "operator", "operator_id": "op1"}
    pay_dt = datetime(2026, 12, 16, tzinfo=timezone.utc)

    async def _run():
        # 1. Mark overdue paid WITHOUT updating plan dates -> preserves old dates
        await op_router.update_invoice_status(
            "inv-od-keep",
            InvoiceStatusUpdate(
                status="paid",
                payment_mode="cash",
                payment_date=pay_dt,
                update_plan_dates=False,
            ),
            current_user=op_user,
        )
        inv1 = await fake_db.invoices.find_one({"id": "inv-od-keep"})
        sub1 = await fake_db.subscribers.find_one({"id": "sub1"})
        assert inv1["status"] == "paid"
        assert inv1["line_items"][0]["service_start_date"].startswith("2026-11-01")
        assert sub1["plans"][0]["plan_start_date"] == "2026-11-01"
        assert sub1["plans"][0]["plan_expiry_date"] == "2026-11-30"

        # 2. Mark overdue paid WITH update_plan_dates=True -> restarts plan dates from payment_date (2026-12-16 -> 2027-03-15)
        await op_router.update_invoice_status(
            "inv-od-restart",
            InvoiceStatusUpdate(
                status="paid",
                payment_mode="own_upi",
                payment_date=pay_dt,
                update_plan_dates=True,
            ),
            current_user=op_user,
        )
        inv2 = await fake_db.invoices.find_one({"id": "inv-od-restart"})
        sub2 = await fake_db.subscribers.find_one({"id": "sub2"})
        assert inv2["status"] == "paid"
        assert inv2["line_items"][0]["service_start_date"].startswith("2026-12-16")
        assert inv2["line_items"][0]["service_end_date"].startswith("2027-03-15")
        assert inv2["service_start_date"].startswith("2026-12-16")
        assert inv2["service_end_date"].startswith("2027-03-15")
        assert sub2["plans"][0]["plan_start_date"] == "2026-12-16"
        assert sub2["plans"][0]["plan_expiry_date"] == "2027-03-15"
        assert sub2["plans"][0]["status"] == "active"
        assert "plan-q" in (inv2.get("plan_sync_snapshot") or {})

    asyncio.run(_run())


def test_responsive_layout_guards_and_overdue_prompt_present():
    assert "overflow-x: hidden" in (FRONTEND_DIR / "index.css").read_text(encoding="utf-8")
    layout_src = (FRONTEND_DIR / "components" / "Layout.jsx").read_text(encoding="utf-8")
    assert "overflow-x-hidden" in layout_src
    assert "flex-wrap" in (FRONTEND_DIR / "components" / "ui" / "tabs.jsx").read_text(encoding="utf-8")
    dialog_src = (FRONTEND_DIR / "components" / "ui" / "dialog.jsx").read_text(encoding="utf-8")
    assert "w-[calc(100vw-1.5rem)]" in dialog_src
    assert "max-h-[90vh] overflow-y-auto" in dialog_src
    assert "min-w-0" in (FRONTEND_DIR / "components" / "ui" / "card.jsx").read_text(encoding="utf-8")
    sub_sel_src = (
        FRONTEND_DIR / "components" / "operator" / "invoices" / "SearchableSubscriberSelect.jsx"
    ).read_text(encoding="utf-8")
    assert "w-[min(400px,calc(100vw-2rem))]" in sub_sel_src
    assert "overflow-x-auto" in (FRONTEND_DIR / "pages" / "PublicInvoice.jsx").read_text(encoding="utf-8")
    dialogs_src = (
        FRONTEND_DIR / "components" / "operator" / "invoices" / "InvoiceActionDialogs.jsx"
    ).read_text(encoding="utf-8")
    assert "overdue-plan-dates-prompt" in dialogs_src


def test_ai_token_optimization_configs():
    claudeignore = (REPO_DIR / ".claudeignore").read_text(encoding="utf-8")
    cursorignore = (REPO_DIR / ".cursorignore").read_text(encoding="utf-8")
    for pattern in ("backend/venv/", "backups/", "uploads/", "node_modules/", "*.json.gz"):
        assert pattern in claudeignore
        assert pattern in cursorignore

    for doc_name in ("AGENTS.md", ".cursorrules", ".windsurfrules"):
        text = (REPO_DIR / doc_name).read_text(encoding="utf-8")
        assert len(text.encode("utf-8")) < 2000
        assert "PENDING_TASKS.md" in text
        assert "backend/venv/" in text
