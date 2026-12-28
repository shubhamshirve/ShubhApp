"""
Multi-Tenant ISP/Cable Billing Platform — FastAPI entry point.

Modules:
  database.py              — MongoDB connection (db)
  config.py                — JWT & app constants
  models.py                — All Pydantic schemas
  utils.py                 — ID generation, password hashing, JWT helpers
  dependencies.py          — FastAPI dependency functions (auth guards)
  audit.py                 — Audit-log helper
  error_logger.py          — Centralized error logging to DB
  routers/
    auth.py                — /api/auth/*
    admin.py               — /api/admin/*
    operator.py            — /api/operator/*
    webhooks.py            — /api/webhooks/*
    backup.py              — /api/backup/*
    public.py              — /api/public/* (invoice view, payment)
    wallet.py              — /api/admin/wallets & shared wallet helpers
    support.py             — /api/support/*
  services/
    cron_service.py        — Auto invoice, reminders, wallet checks
    whatsapp_service.py    — WhatsApp Cloud API + message logging
    email_service.py       — Resend + SMTP fallback
    razorpay_service.py    — Razorpay payment links & webhooks
    pdf_service.py         — Invoice PDF generation
    invoice_view_service.py — Invoice rendering helpers
    job_queue_service.py   — Background task queue
    env_service.py         — DB-backed environment settings
    scheduler_settings.py  — Cron schedule configuration
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from starlette.middleware.cors import CORSMiddleware
from collections import defaultdict, deque
import logging
import math
import threading
import time
import traceback
from pathlib import Path

import config as app_config
from database import db, close_db
from routers.auth import router as auth_router
from routers.admin import router as admin_router
from routers.operator import router as operator_router
from routers.webhooks import router as webhooks_router
from routers.backup import router as backup_router, _do_backup, _purge_old_backups
from routers.public import router as public_router
from routers.wallet import router as wallet_router
from routers.support import router as support_router
from services.global_settings_store import get_global_settings_doc
from services.scheduler_settings import merge_cron_schedule_settings, split_cron_time
from services.job_queue_service import JobQueueService
from services.background_runner import spawn_background_thread
from config import API_VERSION, API_DOCS_ENABLED, LOG_LEVEL, IS_PRODUCTION

# ── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

if IS_PRODUCTION:
    logger.info("🚀 Running in PRODUCTION mode")
else:
    logger.info("🔧 Running in DEVELOPMENT mode")


def _ensure_env_files():
    """
    .env file creation is now handled by docker/init-env.sh during container initialization.
    This function remains for backward compatibility but is no longer needed.
    """
    pass

# ── App & routers ───────────────────────────────────────────────────────────
app = FastAPI(
    title="Multi-Tenant SaaS Billing Platform",
    version=API_VERSION,
    docs_url="/docs" if API_DOCS_ENABLED else None,
    redoc_url="/redoc" if API_DOCS_ENABLED else None,
    openapi_url="/openapi.json" if API_DOCS_ENABLED else None,
)

_AUTH_RATE_LIMIT_PATHS = {
    "/api/auth/login",
    "/api/auth/register-init",
    "/api/auth/verify-otp",
    "/api/auth/resend-otp",
    "/api/auth/forgot-password",
    "/api/auth/verify-recovery-otp",
    "/api/auth/reset-password",
}


class _SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window rate limiter keyed by (ip, bucket)."""

    def __init__(self, window_seconds: int = 60):
        self.window_seconds = window_seconds
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_prune = time.monotonic()

    def check(self, key: tuple[str, str], limit: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if now - self._last_prune > self.window_seconds * 5:
                stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
                self._last_prune = now

            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(math.ceil(dq[0] + self.window_seconds - now)))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._buckets.clear()


_rate_limiter = _SlidingWindowRateLimiter(window_seconds=60)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def security_controls_middleware(request: Request, call_next):
    """Enforce config-driven request size caps (MAX_JSON_SIZE / MAX_UPLOAD_SIZE) and rate limiting."""
    path = request.url.path
    if request.method in ("POST", "PUT", "PATCH"):
        content_type = (request.headers.get("content-type") or "").lower()
        is_multipart = "multipart/form-data" in content_type
        max_bytes = app_config.MAX_UPLOAD_SIZE if is_multipart else app_config.MAX_JSON_SIZE
        cl_header = request.headers.get("content-length")
        if cl_header is not None:
            try:
                content_length = int(cl_header)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header"})
            if content_length > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request payload too large (max {max_bytes // (1024 * 1024)} MB)"},
                )
        elif not is_multipart:
            body = await request.body()
            if len(body) > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request payload too large (max {max_bytes // (1024 * 1024)} MB)"},
                )

    if (
        app_config.RATE_LIMIT_ENABLED
        and request.method != "OPTIONS"
        and path.startswith("/api")
        and path != "/api/health"
        and not path.startswith("/api/webhooks/")
        and not path.startswith("/api/uploads/")
    ):
        client_ip = _extract_client_ip(request)
        base_limit = max(1, int(app_config.RATE_LIMIT_REQUESTS_PER_MINUTE))
        if path in _AUTH_RATE_LIMIT_PATHS:
            bucket = "auth"
            limit = min(20, base_limit)
        else:
            bucket = "api"
            limit = base_limit
        allowed, retry_after = _rate_limiter.check((client_ip, bucket), limit)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again later."},
                headers={"Retry-After": str(retry_after)},
            )

    if (
        request.method in ("POST", "PUT", "PATCH", "DELETE")
        and path.startswith("/api")
        and path not in ("/api/auth/login", "/api/auth/logout")
    ):
        token = request.cookies.get("access_token")
        if not token:
            auth_hdr = request.headers.get("authorization") or ""
            if auth_hdr.lower().startswith("bearer "):
                token = auth_hdr[7:].strip()
        if token:
            try:
                from utils import decode_token
                payload = decode_token(token)
                sub_id = payload.get("sub")
                if sub_id:
                    user_row = await db.users.find_one(
                        {"id": sub_id, "deleted_at": None},
                        {"_id": 0, "is_demo": 1},
                    )
                    if user_row and user_row.get("is_demo"):
                        return JSONResponse(
                            status_code=403,
                            content={"detail": "Edits not possible in Demo Account"},
                        )
            except Exception:
                pass

    return await call_next(request)

app.include_router(auth_router,      prefix="/api")
app.include_router(admin_router,     prefix="/api")
app.include_router(operator_router,  prefix="/api")
app.include_router(webhooks_router,  prefix="/api")
app.include_router(backup_router,    prefix="/api")
app.include_router(public_router,    prefix="/api")
app.include_router(wallet_router,    prefix="/api")
app.include_router(support_router,   prefix="/api")


def _upload_search_dirs() -> list[Path]:
    """Search for uploaded files in multiple locations for backward compatibility."""
    backend_dir = Path(__file__).resolve().parent
    root_dir = backend_dir.parent
    return [
        root_dir / "uploads",  # Primary: root-level uploads directory
        backend_dir / "uploads",  # Secondary: backend uploads directory
        root_dir / "frontend" / "public" / "uploads",  # Tertiary: legacy frontend public uploads
        Path("/app/uploads"),  # Docker: primary
        Path("/app/frontend/public/uploads"),  # Docker: legacy
        Path("/frontend/public/uploads"),  # Docker: alternate
    ]


async def _get_uploaded_file(filename: str):
    safe_name = Path(filename).name
    for base_dir in _upload_search_dirs():
        candidate = (base_dir / safe_name).resolve()
        if candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
    raise HTTPException(status_code=404, detail="Upload not found")


@app.get("/uploads/{filename:path}")
async def get_uploaded_file(filename: str):
    return await _get_uploaded_file(filename)


@app.get("/api/uploads/{filename:path}")
async def get_uploaded_file_legacy(filename: str):
    return await _get_uploaded_file(filename)

# ── CORS ────────────────────────────────────────────────────────────────────
from config import CORS_ORIGINS_LIST

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=CORS_ORIGINS_LIST,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Error Logging Middleware ─────────────────────────────────────────────────
@app.middleware("http")
async def error_logging_middleware(request: Request, call_next):
    """Capture and log all 4xx/5xx errors to error_logs collection."""
    try:
        response = await call_next(request)
        # Log server errors (5xx) from middleware
        if response.status_code >= 500:
            from error_logger import log_error
            await log_error(
                error_type="server_error",
                message=f"Server error {response.status_code} on {request.method} {request.url.path}",
                module="middleware",
                endpoint=request.url.path,
                request_method=request.method,
                request_path=str(request.url.path),
                status_code=response.status_code,
                ip_address=request.client.host if request.client else "",
            )
        return response
    except Exception as exc:
        from error_logger import log_error
        await log_error(
            error_type="unhandled_exception",
            message=str(exc),
            module="middleware",
            endpoint=request.url.path,
            request_method=request.method,
            request_path=str(request.url.path),
            status_code=500,
            stack_trace=traceback.format_exc(),
            ip_address=request.client.host if request.client else "",
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ── Misc endpoints ──────────────────────────────────────────────────────────

# Log explicit HTTPExceptions (4xx client errors) for visibility
from fastapi.exceptions import RequestValidationError
from fastapi import HTTPException as FastAPIHTTPException


@app.exception_handler(FastAPIHTTPException)
async def http_exception_handler(request: Request, exc: FastAPIHTTPException):
    """Log 4xx and 5xx HTTPExceptions to error_logs."""
    # Skip 401 unauthorized (auth failures are normal) and OPTIONS preflight
    if exc.status_code >= 400 and exc.status_code != 401 and request.method != "OPTIONS":
        try:
            from error_logger import log_error
            severity = "client_error" if exc.status_code < 500 else "server_error"
            await log_error(
                error_type=severity,
                message=str(exc.detail),
                module="http_exception",
                endpoint=request.url.path,
                request_method=request.method,
                request_path=str(request.url.path),
                status_code=exc.status_code,
                ip_address=request.client.host if request.client else "",
            )
        except Exception:
            pass
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Log validation errors."""
    try:
        from error_logger import log_error
        await log_error(
            error_type="validation_error",
            message=str(exc.errors()),
            module="request_validation",
            endpoint=request.url.path,
            request_method=request.method,
            request_path=str(request.url.path),
            status_code=422,
            ip_address=request.client.host if request.client else "",
        )
    except Exception:
        pass
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "service": "E-Bill - ISP & Cable Billing Solutions"}


def _remove_seed_route(app_instance=None) -> bool:
    """Unregister POST /api/seed once an admin user exists in the database."""
    target_app = app_instance or app
    before = len(target_app.router.routes)
    target_app.router.routes[:] = [
        r for r in target_app.router.routes
        if getattr(r, "path", None) != "/api/seed"
    ]
    removed = len(target_app.router.routes) != before
    if removed:
        target_app.openapi_schema = None
        logger.info("SEC-03: Removed /api/seed endpoint because an admin user exists.")
    return removed


async def ensure_seed_route_state(app_instance=None, target_db=None) -> bool:
    """Remove /api/seed if an active admin exists in MongoDB. Returns True if removed."""
    active_db = target_db or db
    try:
        admin_exists = await active_db.users.find_one(
            {"role": "admin", "deleted_at": None},
            {"_id": 1},
        )
    except Exception as exc:
        logger.warning(f"SEC-03: Could not inspect admin seed state: {exc}")
        return False
    if admin_exists:
        _remove_seed_route(app_instance or app)
        return True
    return False


@app.post("/api/seed")
async def seed_data():
    """Seed initial admin, addons, and default SaaS plans (auto-removed once admin exists)."""
    from fastapi import HTTPException
    if await ensure_seed_route_state(app, db):
        raise HTTPException(status_code=404, detail="Not Found")

    _ensure_env_files()
    from utils import generate_id, hash_password
    from datetime import datetime, timezone

    seeded = []
    now = datetime.now(timezone.utc)

    # Admin user
    if not await db.users.find_one({"role": "admin", "deleted_at": None}):
        admin_user = {
            "id": generate_id(), "email": "admin@saas.com", "name": "Super Admin",
            "phone": "9999999999", "password": hash_password("admin123"),
            "role": "admin", "operator_id": None, "status": "active",
            "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None
        }
        await db.users.insert_one(admin_user)
        seeded.append("admin_user")

    # Required addons
    required_addons = [
        {"code": "audit_log",              "name": "Audit Logs",               "price": 100, "description": "Full audit trail of all user actions"},
        {"code": "payment_gateway",        "name": "Payment Gateway",          "price": 100, "description": "Collect online payments from subscribers (platform or own Razorpay/Cashfree credentials)"},
        {"code": "announcement",           "name": "Announcements",            "price": 100, "description": "Send bulk announcements (max 3/day)"},
        {"code": "whatsapp_notifications", "name": "WhatsApp Notifications",   "price": 100, "description": "Send WhatsApp invoices, reminders and notifications to subscribers"},
        {"code": "staff_management",       "name": "Staff Management",         "price": 100, "description": "Allow up to 5 staff members for your account"},
    ]
    for addon_data in required_addons:
        existing = await db.addons.find_one({"code": addon_data["code"], "deleted_at": None})
        if not existing:
            await db.addons.insert_one({
                "id": generate_id(), **addon_data,
                "status": "active", "created_at": now.isoformat(), "deleted_at": None
            })
            seeded.append(f"addon:{addon_data['code']}")

    # SaaS Plans — only seed if none exist
    if not await db.saas_plans.find_one({"deleted_at": None}):
        plans = [
            {"id": generate_id(), "name": "Basic", "monthly_price": 500, "per_invoice_price": 10.0,
             "max_subscribers": 200, "max_staff": 0, "trial_enabled": False, "trial_days": 0,
             "gst_applicable": True, "included_addons": [],
             "status": "active", "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None},
            {"id": generate_id(), "name": "Pro", "monthly_price": 2500, "per_invoice_price": 10.0,
             "max_subscribers": 1000, "max_staff": 5, "trial_enabled": False, "trial_days": 0,
             "gst_applicable": True, "included_addons": [],
             "status": "active", "created_at": now.isoformat(), "updated_at": now.isoformat(), "deleted_at": None},
        ]
        await db.saas_plans.insert_many(plans)
        seeded.append("saas_plans")

    # Migrate: Add per_invoice_price to existing plans that don't have it
    await db.saas_plans.update_many(
        {"per_invoice_price": {"$exists": False}},
        {"$set": {"per_invoice_price": 10.0}}
    )

    # Migrate: replace payment_reminder with whatsapp_notifications in all existing data
    # Update SaaS plans
    await db.saas_plans.update_many(
        {"included_addons": "payment_reminder"},
        {"$addToSet": {"included_addons": "whatsapp_notifications"}}
    )
    await db.saas_plans.update_many(
        {"included_addons": "payment_reminder"},
        {"$pull": {"included_addons": "payment_reminder"}}
    )
    # Update operators
    await db.operators.update_many(
        {"active_addons": "payment_reminder"},
        {"$addToSet": {"active_addons": "whatsapp_notifications"}}
    )
    await db.operators.update_many(
        {"active_addons": "payment_reminder"},
        {"$pull": {"active_addons": "payment_reminder"}}
    )

    if not seeded:
        return {"message": "Data already seeded (migration applied)"}

    await ensure_seed_route_state(app, db)
    return {
        "message": "Data seeded successfully",
        "seeded": seeded,
        "admin_email": "admin@saas.com",
        "admin_password": "admin123"
    }


# ── Shutdown ────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup_event():
    """Start scheduled jobs and ensure DB indexes exist."""
    from database import ensure_indexes
    await ensure_indexes(db)
    await ensure_seed_route_state(app, db)

    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
    from services.cron_service import (
        run_daily_invoice_generation,
        run_daily_reminder_processing,
        run_daily_expiry_check,
        run_daily_wallet_check,
        run_daily_operator_report,
        run_daily_overdue_check,
        run_daily_whatsapp_log_cleanup,
        run_daily_audit_log_cleanup,
        run_daily_monthly_estimates,
        run_daily_staff_salary_sync,
    )

    try:
        from services.invoice_helpers import sync_overdue_invoices
        updated_overdue = await sync_overdue_invoices(db)
        if updated_overdue:
            logger.info("Startup overdue sync marked %d invoice(s) as overdue", updated_overdue)
    except Exception as overdue_err:
        logger.warning("Startup overdue sync warning (non-fatal): %s", overdue_err)

    try:
        from services.background_runner import spawn_background_thread
        spawn_background_thread(
            lambda wdb: run_daily_whatsapp_log_cleanup(wdb),
            name="startup_whatsapp_log_cleanup",
            target_db=db,
            prevent_overlap=True,
        )
        spawn_background_thread(
            lambda wdb: run_daily_audit_log_cleanup(wdb),
            name="startup_audit_log_cleanup",
            target_db=db,
            prevent_overlap=True,
        )
    except Exception as wa_cleanup_err:
        logger.warning("Startup log cleanup scheduling warning (non-fatal): %s", wa_cleanup_err)

    async def run_daily_backup_job():
        from services.cron_service import log_cron_execution
        try:
            await _do_backup("auto")
            await log_cron_execution(db, "daily_backup", "success", {"type": "auto"})
        except Exception as backup_err:
            await log_cron_execution(db, "daily_backup", "failed", {}, error=str(backup_err))
            raise
        # Auto-purge backups older than BACKUP_RETENTION_DAYS (default 30)
        try:
            from routers.backup import BACKUP_RETENTION_DAYS
            purge_result = await _purge_old_backups(BACKUP_RETENTION_DAYS)
            if purge_result["purged_count"]:
                logger.info(
                    f"Auto-purge: removed {purge_result['purged_count']} backups "
                    f"older than {BACKUP_RETENTION_DAYS} days"
                )
        except Exception as purge_err:
            logger.warning(f"Auto-purge failed (non-critical): {purge_err}")

    def scheduler_listener(event):
        import asyncio
        job_id = event.job_id
        if event.exception:
            logger.exception("Scheduled job '%s' failed", job_id, exc_info=event.exception)
            # Log failure to audit logs
            async def _log_failure():
                try:
                    from services.cron_service import log_cron_execution
                    await log_cron_execution(db, job_id, "failed", {}, error=str(event.exception))
                except Exception as _e:
                    logger.warning(f"Failed to write cron failure audit log: {_e}")
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.ensure_future(_log_failure())
            except Exception:
                pass
        else:
            logger.info("Scheduled job '%s' completed successfully", job_id)

    platform_settings = await get_global_settings_doc({"type": "platform"}, {"_id": 0}) or {}
    schedule = merge_cron_schedule_settings(platform_settings)

    backup_hour, backup_minute = split_cron_time(schedule["cron_backup_time"])
    expiry_hour, expiry_minute = split_cron_time(schedule["cron_expiry_time"])
    invoice_hour, invoice_minute = split_cron_time(schedule["cron_invoice_time"])
    wallet_hour, wallet_minute = split_cron_time(schedule["cron_wallet_time"])
    reminder_hour, reminder_minute = split_cron_time(schedule["cron_reminder_time"])
    report_hour, report_minute = split_cron_time(schedule.get("cron_daily_report_time", "09:30"))

    scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
    scheduler.add_listener(scheduler_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)

    async def _bg_cron_error(worker_db, exc: Exception, job_id: str):
        try:
            from services.cron_service import log_cron_execution
            await log_cron_execution(worker_db, job_id, "failed", {}, error=str(exc))
        except Exception as _e:
            logger.warning(f"Failed to write cron failure audit log for {job_id}: {_e}")

    def _run_scheduled_in_background(job_id: str, runner):
        """Return an async trigger that immediately offloads a scheduled job to a daemon thread."""
        async def _trigger():
            spawn_background_thread(
                runner,
                name=f"sched-{job_id}",
                target_db=db,
                prevent_overlap=True,
                on_error=lambda wdb, exc: _bg_cron_error(wdb, exc, job_id),
            )
        return _trigger

    # Daily auto-backup at 03:00 IST (runs in daemon thread so gzip/json dump never blocks event loop)
    scheduler.add_job(
        _run_scheduled_in_background("daily_backup", lambda _wdb: run_daily_backup_job()),
        "cron",
        hour=backup_hour,
        minute=backup_minute,
        id="daily_backup",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily auto-invoice generation at 08:00 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_invoices", run_daily_invoice_generation),
        "cron",
        hour=invoice_hour,
        minute=invoice_minute,
        id="daily_invoices",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily scheduled reminder processing at 10:00 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_reminders", run_daily_reminder_processing),
        "cron",
        hour=reminder_hour,
        minute=reminder_minute,
        id="daily_reminders",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily subscription expiry check at 00:05 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_expiry", run_daily_expiry_check),
        "cron",
        hour=expiry_hour,
        minute=expiry_minute,
        id="daily_expiry",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily overdue invoice transition at 00:10 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_overdue_check", run_daily_overdue_check),
        "cron",
        hour=0,
        minute=10,
        id="daily_overdue_check",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily wallet balance check at 09:00 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_wallet_check", run_daily_wallet_check),
        "cron",
        hour=wallet_hour,
        minute=wallet_minute,
        id="daily_wallet_check",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Background job processor - runs every 30 seconds in a daemon thread
    scheduler.add_job(
        _run_scheduled_in_background("process_background_jobs", lambda _wdb: JobQueueService.process_next_job()),
        "interval",
        seconds=30,
        id="process_background_jobs",
        coalesce=True,
        misfire_grace_time=60,
    )

    # Daily operator report at 09:30 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_operator_report", run_daily_operator_report),
        "cron",
        hour=report_hour,
        minute=report_minute,
        id="daily_operator_report",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily WhatsApp log retention cleanup (purge logs older than 3 months) at 03:15 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_whatsapp_log_cleanup", run_daily_whatsapp_log_cleanup),
        "cron",
        hour=3,
        minute=15,
        id="daily_whatsapp_log_cleanup",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily audit log retention cleanup (purge logs older than 3 months) at 03:25 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_audit_log_cleanup", run_daily_audit_log_cleanup),
        "cron",
        hour=3,
        minute=25,
        id="daily_audit_log_cleanup",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily operator monthly estimates cache refresh at 00:15 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_monthly_estimates", run_daily_monthly_estimates),
        "cron",
        hour=0,
        minute=15,
        id="daily_monthly_estimates",
        coalesce=True,
        misfire_grace_time=3600,
    )

    # Daily staff monthly salary sync at 00:20 IST
    scheduler.add_job(
        _run_scheduled_in_background("daily_staff_salary_sync", run_daily_staff_salary_sync),
        "cron",
        hour=0,
        minute=20,
        id="daily_staff_salary_sync",
        coalesce=True,
        misfire_grace_time=3600,
    )

    scheduler.start()
    app.state.scheduler = scheduler
    for job in scheduler.get_jobs():
        logger.info("Scheduled job registered: id=%s next_run=%s", job.id, job.next_run_time)
    logger.info(
        "Scheduled jobs started (Asia/Kolkata IST): backup(%s), expiry(%s), invoices(%s), reminders(%s), wallet_check(%s)",
        schedule["cron_backup_time"],
        schedule["cron_expiry_time"],
        schedule["cron_invoice_time"],
        schedule["cron_reminder_time"],
        schedule["cron_wallet_time"],
    )


@app.on_event("shutdown")
async def shutdown_db_client():
    if hasattr(app.state, "scheduler"):
        app.state.scheduler.shutdown()
    await close_db()
