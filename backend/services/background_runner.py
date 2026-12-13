"""Background daemon-thread runner with isolated event loops and Motor DB clients."""

import asyncio
import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Optional

from database import _ScopedDBProxy, _scoped_db, create_isolated_db

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_ACTIVE_KEYS: set[str] = set()
_RUN_HISTORY: dict[str, dict[str, Any]] = {}
_MAX_HISTORY = 100


def _serialize_for_mongo(value: Any, _depth: int = 0) -> Any:
    """Recursively convert values into BSON/JSON-safe structures for background_jobs persistence."""
    if _depth > 6:
        return str(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _serialize_for_mongo(v, _depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_serialize_for_mongo(v, _depth + 1) for v in value]
    return str(value)


def _record_run(run_id: str, **updates) -> dict[str, Any]:
    with _LOCK:
        entry = _RUN_HISTORY.setdefault(run_id, {"run_id": run_id, "id": run_id, "runner": "thread"})
        entry.update(updates)
        if len(_RUN_HISTORY) > _MAX_HISTORY:
            oldest_key = next(iter(_RUN_HISTORY))
            _RUN_HISTORY.pop(oldest_key, None)
        return dict(entry)


async def _persist_run(target_db: Any, run_id: str, entry: dict[str, Any]) -> None:
    """Persist a thread run record into MongoDB background_jobs (survives restarts)."""
    if target_db is None or not hasattr(target_db, "background_jobs"):
        return
    try:
        doc = _serialize_for_mongo(entry)
        doc["id"] = run_id
        doc["run_id"] = run_id
        doc["runner"] = "thread"
        doc.setdefault("type", f"thread:{doc.get('name') or 'task'}")
        doc.setdefault("created_at", doc.get("queued_at") or datetime.now(timezone.utc).isoformat())
        doc["updated_at"] = datetime.now(timezone.utc).isoformat()
        await target_db.background_jobs.update_one(
            {"id": run_id},
            {"$set": doc},
            upsert=True,
        )
    except Exception:
        logger.warning("Failed to persist background run '%s' to background_jobs", run_id, exc_info=True)


def get_background_run_status(run_id: str) -> Optional[dict[str, Any]]:
    """Return a copy of the tracked status dict for a background run from memory, if present."""
    with _LOCK:
        entry = _RUN_HISTORY.get(run_id)
        return dict(entry) if entry else None


async def get_background_run_status_async(
    run_id: str,
    target_db: Any = None,
) -> Optional[dict[str, Any]]:
    """Return background run status from memory, falling back to MongoDB background_jobs."""
    in_memory = get_background_run_status(run_id)
    if in_memory:
        return in_memory

    tdb = target_db
    if tdb is None:
        from database import db as default_db
        tdb = default_db
    if tdb is None or not hasattr(tdb, "background_jobs"):
        return None
    try:
        doc = await tdb.background_jobs.find_one(
            {"$or": [{"id": run_id}, {"run_id": run_id}], "runner": "thread"},
            {"_id": 0},
        )
        return dict(doc) if doc else None
    except Exception:
        logger.warning("Failed to query persisted background run '%s'", run_id, exc_info=True)
        return None


async def list_background_runs_async(
    target_db: Any = None,
    *,
    limit: int = 50,
    name: Optional[str] = None,
) -> list[dict[str, Any]]:
    """List recent thread background runs across memory and persisted MongoDB history."""
    merged: dict[str, dict[str, Any]] = {}
    tdb = target_db
    if tdb is None:
        from database import db as default_db
        tdb = default_db
    if tdb is not None and hasattr(tdb, "background_jobs"):
        try:
            query: dict[str, Any] = {"runner": "thread"}
            if name:
                query["name"] = name
            cursor = (
                tdb.background_jobs.find(query, {"_id": 0})
                .sort("queued_at", -1)
                .limit(limit)
            )
            docs = await cursor.to_list(length=limit)
            for doc in docs:
                rid = doc.get("run_id") or doc.get("id")
                if rid:
                    merged[rid] = dict(doc)
        except Exception:
            logger.warning("Failed to list persisted background runs", exc_info=True)

    with _LOCK:
        for rid, entry in _RUN_HISTORY.items():
            if name and entry.get("name") != name:
                continue
            merged[rid] = dict(entry)

    items = sorted(
        merged.values(),
        key=lambda d: d.get("queued_at") or d.get("started_at") or "",
        reverse=True,
    )
    return items[:limit]


def spawn_background_thread(
    coro_factory: Callable[[Any], Coroutine[Any, Any, Any]],
    *,
    name: str,
    target_db: Any = None,
    prevent_overlap: bool = False,
    on_error: Optional[Callable[[Any, Exception], Coroutine[Any, Any, Any]]] = None,
) -> tuple[str, Optional[threading.Thread]]:
    """
    Execute an async coroutine factory on a dedicated daemon worker thread with
    its own event loop and (for live Motor) an isolated Motor client/DB handle.

    Returns `(run_id, thread)`. When `prevent_overlap=True` and a run with the same
    `name` is already active, returns `("", None)` without spawning another thread.
    """
    if prevent_overlap:
        with _LOCK:
            if name in _ACTIVE_KEYS:
                logger.info("Skipping overlapping background task '%s' (already running)", name)
                return "", None
            _ACTIVE_KEYS.add(name)

    run_id = uuid.uuid4().hex[:12]
    _record_run(
        run_id,
        name=name,
        status="queued",
        queued_at=datetime.now(timezone.utc).isoformat(),
        started_at=None,
        completed_at=None,
        error=None,
    )

    use_isolated_motor = target_db is None or isinstance(target_db, _ScopedDBProxy)

    def _worker():
        running_snapshot = _record_run(
            run_id,
            status="running",
            started_at=datetime.now(timezone.utc).isoformat(),
            thread_name=threading.current_thread().name,
        )

        async def _execute():
            thread_client = None
            worker_db = target_db
            if use_isolated_motor:
                thread_client, worker_db = create_isolated_db()
            token = _scoped_db.set(worker_db)
            try:
                await _persist_run(worker_db, run_id, running_snapshot)
                result = await coro_factory(worker_db)
                completed_snapshot = _record_run(
                    run_id,
                    status="completed",
                    completed_at=datetime.now(timezone.utc).isoformat(),
                    result=result,
                )
                await _persist_run(worker_db, run_id, completed_snapshot)
            except Exception as exc:
                logger.exception("Background task '%s' (run_id=%s) failed", name, run_id)
                failed_snapshot = _record_run(
                    run_id,
                    status="failed",
                    completed_at=datetime.now(timezone.utc).isoformat(),
                    error=str(exc),
                )
                await _persist_run(worker_db, run_id, failed_snapshot)
                if on_error is not None:
                    try:
                        await on_error(worker_db, exc)
                    except Exception:
                        logger.warning("Background error handler failed for '%s'", name, exc_info=True)
            finally:
                _scoped_db.reset(token)
                if thread_client is not None:
                    thread_client.close()

        try:
            asyncio.run(_execute())
        finally:
            if prevent_overlap:
                with _LOCK:
                    _ACTIVE_KEYS.discard(name)

    thread = threading.Thread(
        target=_worker,
        name=f"bg-{name}-{run_id[:6]}",
        daemon=True,
    )
    thread.start()
    return run_id, thread
