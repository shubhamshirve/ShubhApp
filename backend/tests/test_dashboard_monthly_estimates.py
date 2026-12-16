"""Offline tests for Operator Dashboard 3-month invoice estimates and hidden revenue toggle."""
import asyncio
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

from dateutil.relativedelta import relativedelta

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
FRONTEND_DIR = REPO_DIR / "frontend" / "src"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _matches_filter(doc: dict, filt: dict) -> bool:
    for key, val in (filt or {}).items():
        dv = doc.get(key)
        if isinstance(val, dict):
            if "$in" in val and dv not in val["$in"]:
                return False
            if "$gte" in val and (dv is None or dv < val["$gte"]):
                return False
            if "$lt" in val and (dv is None or dv >= val["$lt"]):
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

    async def count_documents(self, filt: dict = None):
        return sum(1 for d in self.docs if _matches_filter(d, filt or {}))


def test_operator_dashboard_next_3_month_estimates_and_rules(monkeypatch):
    import routers.operator as op_router

    now = datetime.now(timezone.utc)
    this_m_1st = now.date().replace(day=1)
    m1_15 = this_m_1st + relativedelta(months=1) + timedelta(days=14)  # 15th of Month+1
    m2_18 = this_m_1st + relativedelta(months=2) + timedelta(days=17)  # 18th of Month+2

    fake_db = SimpleNamespace(
        global_settings=_FakeCollection([{"type": "platform", "auto_invoice_days_before": 3}]),
        operators=_FakeCollection([
            {"id": "op1", "company_name": "FiberNet", "gst_number": "27AAECS1234F1Z5", "charge_gst": True, "status": "active", "deleted_at": None}
        ]),
        saas_plans=_FakeCollection([]),
        operator_plans=_FakeCollection([
            {"id": "pm", "operator_id": "op1", "name": "Monthly 500", "price": 500.0, "validity": "monthly", "tax_percentage": 18.0, "tax_type": "exclusive", "deleted_at": None},
            {"id": "pq", "operator_id": "op1", "name": "Quarterly 1200", "price": 1200.0, "validity": "quarterly", "tax_percentage": 0.0, "tax_type": "none", "deleted_at": None},
        ]),
        subscribers=_FakeCollection([
            # Sub 1: Monthly plan expiring 15th of Month+1, ₹50 discount scoped to monthly
            # Net base = 450, +18% GST exclusive = 531.0 per month -> bills in Month+1, Month+2, Month+3
            {
                "id": "sub1",
                "operator_id": "op1",
                "status": "active",
                "plans": [{
                    "plan_id": "pm",
                    "status": "active",
                    "selected_validity": "monthly",
                    "plan_expiry_date": m1_15.isoformat(),
                    "discount": 50.0,
                    "discount_validity": "monthly",
                }],
                "deleted_at": None,
            },
            # Sub 2: Quarterly plan expiring 18th of Month+2, ₹200 discount scoped ONLY to yearly -> NOT applied!
            # Expected = 1200.0 ONLY in Month+2 (₹0 in Month+1 and Month+3)
            {
                "id": "sub2",
                "operator_id": "op1",
                "status": "active",
                "plans": [{
                    "plan_id": "pq",
                    "status": "active",
                    "selected_validity": "quarterly",
                    "plan_expiry_date": m2_18.isoformat(),
                    "discount": 200.0,
                    "discount_validity": "yearly",
                }],
                "deleted_at": None,
            },
            # Sub 3: Suspended subscriber -> must NOT count
            {
                "id": "sub3",
                "operator_id": "op1",
                "status": "suspended",
                "plans": [{
                    "plan_id": "pm",
                    "status": "active",
                    "selected_validity": "monthly",
                    "plan_expiry_date": m1_15.isoformat(),
                }],
                "deleted_at": None,
            },
        ]),
        invoices=_FakeCollection([]),
        users=_FakeCollection([]),
    )

    monkeypatch.setattr(op_router, "db", fake_db)

    async def fake_access(_op_id):
        return {"is_read_only": False, "maintenance_mode": False, "maintenance_message": ""}

    monkeypatch.setattr(op_router, "get_operator_access_state", fake_access)

    user = {"id": "u1", "role": "operator", "operator_id": "op1", "name": "Op"}
    res = asyncio.run(op_router.get_operator_dashboard(current_user=user))

    estimates = res["monthly_estimates"]
    assert len(estimates) == 3

    assert estimates[0]["month"] == (this_m_1st + relativedelta(months=1)).strftime("%Y-%m")
    assert estimates[0]["estimated_value"] == 531.0
    assert estimates[0]["invoice_count"] == 1

    assert estimates[1]["month"] == (this_m_1st + relativedelta(months=2)).strftime("%Y-%m")
    assert estimates[1]["estimated_value"] == 1731.0  # 531.0 + 1200.0
    assert estimates[1]["invoice_count"] == 2

    assert estimates[2]["month"] == (this_m_1st + relativedelta(months=3)).strftime("%Y-%m")
    assert estimates[2]["estimated_value"] == 531.0
    assert estimates[2]["invoice_count"] == 1


def test_operator_dashboard_ui_hides_revenue_and_shows_monthly_estimates():
    src = (FRONTEND_DIR / "pages" / "operator" / "Dashboard.jsx").read_text(encoding="utf-8")
    assert "useState(false)" in src
    assert 'data-testid="toggle-revenue-btn"' in src
    assert "Show Value" in src
    assert "Hide Value" in src
    assert 'data-testid="monthly-estimates-section"' in src
    assert "Monthly Estimates" in src

    pending_tasks = (REPO_DIR / "memory" / "PENDING_TASKS.md").read_text(encoding="utf-8")
    assert "- [ ] **SEC-01" in pending_tasks
    assert "- [ ] **SEC-02" in pending_tasks
