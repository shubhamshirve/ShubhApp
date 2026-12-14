"""Offline tests for Admin WhatsApp stats card removal and multi-payment-gateway enablement/selection."""
import asyncio
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _matches_filter(doc: dict, filt: dict) -> bool:
    for key, val in (filt or {}).items():
        if key == "$or":
            if not any(_matches_filter(doc, sub) for sub in val):
                return False
            continue
        dv = doc.get(key)
        if isinstance(val, dict):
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
                if proj:
                    if proj.get("_id") == 0:
                        out.pop("_id", None)
                    for k, v in proj.items():
                        if k != "_id" and v == 0:
                            out.pop(k, None)
                return out
        return None

    def find(self, filt: dict = None, proj=None):
        matched = []
        for d in self.docs:
            if _matches_filter(d, filt or {}):
                out = copy.deepcopy(d)
                if proj:
                    if proj.get("_id") == 0:
                        out.pop("_id", None)
                    for k, v in proj.items():
                        if k != "_id" and v == 0:
                            out.pop(k, None)
                matched.append(out)
        return _FakeCursor(matched)

    async def update_one(self, filt: dict, update: dict, upsert: bool = False):
        for d in self.docs:
            if _matches_filter(d, filt):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return SimpleNamespace(matched_count=1, modified_count=1)
        if upsert:
            new_doc = {k: copy.deepcopy(v) for k, v in (filt or {}).items() if not isinstance(v, dict)}
            if "$set" in update:
                new_doc.update(copy.deepcopy(update["$set"]))
            self.docs.append(new_doc)
            return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=new_doc.get("id"))
        return SimpleNamespace(matched_count=0, modified_count=0)


def test_admin_wa_stats_removed_7day_and_category_cards():
    jsx_path = REPO_DIR / "frontend" / "src" / "pages" / "admin" / "WhatsAppStats.jsx"
    src = jsx_path.read_text(encoding="utf-8")
    assert "Last 7 Days Activity" not in src
    assert "ActivityDayCards" not in src
    assert "By Category" not in src
    assert "sortedCategories" not in src


def test_multi_gateway_enable_all_and_operator_selection(monkeypatch):
    import routers.admin as admin_router
    import routers.operator as op_router
    import routers.public as public_router
    from models import AdminPaymentGatewayConfig, GlobalSettingsUpdate
    from services.payment_gateway_service import list_platform_payment_gateways, list_operator_payment_gateways
    from services.cashfree_service import CashfreeService
    from services.razorpay_service import RazorpayService

    now = datetime.now(timezone.utc)
    fake_db = SimpleNamespace(
        global_settings=_FakeCollection([]),
        payment_gateways=_FakeCollection([]),
        operators=_FakeCollection([
            {
                "id": "op1",
                "company_name": "FiberNet",
                "owner_name": "Alice",
                "active_addons": ["payment_gateway"],
                "status": "active",
                "deleted_at": None,
            }
        ]),
        invoice_settings=_FakeCollection([]),
        subscribers=_FakeCollection([
            {"id": "sub1", "name": "Bob", "email": "bob@test.com", "whatsapp_number": "919999999999", "operator_id": "op1", "deleted_at": None}
        ]),
        invoices=_FakeCollection([
            {
                "id": "inv1",
                "invoice_number": "EBILL-1001",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "final_amount": 500.0,
                "status": "pending",
                "due_date": (now + timedelta(days=3)).isoformat(),
                "created_at": now.isoformat(),
                "deleted_at": None,
            }
        ]),
    )

    saved_global = {}

    async def fake_get_gs(filt, proj=None):
        return copy.deepcopy(saved_global.get("doc"))

    async def fake_save_gs(filt, doc):
        saved_global["doc"] = copy.deepcopy(doc)
        await fake_db.global_settings.update_one(filt, {"$set": doc}, upsert=True)

    async def fake_read_only(_op_id):
        return False

    async def fake_view_context(ref):
        inv = await fake_db.invoices.find_one({"id": ref})
        op = await fake_db.operators.find_one({"id": inv["operator_id"]})
        sub = await fake_db.subscribers.find_one({"id": inv["subscriber_id"]})
        return {"invoice": inv, "operator": op, "subscriber": sub, "plan": None, "invoice_settings": {}}

    async def fake_cf_link(self, *, link_id, amount, **_kwargs):
        return {"id": link_id, "short_url": f"https://cashfree.test/{link_id}"}

    async def fake_cf_order(self, *, order_id, amount, **_kwargs):
        return {"id": order_id, "payment_session_id": f"sess_{order_id}", "environment": "sandbox"}

    def fake_rz_link(self, *, amount, description, invoice_number, **_kwargs):
        return {"id": f"plink_{invoice_number}", "short_url": f"https://rzp.test/{invoice_number}"}

    def fake_rz_order(self, *, amount, receipt, **_kwargs):
        return {"id": f"rz_ord_{receipt}", "amount": int(amount * 100)}

    async def fake_audit(*_a, **_k):
        return None

    monkeypatch.setattr(admin_router, "db", fake_db)
    monkeypatch.setattr(admin_router, "log_audit", fake_audit)
    monkeypatch.setattr(admin_router, "get_global_settings_doc", fake_get_gs)
    monkeypatch.setattr(admin_router, "save_global_settings_doc", fake_save_gs)
    monkeypatch.setattr(admin_router, "_reschedule_platform_jobs", lambda *_a, **_k: None)
    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(op_router, "check_operator_read_only", fake_read_only)
    monkeypatch.setattr(public_router, "db", fake_db)
    monkeypatch.setattr(public_router, "get_invoice_view_context", fake_view_context)
    monkeypatch.setattr(CashfreeService, "create_payment_link", fake_cf_link)
    monkeypatch.setattr(CashfreeService, "create_order", fake_cf_order)
    monkeypatch.setattr(CashfreeService, "generate_qr_code", lambda self, url: f"qr:{url}")
    monkeypatch.setattr(RazorpayService, "create_payment_link", fake_rz_link)
    monkeypatch.setattr(RazorpayService, "create_order", fake_rz_order)
    monkeypatch.setattr(RazorpayService, "generate_qr_code", lambda self, url: f"qr:{url}")

    admin_user = {"id": "adm-1", "role": "admin", "name": "Super Admin"}
    op_user = {"id": "u1", "role": "operator", "operator_id": "op1", "name": "Alice"}

    class FakeReq:
        app = SimpleNamespace(state=SimpleNamespace(scheduler=None))

    async def _run():
        # 1. Admin enables multiple gateways together in global settings
        await admin_router.update_global_settings(
            GlobalSettingsUpdate(
                active_payment_gateway="razorpay",
                enabled_payment_gateways=["razorpay", "cashfree", "phonepe"],
            ),
            FakeReq(),
            current_user=admin_user,
        )
        gs = await admin_router.get_global_settings(current_user=admin_user)
        assert gs["enabled_payment_gateways"] == ["razorpay", "cashfree", "phonepe"]

        # 2. Admin configures both Razorpay and Cashfree platform gateways
        await admin_router.create_admin_payment_gateway(
            AdminPaymentGatewayConfig(
                gateway_type="razorpay", api_key="rzp_test_12345", api_secret="rz_sec_123"
            ),
            current_user=admin_user,
        )
        await admin_router.create_admin_payment_gateway(
            AdminPaymentGatewayConfig(
                gateway_type="cashfree", api_key="cf_app_12345", api_secret="cfsk_ma_test_123"
            ),
            current_user=admin_user,
        )
        plat_gws = await list_platform_payment_gateways(fake_db)
        assert [g["gateway_type"] for g in plat_gws] == ["razorpay", "cashfree"]

        # 3. Admin assigns BOTH Razorpay & Cashfree specifically to op1 without overwriting
        res1 = await admin_router.create_admin_payment_gateway(
            AdminPaymentGatewayConfig(
                gateway_type="razorpay", api_key="op_rzp_12345", api_secret="op_rz_sec", for_operator_id="op1"
            ),
            current_user=admin_user,
        )
        res2 = await admin_router.create_admin_payment_gateway(
            AdminPaymentGatewayConfig(
                gateway_type="cashfree", api_key="op_cf_12345", api_secret="cfsk_ma_test_op", for_operator_id="op1"
            ),
            current_user=admin_user,
        )
        assert res1["id"] != res2["id"]
        op_gws = await list_operator_payment_gateways(fake_db, "op1", allow_platform_fallback=False)
        assert {g["gateway_type"] for g in op_gws} == {"razorpay", "cashfree"}

        # Toggle works without deleting
        tog = await admin_router.toggle_admin_payment_gateway(res2["id"], current_user=admin_user)
        assert tog["is_active"] is False
        tog2 = await admin_router.toggle_admin_payment_gateway(res2["id"], current_user=admin_user)
        assert tog2["is_active"] is True

        # 4. Operator selects preferred gateway = cashfree and generates invoice payment link / public order
        gw_info = await op_router.get_payment_gateway(current_user=op_user)
        assert gw_info["configured"] is True
        assert {g["gateway_type"] for g in gw_info["gateways"]} == {"razorpay", "cashfree"}

        from routers.operator_modules.staff_gateway import _GatewayPreferencePayload
        await op_router.update_payment_gateway_preference(
            _GatewayPreferencePayload(preferred_payment_gateway="cashfree"),
            current_user=op_user,
        )
        gw_info_after = await op_router.get_payment_gateway(current_user=op_user)
        assert gw_info_after["preferred_payment_gateway"] == "cashfree"
        assert gw_info_after["gateway_type"] == "cashfree"

        # Default public invoice order uses operator's preferred gateway (cashfree)
        pub = await public_router.get_public_invoice("inv1")
        assert pub["payment"]["gateway_type"] == "cashfree"
        assert {g["gateway_type"] for g in pub["payment"]["available_gateways"]} == {"razorpay", "cashfree"}
        ord_res = await public_router.create_public_payment_order("inv1")
        assert ord_res["gateway_type"] == "cashfree"

        # Operator can also override gateway per payment link (razorpay explicitly)
        link_rz = await op_router.create_payment_link("inv1", gateway_type="razorpay", current_user=op_user)
        assert "rzp.test" in link_rz.payment_link

        # Requesting an unconfigured gateway fails loudly instead of silently switching
        with pytest.raises(HTTPException) as exc:
            await op_router.create_payment_link("inv1", gateway_type="phonepe", current_user=op_user)
        assert exc.value.status_code == 400

    asyncio.run(_run())
