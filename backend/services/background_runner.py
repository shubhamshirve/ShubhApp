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


def _record_run(run_id: str, **updates) -> None:
    with _LOCK:
        entry = _RUN_HISTORY.setdefault(run_id, {"run_id": run_id})
        entry.update(updates)
        if len(_RUN_HISTORY) > _MAX_HISTORY:
            oldest_key = next(iter(_RUN_HISTORY))
            _RUN_HISTORY.pop(oldest_key, None)


def get_background_run_status(run_id: str) -> Optional[dict[str, Any]]:
    """Return a copy of the tracked status dict for a background run, if present."""
    with _LOCK:
        entry = _RUN_HISTORY.get(run_id)
        return dict(entry) if entry else None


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
        _record_run(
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
                result = await coro_factory(worker_db)
                _record_run(
                    run_id,
                    status="completed",
                    completed_at=datetime.now(timezone.utc).isoformat(),
                    result=result,
                )
            except Exception as exc:
                logger.exception("Background task '%s' (run_id=%s) failed", name, run_id)
                _record_run(
                    run_id,
                    status="failed",
                    completed_at=datetime.now(timezone.utc).isoformat(),
                    error=str(exc),
                )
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
