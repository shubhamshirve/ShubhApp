"""Admin global, reminder, landing page, email, security, env, and health settings."""
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Request, Response
from datetime import datetime, timezone, timedelta
from typing import List, Optional
import os
import uuid

from models import (
    SaaSPlanCreate, SaaSPlanResponse,
    OperatorResponse, OperatorUpdate, AdminOperatorCreate, ExtendSubscriptionRequest,
    GlobalSettingsUpdate, AdminPaymentGatewayConfig,
    AddonCreate, AuditLogResponse,
    WhatsAppConfig, WhatsAppTemplateSettings, WhatsAppTestMessage,
    WhatsAppTemplateTestRequest, SystemResetOTPRequest,
    DiscountCodeCreate, DiscountCodeResponse,
    WhatsAppTemplateCreate, WhatsAppTemplateUpdate,
    ReminderSettingsUpdate, EmailSettingsUpdate, EmailTestRequest,
    SecuritySettingsUpdate, SecuritySettingsResponse,
    EnvSettingsUpdate, AdminEnvSettingsResponse,
)
from sanitization import SanitizedModel, sanitize_filename
from services.scheduler_settings import DEFAULT_CRON_SCHEDULES, merge_cron_schedule_settings, split_cron_time
from services.email_service import EmailServiceError, get_email_providers_async
from routers._module_proxy import ModuleFacadeProxy

router = APIRouter()
_adm = ModuleFacadeProxy("routers.admin")

# ─── Settings ────────────────────────────────────────────────────────────────

@router.get("/settings")
async def get_global_settings(current_user: dict = Depends(_adm.require_admin)):
    settings = await _adm.get_global_settings_doc({"type": "platform"}, {"_id": 0})
    if not settings:
        return {
            "active_payment_gateway": "razorpay",
            "enabled_payment_gateways": ["razorpay", "cashfree", "phonepe"],
            "notification_enabled": True,
            "auto_invoice_days_before": 3, "late_fee_percentage": 0, "gst_rate": 18,
            "gst_enabled_on_saas_plans": True,
            "gst_enabled_on_wallet_topup": True,
            "referral_discount_percent": 10,
            "referral_discount_max_amount": 500,
            "referral_reward_percent": 5,
            "referral_reward_valid_days": 90,
            "maintenance_mode": False,
            "maintenance_message": "The app is under maintenance. Updates and automation are temporarily paused.",
            "session_timeout_hours": 24.0,
            "welcome_modal_enabled": False,
            "welcome_modal_title": "Welcome to E-Bill",
            "welcome_modal_content": None,
            "welcome_modal_show_for": "all",
            "welcome_modal_version": 1,
            "cron_daily_report_time": "09:30",
            **DEFAULT_CRON_SCHEDULES,
        }
    default_enabled = settings.get("enabled_payment_gateways")
    if not isinstance(default_enabled, list) or len(default_enabled) == 0:
        fallback_gw = settings.get("active_payment_gateway") or "razorpay"
        default_enabled = ["razorpay", "cashfree", "phonepe"] if fallback_gw == "all" else [fallback_gw]
    return {
        "gst_enabled_on_saas_plans": True,
        "gst_enabled_on_wallet_topup": True,
        "enabled_payment_gateways": default_enabled,
        **settings,
        **merge_cron_schedule_settings(settings),
    }


@router.get("/welcome-modal")
async def get_welcome_modal(current_user: dict = Depends(_adm.get_current_user)):
    """Return welcome modal settings — accessible to all authenticated roles."""
    settings = await _adm.get_global_settings_doc({"type": "platform"}, {"_id": 0}) or {}
    return {
        "enabled": bool(settings.get("welcome_modal_enabled", False)),
        "title": settings.get("welcome_modal_title") or "Welcome to E-Bill",
        "content": settings.get("welcome_modal_content") or "",
        "show_for": settings.get("welcome_modal_show_for") or "all",
        "version": int(settings.get("welcome_modal_version") or 1),
    }


@router.put("/settings")
async def update_global_settings(
    data: GlobalSettingsUpdate,
    request: Request,
    current_user: dict = Depends(_adm.require_admin)
):
    from services.payment_gateway_service import normalize_enabled_gateways, normalize_gateway_type
    now = datetime.now(timezone.utc)
    old_settings = await _adm.get_global_settings_doc({"type": "platform"}, {"_id": 0}) or {}
    payload_dict = data.model_dump()
    enabled_gws = normalize_enabled_gateways(
        payload_dict.get("enabled_payment_gateways"),
        payload_dict.get("active_payment_gateway") or old_settings.get("active_payment_gateway") or "razorpay",
    )
    active_gw = normalize_gateway_type(payload_dict.get("active_payment_gateway") or (enabled_gws[0] if enabled_gws else "razorpay"))
    if enabled_gws and active_gw not in enabled_gws:
        active_gw = enabled_gws[0]
    payload_dict["enabled_payment_gateways"] = enabled_gws
    payload_dict["active_payment_gateway"] = active_gw
    normalized_schedule = merge_cron_schedule_settings(payload_dict)
    settings = {
        "type": "platform",
        **payload_dict,
        **normalized_schedule,
        "updated_at": now.isoformat(),
        "updated_by": current_user["id"],
    }
    await _adm.save_global_settings_doc({"type": "platform"}, settings)
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler:
        _adm._reschedule_platform_jobs(scheduler, settings)
    await _adm.log_audit(current_user["id"], current_user["name"], current_user["role"],
                    "update", "global_settings", old_settings, data.model_dump(),
                    ip_address=current_user.get("_ip_address"))
    return {"message": "Settings updated successfully"}


# ─── Global Reminder Settings ─────────────────────────────────────────────────

VALID_BEFORE_DAYS = [1, 2, 3, 5, 7]
VALID_AFTER_DAYS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
DEFAULT_REMINDER_SETTINGS = {
    "enabled": True,
    "remind_before_due": [7, 5, 3, 2, 1],
    "remind_on_due": True,
    "remind_after_due": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    "max_reminders_per_invoice": 20,
}


@router.get("/reminder-settings")
async def get_global_reminder_settings(current_user: dict = Depends(_adm.require_admin)):
    """Get platform-wide payment reminder automation settings."""
    doc = await _adm.db.global_settings.find_one({"type": "reminder_settings"}, {"_id": 0})
    if not doc:
        return DEFAULT_REMINDER_SETTINGS
    return {k: v for k, v in doc.items() if k not in ("type", "_id", "updated_at", "updated_by")}


@router.put("/reminder-settings")
async def update_global_reminder_settings(
    data: ReminderSettingsUpdate,
    current_user: dict = Depends(_adm.require_admin),
):
    """Update platform-wide payment reminder automation settings."""
    for d in data.remind_before_due:
        if d not in VALID_BEFORE_DAYS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid remind_before_due day: {d}. Allowed: {VALID_BEFORE_DAYS}"
            )
    for d in data.remind_after_due:
        if d not in VALID_AFTER_DAYS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid remind_after_due day: {d}. Allowed: {VALID_AFTER_DAYS}"
            )

    now = datetime.now(timezone.utc).isoformat()
    update_doc = {
        "type": "reminder_settings",
        "enabled": data.enabled,
        "remind_before_due": sorted(set(data.remind_before_due), reverse=True),
        "remind_on_due": data.remind_on_due,
        "remind_after_due": sorted(set(data.remind_after_due)),
        "max_reminders_per_invoice": max(1, min(data.max_reminders_per_invoice, 20)),
        "updated_at": now,
        "updated_by": current_user["id"],
    }

    await _adm.db.global_settings.update_one(
        {"type": "reminder_settings"},
        {"$set": update_doc},
        upsert=True,
    )

    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "update", "global_reminder_settings", None, update_doc,
        ip_address=current_user.get("_ip_address"),
    )

    return {**update_doc, "message": "Global reminder settings updated successfully"}

# ─── Landing Page Settings ────────────────────────────────────────────────────

DEFAULT_LANDING_PAGE_SETTINGS = {
    "brand": {
        "name": "E-Bill",
        "tagline": "ISP & Cable Billing Solutions",
        "business_name": "Teasy Services",
        "logo_url": "/ebill-logo.svg",
    },
    "colors": {
        "primary": "#0066B2",
        "secondary": "#44AB62",
        "background": "#EFEFEF",
        "accent": "#004080",
    },
    "hero": {
        "badge": "India's GST-Ready Billing Platform",
        "title": "Automate Your",
        "title_highlight": "Recurring Billing",
        "subtitle": "Multi-tenant billing platform for subscription businesses in India. Auto-generate invoices, send WhatsApp reminders, and collect payments through your own payment gateway.",
        "cta_primary": "Start Free Trial",
        "cta_secondary": "Watch Demo",
        "features": ["No credit card required", "GST compliant invoices", "WhatsApp integration"],
    },
    "stats": {
        "stat1_value": "10K+",
        "stat1_label": "Active Subscribers",
        "stat2_value": "₹5Cr+",
        "stat2_label": "Processed Monthly",
        "stat3_value": "500+",
        "stat3_label": "Businesses Trust Us",
        "stat4_value": "99.9%",
        "stat4_label": "Uptime",
    },
    "features": {
        "title": "Everything You Need to Manage Billing",
        "subtitle": "A complete solution for subscription businesses with GST compliance, automated workflows, and seamless payment collection.",
    },
    "contact": {
        "email": "support@teasyservices.com",
        "phone": "+91 98765 43210",
        "whatsapp": "+91 98765 43210",
    },
    "footer": {
        "copyright": "© 2026 E-Bill by Teasy Services. All rights reserved.",
        "tagline": "Made in India 🇮🇳",
    },
}


@router.get("/landing-page")
async def get_landing_page_settings(current_user: dict = Depends(_adm.require_admin)):
    """Get landing page customization settings."""
    settings = await _adm.db.global_settings.find_one({"type": "landing_page"}, {"_id": 0})
    if not settings:
        return DEFAULT_LANDING_PAGE_SETTINGS
    return settings.get("settings", DEFAULT_LANDING_PAGE_SETTINGS)


@router.put("/landing-page")
async def update_landing_page_settings(
    settings: dict,
    current_user: dict = Depends(_adm.require_admin),
):
    """Update landing page customization settings."""
    now = datetime.now(timezone.utc)
    await _adm.db.global_settings.update_one(
        {"type": "landing_page"},
        {"$set": {"type": "landing_page", "settings": settings, "updated_at": now.isoformat()}},
        upsert=True,
    )
    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "update", "landing_page", None, {"updated": True},
        ip_address=current_user.get("_ip_address")
    )
    return {"message": "Landing page settings updated successfully", "settings": settings}


# Public endpoint (no auth required) for landing page to fetch settings
@router.get("/public/landing-page")
async def get_public_landing_page_settings():
    """Get landing page settings for public display (no auth required)."""
    settings = await _adm.db.global_settings.find_one({"type": "landing_page"}, {"_id": 0})
    if not settings:
        return DEFAULT_LANDING_PAGE_SETTINGS
    return settings.get("settings", DEFAULT_LANDING_PAGE_SETTINGS)



@router.post("/upload-logo")
async def upload_logo(
    file: UploadFile = File(...),
    current_user: dict = Depends(_adm.require_admin),
):
    """Upload a logo image for the landing page."""
    # Validate file type
    allowed_types = ["image/png", "image/jpeg", "image/jpg", "image/svg+xml"]
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only PNG, JPG, and SVG images are allowed")
    
    # Validate file size (5MB max)
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size must be less than 5MB")
    
    # Generate unique filename
    safe_original = sanitize_filename(file.filename or "logo.png", default="logo")
    ext = safe_original.split(".")[-1].lower() if "." in safe_original else "png"
    filename = f"logo_{uuid.uuid4().hex[:8]}.{ext}"
    filepath = os.path.join(_adm.UPLOAD_DIR, filename)
    
    # Save file
    with open(filepath, "wb") as f:
        f.write(content)
    
    # Return the public URL
    public_url = f"/uploads/{filename}"
    
    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "upload", "logo", None, {"filename": filename},
        ip_address=current_user.get("_ip_address")
    )
    
    return {"message": "Logo uploaded successfully", "url": public_url, "filename": filename}


# ─── Email Settings ───────────────────────────────────────────────────────────

@router.get("/email-settings")
async def get_email_settings(current_user: dict = Depends(_adm.require_admin)):
    """Get current email API configuration (Resend with SMTP fallback)."""
    doc = await _adm.get_global_settings_doc({"key": "email_settings"}, {"_id": 0})
    if doc:
        return {
            "resend_api_key_preview": (doc.get("resend_api_key") or "")[:8] + "****" if doc.get("resend_api_key") else "",
            "resend_from_email": doc.get("resend_from_email", ""),
            "smtp_host": doc.get("smtp_host", ""),
            "smtp_port": doc.get("smtp_port", 587),
            "smtp_username": doc.get("smtp_username", ""),
            "smtp_from_email": doc.get("smtp_from_email", ""),
            "smtp_use_tls": doc.get("smtp_use_tls", True),
            "is_configured": bool(doc.get("resend_api_key")),
            "is_smtp_configured": bool(doc.get("smtp_host")),
        }
    # Fall back to env vars
    env_key = os.environ.get("RESEND_API_KEY", "")
    return {
        "resend_api_key_preview": env_key[:8] + "****" if env_key else "",
        "resend_from_email": os.environ.get("RESEND_FROM_EMAIL", ""),
        "smtp_host": os.environ.get("SMTP_HOST", ""),
        "smtp_port": int(os.environ.get("SMTP_PORT", "587")),
        "smtp_username": os.environ.get("SMTP_USERNAME", ""),
        "smtp_from_email": os.environ.get("SMTP_FROM_EMAIL", ""),
        "smtp_use_tls": os.environ.get("SMTP_USE_TLS", "true").lower() != "false",
        "is_configured": bool(env_key),
        "is_smtp_configured": bool(os.environ.get("SMTP_HOST", "")),
    }


@router.put("/email-settings")
async def update_email_settings(
    data: EmailSettingsUpdate,
    current_user: dict = Depends(_adm.require_admin)
):
    """Update email credentials stored in DB, including SMTP fallback settings."""
    now = datetime.now(timezone.utc)
    existing = await _adm.get_global_settings_doc({"key": "email_settings"}, {"_id": 0}) or {}
    resend_api_key = (data.resend_api_key or "").strip()
    resend_from_email = (data.resend_from_email or "").strip()
    smtp_host = (data.smtp_host or "").strip()
    smtp_from_email = (data.smtp_from_email or "").strip()

    has_resend = bool(resend_api_key or resend_from_email)
    has_smtp = bool(smtp_host)

    if not has_resend and not has_smtp:
        raise HTTPException(
            status_code=400,
            detail="Configure either Resend or SMTP to enable email delivery",
        )
    if resend_api_key and not resend_from_email:
        raise HTTPException(status_code=400, detail="Resend from email is required when using Resend")
    if smtp_host and not smtp_from_email and not resend_from_email:
        raise HTTPException(status_code=400, detail="SMTP from email is required when SMTP is configured")

    update_doc = {
        "key": "email_settings",
        "resend_from_email": resend_from_email or existing.get("resend_from_email", ""),
        "smtp_host": smtp_host,
        "smtp_port": data.smtp_port,
        "smtp_username": data.smtp_username or "",
        "smtp_from_email": smtp_from_email or existing.get("smtp_from_email", ""),
        "smtp_use_tls": data.smtp_use_tls,
        "updated_at": now.isoformat(),
    }
    if resend_api_key:
        update_doc["resend_api_key"] = resend_api_key
    elif existing.get("resend_api_key"):
        update_doc["resend_api_key"] = existing["resend_api_key"]
    if data.smtp_password:
        update_doc["smtp_password"] = data.smtp_password
    elif existing.get("smtp_password"):
        update_doc["smtp_password"] = existing["smtp_password"]

    await _adm.save_global_settings_doc({"key": "email_settings"}, update_doc)
    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "update", "email_settings", None,
        {
            "resend_from_email": resend_from_email,
            "resend_enabled": has_resend,
            "smtp_host": smtp_host,
            "smtp_from_email": smtp_from_email,
            "smtp_use_tls": data.smtp_use_tls,
        },
        ip_address=current_user.get("_ip_address")
    )
    return {"message": "Email settings updated successfully"}


@router.post("/email-settings/test-resend")
async def send_resend_test_email(
    data: EmailTestRequest,
    current_user: dict = Depends(_adm.require_admin)
):
    return await _adm._send_email_settings_test(
        provider_key="primary",
        to_email=data.email,
        current_user=current_user,
    )


@router.post("/email-settings/test-smtp")
async def send_smtp_test_email(
    data: EmailTestRequest,
    current_user: dict = Depends(_adm.require_admin)
):
    return await _adm._send_email_settings_test(
        provider_key="fallback",
        to_email=data.email,
        current_user=current_user,
    )


# ─── Security Settings (JWT & Backup) ───────────────────────────────────────

@router.get("/security-settings", response_model=SecuritySettingsResponse)
async def get_security_settings(current_user: dict = Depends(_adm.require_admin)):
    """Get current security settings (JWT secret, backup password) - masked."""
    doc = await _adm.get_global_settings_doc({"type": "env_settings"}, {"_id": 0})
    
    def mask(val):
        if not val: return ""
        return val[:8] + "****" if len(val) > 8 else "****"

    if doc:
        return SecuritySettingsResponse(
            jwt_secret_preview=mask(doc.get("jwt_secret")),
            backup_password_preview=mask(doc.get("backup_password")),
            is_configured=True
        )
    
    # Fallback to env vars
    return SecuritySettingsResponse(
        jwt_secret_preview=mask(os.environ.get("JWT_SECRET")),
        backup_password_preview=mask(os.environ.get("BACKUP_PASSWORD")),
        is_configured=False
    )


@router.put("/security-settings")
async def update_security_settings(
    data: SecuritySettingsUpdate,
    current_user: dict = Depends(_adm.require_admin)
):
    """Update security settings (JWT secret, backup password) in DB."""
    now = datetime.now(timezone.utc)
    existing = await _adm.get_global_settings_doc({"type": "env_settings"}, {"_id": 0}) or {}
    
    # Merge new data with existing DB settings
    update_doc = {
        "type": "env_settings",
        "updated_at": now.isoformat(),
        "updated_by": current_user["id"],
    }
    
    # Only update fields that are provided
    for field in ["jwt_secret", "backup_password"]:
        val = getattr(data, field)
        if val is not None:
            update_doc[field] = val.strip() if isinstance(val, str) else val
        elif field in existing:
            update_doc[field] = existing[field]
    
    # Preserve other env settings
    for key in ["razorpay_key_id", "razorpay_key_secret", "resend_api_key", "resend_from_email",
                "whatsapp_phone_number_id", "whatsapp_access_token", "whatsapp_business_account_id"]:
        if key in existing:
            update_doc[key] = existing[key]
    
    await _adm.save_global_settings_doc({"type": "env_settings"}, update_doc)
    
    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "update", "security_settings", None,
        {"updated_fields": [k for k in ["jwt_secret", "backup_password"] if getattr(data, k)]},
        ip_address=current_user.get("_ip_address")
    )
    
    return {"message": "Security settings updated successfully"}


# ─── Env Settings (Legacy/Deprecated - kept for backward compatibility) ───────────────────────────────────────

@router.get("/env-settings", response_model=AdminEnvSettingsResponse)
async def get_env_settings(current_user: dict = Depends(_adm.require_admin)):
    """Get current sensitive environment variables stored in DB (masked)."""
    doc = await _adm.get_global_settings_doc({"type": "env_settings"}, {"_id": 0})
    
    def mask(val):
        if not val: return ""
        return val[:8] + "****" if len(val) > 8 else "****"

    if doc:
        return AdminEnvSettingsResponse(
            jwt_secret_preview=mask(doc.get("jwt_secret")),
            backup_password_preview=mask(doc.get("backup_password")),
            razorpay_key_id_preview=mask(doc.get("razorpay_key_id")),
            razorpay_key_secret_preview=mask(doc.get("razorpay_key_secret")),
            resend_api_key_preview=mask(doc.get("resend_api_key")),
            resend_from_email=doc.get("resend_from_email") or "",
            whatsapp_phone_number_id=doc.get("whatsapp_phone_number_id") or "",
            whatsapp_access_token_preview=mask(doc.get("whatsapp_access_token")),
            whatsapp_business_account_id=doc.get("whatsapp_business_account_id") or "",
            is_configured=True
        )
    
    # Fallback to env vars
    return AdminEnvSettingsResponse(
        jwt_secret_preview=mask(os.environ.get("JWT_SECRET")),
        backup_password_preview=mask(os.environ.get("BACKUP_PASSWORD")),
        razorpay_key_id_preview=mask(os.environ.get("RAZORPAY_KEY_ID")),
        razorpay_key_secret_preview=mask(os.environ.get("RAZORPAY_KEY_SECRET")),
        resend_api_key_preview=mask(os.environ.get("RESEND_API_KEY")),
        resend_from_email=os.environ.get("RESEND_FROM_EMAIL") or "",
        whatsapp_phone_number_id=os.environ.get("WHATSAPP_PHONE_NUMBER_ID") or "",
        whatsapp_access_token_preview=mask(os.environ.get("WHATSAPP_ACCESS_TOKEN")),
        whatsapp_business_account_id=os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID") or "",
        is_configured=False
    )


@router.put("/env-settings")
async def update_env_settings(
    data: EnvSettingsUpdate,
    current_user: dict = Depends(_adm.require_admin)
):
    """Update sensitive environment variables in DB."""
    now = datetime.now(timezone.utc)
    existing = await _adm.get_global_settings_doc({"type": "env_settings"}, {"_id": 0}) or {}
    
    # Merge new data with existing DB settings
    update_doc = {
        "type": "env_settings",
        "updated_at": now.isoformat(),
        "updated_by": current_user["id"],
    }
    
    # Only update fields that are provided
    for field in [
        "jwt_secret", "backup_password", "razorpay_key_id", "razorpay_key_secret",
        "resend_api_key", "resend_from_email", "whatsapp_phone_number_id",
        "whatsapp_access_token", "whatsapp_business_account_id"
    ]:
        val = getattr(data, field)
        if val is not None:
            update_doc[field] = val.strip() if isinstance(val, str) else val
        elif field in existing:
            update_doc[field] = existing[field]
    
    await _adm.save_global_settings_doc({"type": "env_settings"}, update_doc)
    
    await _adm.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "update", "env_settings", None,
        {"updated_fields": [k for k in update_doc.keys() if k not in ["type", "updated_at", "updated_by"]]},
        ip_address=current_user.get("_ip_address")
    )
    
    return {"message": "Environment settings updated successfully"}




# ── System Health ────────────────────────────────────────────────────────────

@router.get("/system/health")
async def get_system_health(current_user: dict = Depends(_adm.require_admin)):
    """
    Return real-time server resource metrics: CPU, RAM, Disk, Network, Disk I/O.
    Uses psutil for all measurements. Safe to call frequently (auto-refresh).
    """
    import psutil
    import time

    # ── CPU ───────────────────────────────────────────────────────────────────
    cpu_percent = psutil.cpu_percent(interval=0.5)   # 0.5s sample
    cpu_count_logical = psutil.cpu_count(logical=True)
    cpu_count_physical = psutil.cpu_count(logical=False)
    cpu_freq = psutil.cpu_freq()

    # ── Memory ────────────────────────────────────────────────────────────────
    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()

    # ── Disk ──────────────────────────────────────────────────────────────────
    disk = psutil.disk_usage("/")
    try:
        disk_io = psutil.disk_io_counters()
    except Exception:
        disk_io = None

    # ── Network ───────────────────────────────────────────────────────────────
    try:
        net_io = psutil.net_io_counters()
    except Exception:
        net_io = None

    # ── Process / uptime ──────────────────────────────────────────────────────
    boot_time = psutil.boot_time()
    uptime_seconds = int(time.time() - boot_time)
    uptime_days = uptime_seconds // 86400
    uptime_hours = (uptime_seconds % 86400) // 3600
    uptime_minutes = (uptime_seconds % 3600) // 60

    def fmt_bytes(b):
        """Human-readable byte size."""
        if b is None:
            return "N/A"
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if b < 1024:
                return f"{b:.1f} {unit}"
            b /= 1024
        return f"{b:.1f} PB"

    return {
        "cpu": {
            "percent": round(cpu_percent, 1),
            "cores_logical": cpu_count_logical,
            "cores_physical": cpu_count_physical,
            "frequency_mhz": round(cpu_freq.current, 0) if cpu_freq else None,
        },
        "memory": {
            "percent": round(mem.percent, 1),
            "total_bytes": mem.total,
            "used_bytes": mem.used,
            "available_bytes": mem.available,
            "total_human": fmt_bytes(mem.total),
            "used_human": fmt_bytes(mem.used),
            "available_human": fmt_bytes(mem.available),
        },
        "swap": {
            "percent": round(swap.percent, 1),
            "total_bytes": swap.total,
            "used_bytes": swap.used,
            "total_human": fmt_bytes(swap.total),
            "used_human": fmt_bytes(swap.used),
        },
        "disk": {
            "percent": round(disk.percent, 1),
            "total_bytes": disk.total,
            "used_bytes": disk.used,
            "free_bytes": disk.free,
            "total_human": fmt_bytes(disk.total),
            "used_human": fmt_bytes(disk.used),
            "free_human": fmt_bytes(disk.free),
            "read_bytes": disk_io.read_bytes if disk_io else None,
            "write_bytes": disk_io.write_bytes if disk_io else None,
            "read_human": fmt_bytes(disk_io.read_bytes) if disk_io else "N/A",
            "write_human": fmt_bytes(disk_io.write_bytes) if disk_io else "N/A",
        },
        "network": {
            "bytes_sent": net_io.bytes_sent if net_io else None,
            "bytes_recv": net_io.bytes_recv if net_io else None,
            "packets_sent": net_io.packets_sent if net_io else None,
            "packets_recv": net_io.packets_recv if net_io else None,
            "sent_human": fmt_bytes(net_io.bytes_sent) if net_io else "N/A",
            "recv_human": fmt_bytes(net_io.bytes_recv) if net_io else "N/A",
        },
        "uptime": {
            "seconds": uptime_seconds,
            "human": f"{uptime_days}d {uptime_hours}h {uptime_minutes}m",
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


