"""Tests for SEC-03 (/api/seed auto-removal), ARCH-01 (background_jobs persistence), and ARCH-02 (modularization)."""
import asyncio
import copy
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BACKEND_DIR.parent / "frontend" / "src"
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
            if "$exists" in val and ((key in doc) != bool(val["$exists"])):
                return False
        else:
            if dv != val:
                return False
    return True


class _FakeCursor:
    def __init__(self, docs: list[dict]):
        self._docs = docs

    def sort(self, field: str, direction: int = 1):
        self._docs.sort(key=lambda d: d.get(field) or "", reverse=(direction < 0))
        return self

    def limit(self, n: int):
        self._docs = self._docs[:n]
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

    async def insert_one(self, doc: dict):
        self.docs.append(copy.deepcopy(doc))
        return SimpleNamespace(inserted_id=doc.get("id", "1"))

    async def insert_many(self, docs: list[dict]):
        for d in docs:
            self.docs.append(copy.deepcopy(d))
        return SimpleNamespace(inserted_ids=[d.get("id", "1") for d in docs])

    async def update_many(self, filt: dict, update: dict):
        matched = 0
        for d in self.docs:
            if _matches_filter(d, filt or {}):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                matched += 1
        return SimpleNamespace(matched_count=matched, modified_count=matched)

    async def update_one(self, filt: dict, update: dict, upsert: bool = False):
        for d in self.docs:
            if _matches_filter(d, filt):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return SimpleNamespace(matched_count=1, modified_count=1)
        if upsert:
            new_doc = {}
            for k, v in (filt or {}).items():
                if not isinstance(v, dict):
                    new_doc[k] = copy.deepcopy(v)
            if "$set" in update:
                new_doc.update(copy.deepcopy(update["$set"]))
            self.docs.append(new_doc)
            return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=new_doc.get("id"))
        return SimpleNamespace(matched_count=0, modified_count=0)

    async def count_documents(self, filt: dict = None):
        return sum(1 for d in self.docs if _matches_filter(d, filt or {}))


# ── SEC-03 Tests ───────────────────────────────────────────────────────────────

def test_sec03_seed_removed_on_startup_when_admin_exists(monkeypatch):
    import server as srv

    fake_app = FastAPI()

    @fake_app.post("/api/seed")
    async def dummy_seed():
        return {"ok": True}

    fake_db = SimpleNamespace(
        users=_FakeCollection([{"id": "adm-1", "role": "admin", "deleted_at": None}])
    )

    async def _run():
        removed = await srv.ensure_seed_route_state(fake_app, fake_db)
        assert removed is True
        paths = {getattr(r, "path", None) for r in fake_app.router.routes}
        assert "/api/seed" not in paths

    asyncio.run(_run())


def test_sec03_seed_executes_once_when_no_admin_then_auto_removes(monkeypatch):
    import server as srv

    # Build isolated mini-app carrying a fresh /api/seed route bound to srv.seed_data logic
    test_app = FastAPI()
    test_app.add_api_route("/api/seed", srv.seed_data, methods=["POST"])

    fake_db = SimpleNamespace(
        users=_FakeCollection([]),
        addons=_FakeCollection([]),
        saas_plans=_FakeCollection([]),
        operators=_FakeCollection([]),
    )

    monkeypatch.setattr(srv, "app", test_app)
    monkeypatch.setattr(srv, "db", fake_db)
    monkeypatch.setattr(srv, "_ensure_env_files", lambda: None)

    client = TestClient(test_app)
    # 1st call when DB has no admin: seeds admin & removes /api/seed immediately
    res1 = client.post("/api/seed")
    assert res1.status_code == 200
    assert "admin_user" in res1.json()["seeded"]
    assert any(u.get("role") == "admin" for u in fake_db.users.docs)

    # Route should now be completely absent from router (returns 404)
    paths = {getattr(r, "path", None) for r in test_app.router.routes if isinstance(r, APIRoute)}
    assert "/api/seed" not in paths
    res2 = client.post("/api/seed")
    assert res2.status_code == 404


def test_sec03_seed_blocks_and_removes_if_admin_inserted_out_of_band(monkeypatch):
    import server as srv

    test_app = FastAPI()
    test_app.add_api_route("/api/seed", srv.seed_data, methods=["POST"])
    # Admin already inserted via CLI/restore while server was running
    fake_db = SimpleNamespace(
        users=_FakeCollection([{"id": "cli-adm", "role": "admin", "deleted_at": None}]),
        addons=_FakeCollection([]),
        saas_plans=_FakeCollection([]),
    )
    monkeypatch.setattr(srv, "app", test_app)
    monkeypatch.setattr(srv, "db", fake_db)

    client = TestClient(test_app)
    res = client.post("/api/seed")
    assert res.status_code == 404
    assert all(getattr(r, "path", None) != "/api/seed" for r in test_app.router.routes)


# ── ARCH-01 Tests ──────────────────────────────────────────────────────────────

def test_arch01_background_runner_persists_to_background_jobs_across_restarts():
    import services.background_runner as runner

    fake_db = SimpleNamespace(background_jobs=_FakeCollection([]))

    async def _job(worker_db):
        await asyncio.sleep(0.02)
        return {"processed": 7}

    run_id, thread = runner.spawn_background_thread(
        _job,
        name="test_persist_job",
        target_db=fake_db,
    )
    assert run_id and thread is not None
    thread.join(timeout=3.0)

    # Record is present in sync memory AND persisted in db.background_jobs
    sync_status = runner.get_background_run_status(run_id)
    assert sync_status is not None
    assert sync_status["status"] == "completed"
    assert sync_status["result"] == {"processed": 7}

    persisted_docs = fake_db.background_jobs.docs
    assert len(persisted_docs) == 1
    doc = persisted_docs[0]
    assert doc["id"] == run_id
    assert doc["run_id"] == run_id
    assert doc["runner"] == "thread"
    # Critical: must NEVER use "pending" which is reserved for JobQueueService worker polling
    assert doc["status"] == "completed"
    assert doc["status"] != "pending"

    # Simulate server restart by clearing in-memory _RUN_HISTORY
    with runner._LOCK:
        runner._RUN_HISTORY.pop(run_id, None)
    assert runner.get_background_run_status(run_id) is None

    async def _query_after_restart():
        restored = await runner.get_background_run_status_async(run_id, target_db=fake_db)
        assert restored is not None
        assert restored["status"] == "completed"
        assert restored["result"] == {"processed": 7}

        listed = await runner.list_background_runs_async(target_db=fake_db, limit=10, name="test_persist_job")
        assert any(r["run_id"] == run_id for r in listed)

    asyncio.run(_query_after_restart())


def test_arch01_admin_and_backup_endpoints_read_persisted_runs(monkeypatch):
    import services.background_runner as runner
    import routers.admin as admin_router
    import routers.backup as backup_router

    run_id = "restart12345"
    fake_db = SimpleNamespace(
        background_jobs=_FakeCollection([
            {
                "id": run_id,
                "run_id": run_id,
                "name": "manual_cron:test",
                "runner": "thread",
                "status": "completed",
                "queued_at": "2026-12-13T00:00:00+00:00",
                "completed_at": "2026-12-13T00:00:02+00:00",
                "result": {"ok": True},
            }
        ])
    )
    monkeypatch.setattr(admin_router, "db", fake_db)
    monkeypatch.setattr(backup_router, "db", fake_db)

    admin_user = {"id": "adm-1", "role": "admin"}

    async def _run():
        cron_res = await admin_router.get_cron_run_status(run_id, current_user=admin_user)
        assert cron_res["status"] == "completed"
        backup_res = await backup_router.get_backup_run_status(run_id, current_user=admin_user)
        assert backup_res["status"] == "completed"

        with pytest.raises(HTTPException) as exc:
            await admin_router.get_cron_run_status("nonexistent_run", current_user=admin_user)
        assert exc.value.status_code == 404

    asyncio.run(_run())


# ── ARCH-02 Tests ──────────────────────────────────────────────────────────────

def test_arch02_backend_routers_modularized_and_preserve_route_ordering():
    import routers.operator as op_router
    import routers.admin as admin_router

    op_facade_lines = len((BACKEND_DIR / "routers" / "operator.py").read_text(encoding="utf-8").splitlines())
    adm_facade_lines = len((BACKEND_DIR / "routers" / "admin.py").read_text(encoding="utf-8").splitlines())
    assert op_facade_lines < 250
    assert adm_facade_lines < 250

    # Verify static routes are never shadowed by same-method parameterized {id} routes
    op_paths = [getattr(r, "path", "") for r in op_router.router.routes]
    assert op_paths.index("/operator/subscribers/search") < op_paths.index("/operator/subscribers/{subscriber_id}")
    assert op_paths.index("/operator/subscribers/deleted") < op_paths.index("/operator/subscribers/{subscriber_id}")
    assert op_paths.index("/operator/subscribers/sample-csv") < op_paths.index("/operator/subscribers/{subscriber_id}")
    assert op_paths.index("/operator/plans/sample-csv") < op_paths.index("/operator/plans/{plan_id}")
    assert op_paths.index("/operator/invoices/remind-all/preview") < op_paths.index("/operator/invoices/{invoice_id}")
    assert op_paths.index("/operator/invoices/remind-all") < op_paths.index("/operator/invoices/{invoice_id}")

    adm_method_paths = [
        (m, getattr(r, "path", ""))
        for r in admin_router.router.routes
        for m in (getattr(r, "methods", set()) or set())
    ]
    assert ("POST", "/admin/operators/create") in adm_method_paths
    assert ("POST", "/admin/operators/{operator_id}") not in adm_method_paths


def test_arch02_frontend_monoliths_extracted_to_components():
    settings_page = FRONTEND_DIR / "pages" / "admin" / "Settings.jsx"
    invoices_page = FRONTEND_DIR / "pages" / "operator" / "Invoices.jsx"
    assert len(settings_page.read_text(encoding="utf-8").splitlines()) < 1000
    assert len(invoices_page.read_text(encoding="utf-8").splitlines()) < 900

    settings_comps = sorted(p.name for p in (FRONTEND_DIR / "components" / "admin" / "settings").glob("*.jsx"))
    invoice_comps = sorted(p.name for p in (FRONTEND_DIR / "components" / "operator" / "invoices").glob("*.jsx"))
    assert len(settings_comps) == 8
    assert len(invoice_comps) == 5


def test_arch02_split_submodules_have_no_undefined_globals_and_send_notification_works(monkeypatch):
    import ast
    import builtins
    import routers.operator as op_router
    from models import SendNotificationRequest
    from starlette.requests import Request

    # 1. Verify no split router sub-module has undefined free variables (including inside f-strings)
    bi = set(dir(builtins)) | {"__name__", "__file__", "__doc__"}
    for folder in ("operator_modules", "admin_modules"):
        for mod_path in sorted((BACKEND_DIR / "routers" / folder).glob("*.py")):
            tree = ast.parse(mod_path.read_text(encoding="utf-8"))
            mod_binds = set(bi)
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    mod_binds.add(node.name)
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        mod_binds.add(a.asname or a.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    for a in node.names:
                        mod_binds.add(a.asname or a.name)
                elif isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            mod_binds.add(t.id)

            def _check_fn(fn_node, outer):
                local = set(outer)
                for a in fn_node.args.posonlyargs + fn_node.args.args + fn_node.args.kwonlyargs:
                    local.add(a.arg)
                if fn_node.args.vararg:
                    local.add(fn_node.args.vararg.arg)
                if fn_node.args.kwarg:
                    local.add(fn_node.args.kwarg.arg)

                def _decls(n):
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not fn_node:
                        local.add(n.name)
                        return
                    if isinstance(n, ast.ClassDef):
                        local.add(n.name)
                        return
                    if isinstance(n, ast.Import):
                        for a in n.names:
                            local.add(a.asname or a.name.split(".")[0])
                    elif isinstance(n, ast.ImportFrom):
                        for a in n.names:
                            local.add(a.asname or a.name)
                    elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                        local.add(n.id)
                    elif isinstance(n, ast.ExceptHandler) and n.name:
                        local.add(n.name)
                    elif isinstance(n, ast.comprehension):
                        for t in ast.walk(n.target):
                            if isinstance(t, ast.Name):
                                local.add(t.id)
                    for c in ast.iter_child_nodes(n):
                        _decls(c)

                def _loads(n, cur_local):
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not fn_node:
                        _check_fn(n, cur_local)
                        return
                    if isinstance(n, ast.Lambda):
                        lam_local = set(cur_local)
                        for a in n.args.posonlyargs + n.args.args + n.args.kwonlyargs:
                            lam_local.add(a.arg)
                        _loads(n.body, lam_local)
                        return
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                        assert n.id in cur_local, f"Undefined name {n.id!r} in {mod_path.name}:{n.lineno}"
                    for c in ast.iter_child_nodes(n):
                        _loads(c, cur_local)

                _decls(fn_node)
                _loads(fn_node, local)

            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _check_fn(node, mod_binds)

    # 2. Verify send_whatsapp_notification formats WHATSAPP_SEND_COST cleanly on both insufficient & success paths
    import services.whatsapp_service as wa_mod

    wallet_state = {"balance": 0.25}

    async def fake_get_wallet(_op_id):
        return {"operator_id": _op_id, "balance": wallet_state["balance"]}

    async def fake_deduct(_op_id, amount, _desc, reference_id=None):
        wallet_state["balance"] = round(wallet_state["balance"] - amount, 2)
        return wallet_state["balance"], False

    async def fake_wa_cfg():
        return {"phone_number_id": "123", "access_token": "tok"}

    async def fake_wa_tpl():
        return {}

    async def fake_send_inv(self, **_k):
        return {"messages": [{"id": "wamid.1"}], "contacts": [{"wa_id": "919999999999"}]}

    async def fake_log_wa(*_a, **_k):
        return None

    fake_db = SimpleNamespace(
        invoices=_FakeCollection([
            {
                "id": "inv-wa1",
                "invoice_number": "EBILL-WA1",
                "operator_id": "op1",
                "subscriber_id": "sub1",
                "final_amount": 500.0,
                "status": "pending",
                "due_date": "2026-12-20T00:00:00+00:00",
                "deleted_at": None,
            }
        ]),
        subscribers=_FakeCollection([
            {"id": "sub1", "name": "Alice", "whatsapp_number": "919999999999", "operator_id": "op1", "deleted_at": None}
        ]),
        global_settings=_FakeCollection([]),
        whatsapp_templates=_FakeCollection([]),
    )

    monkeypatch.setattr(op_router, "db", fake_db)
    monkeypatch.setattr(op_router, "get_or_create_wallet", fake_get_wallet)
    monkeypatch.setattr(op_router, "deduct_wallet", fake_deduct)
    monkeypatch.setattr(op_router, "_get_platform_whatsapp_config", fake_wa_cfg)
    monkeypatch.setattr(op_router, "_get_whatsapp_template_settings", fake_wa_tpl)
    monkeypatch.setattr(wa_mod.WhatsAppService, "send_invoice_notification", fake_send_inv)
    monkeypatch.setattr(wa_mod, "log_whatsapp_message", fake_log_wa)

    req = Request({"type": "http", "headers": []})
    op_user = {"id": "u1", "role": "operator", "operator_id": "op1"}
    payload = SendNotificationRequest(invoice_id="inv-wa1", notification_type="invoice")

    async def _run():
        with pytest.raises(HTTPException) as exc:
            await op_router.send_whatsapp_notification(payload, req, current_user=op_user)
        assert exc.value.status_code == 402
        assert "0.5" in exc.value.detail

        wallet_state["balance"] = 10.0
        res = await op_router.send_whatsapp_notification(payload, req, current_user=op_user)
        assert res["success"] is True
        assert res["wallet_balance"] == 9.5

    asyncio.run(_run())
