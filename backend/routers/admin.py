"""Admin: SaaS Plans, Operators, Settings, Gateways, Addons, Dashboard, Audit, Cron, Reports."""
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Request, Response
from datetime import datetime, timezone, timedelta
from typing import List, Optional
import os
import uuid

from database import db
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
from utils import generate_id, generate_subscriber_id, hash_password, create_token, generate_unique_referral_code
from dependencies import require_admin, get_current_user
from audit import log_audit
from sanitization import SanitizedModel, sanitize_filename
from services.global_settings_store import get_global_settings_doc, save_global_settings_doc
from services.scheduler_settings import DEFAULT_CRON_SCHEDULES, merge_cron_schedule_settings, split_cron_time
from services.email_service import EmailServiceError, get_email_providers_async
from services.background_runner import (
    spawn_background_thread,
    get_background_run_status,
    get_background_run_status_async,
)
from routers.wallet import get_or_create_wallet, credit_wallet

router = APIRouter(prefix="/admin", tags=["Admin"])

# Upload directory for logos
UPLOAD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "uploads"))
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ─── Helper ───────────────────────────────────────────────────────────────────

def _parse_operator(o: dict) -> OperatorResponse:
    return OperatorResponse(**{
        **o,
        "created_at": datetime.fromisoformat(o["created_at"]),
        "trial_ends_at": datetime.fromisoformat(o["trial_ends_at"]) if o.get("trial_ends_at") else None,
        "subscription_ends_at": datetime.fromisoformat(o["subscription_ends_at"]) if o.get("subscription_ends_at") else None,
    })


def _reschedule_platform_jobs(scheduler, settings: dict):
    if not scheduler:
        return
    schedule = merge_cron_schedule_settings(settings)
    job_map = {
        "daily_backup": schedule["cron_backup_time"],
        "daily_expiry": schedule["cron_expiry_time"],
        "daily_invoices": schedule["cron_invoice_time"],
        "daily_wallet_check": schedule["cron_wallet_time"],
        "daily_reminders": schedule["cron_reminder_time"],
        "daily_operator_report": schedule.get("cron_daily_report_time", "09:30"),
    }
    for job_id, time_value in job_map.items():
        hour, minute = split_cron_time(time_value)
        try:
            # IMPORTANT: Must pass timezone explicitly — reschedule_job defaults to UTC,
            # not the scheduler's Asia/Kolkata timezone.
            scheduler.reschedule_job(
                job_id,
                trigger="cron",
                hour=hour,
                minute=minute,
                timezone="Asia/Kolkata",
            )
        except Exception:
            pass  # Job may not be registered yet


async def _send_email_settings_test(
    *,
    provider_key: str,
    to_email: str,
    current_user: dict,
):
    providers = await get_email_providers_async()
    provider = providers.get(provider_key)
    if not provider:
        if provider_key == "primary":
            raise HTTPException(status_code=400, detail="Resend is not configured. Please save Resend settings first.")
        raise HTTPException(status_code=400, detail="SMTP fallback is not configured. Please save SMTP settings first.")

    try:
        result = await provider.send_email(
            to_email=to_email,
            subject=f"E-Bill {('Resend' if provider_key == 'primary' else 'SMTP')} test email",
            text=(
                "This is a test email from E-Bill admin settings. "
                f"It was sent using {'Resend' if provider_key == 'primary' else 'SMTP fallback'}."
            ),
            html=(
                "<p>This is a test email from <strong>E-Bill</strong> admin settings.</p>"
                f"<p>Provider used: <strong>{'Resend' if provider_key == 'primary' else 'SMTP fallback'}</strong>.</p>"
                f"<p>Requested by: <strong>{current_user.get('name', 'Admin')}</strong>.</p>"
            ),
        )
    except EmailServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    await log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "test", "email_settings", None,
        {
            "provider": "resend" if provider_key == "primary" else "smtp",
            "to_email": to_email,
        },
        ip_address=current_user.get("_ip_address")
    )
    return {
        "message": f"Test email sent successfully via {'Resend' if provider_key == 'primary' else 'SMTP fallback'}",
        "provider": result.get("provider", "unknown"),
    }

# ─── Mount Domain Sub-Routers ────────────────────────────────────────────────
from routers.admin_modules import saas_plans_addons as _mod_saas_plans_addons
from routers.admin_modules import operators as _mod_operators
from routers.admin_modules import settings_comms as _mod_settings_comms
from routers.admin_modules import whatsapp_config_gateways as _mod_whatsapp_config_gateways
from routers.admin_modules import whatsapp_templates_logs as _mod_whatsapp_templates_logs
from routers.admin_modules import dashboard_audit_cron_reset as _mod_dashboard_audit_cron_reset

router.include_router(_mod_saas_plans_addons.router)
router.include_router(_mod_operators.router)
router.include_router(_mod_settings_comms.router)
router.include_router(_mod_whatsapp_config_gateways.router)
router.include_router(_mod_whatsapp_templates_logs.router)
router.include_router(_mod_dashboard_audit_cron_reset.router)

# Re-export sub-module handlers/helpers so facade imports & test monkeypatches resolve identically
from routers.admin_modules.saas_plans_addons import (create_saas_plan, get_saas_plans, update_saas_plan, delete_saas_plan, create_addon, get_addons, update_addon, delete_addon, assign_addon_to_operator, list_discount_codes, create_discount_code, toggle_discount_code, delete_discount_code)
from routers.admin_modules.operators import (AdminChangePasswordRequest, _UUID_PATTERN, get_operators, get_operator, update_operator, create_operator_manually, extend_operator_subscription, delete_operator, assign_plan_to_operator, suspend_operator, activate_operator, impersonate_operator, return_from_impersonate, admin_change_operator_password, preview_subscriber_id_migration, run_subscriber_id_migration)
from routers.admin_modules.settings_comms import (VALID_BEFORE_DAYS, VALID_AFTER_DAYS, DEFAULT_REMINDER_SETTINGS, DEFAULT_LANDING_PAGE_SETTINGS, get_global_settings, get_welcome_modal, update_global_settings, get_global_reminder_settings, update_global_reminder_settings, get_landing_page_settings, update_landing_page_settings, get_public_landing_page_settings, upload_logo, get_email_settings, update_email_settings, send_resend_test_email, send_smtp_test_email, get_security_settings, update_security_settings, get_env_settings, update_env_settings, get_system_health)
from routers.admin_modules.whatsapp_config_gateways import (get_platform_whatsapp_config, get_whatsapp_diagnostics, update_platform_whatsapp_config, get_whatsapp_template_settings, update_whatsapp_template_settings, send_whatsapp_test_message, test_whatsapp_template, create_admin_payment_gateway, get_admin_payment_gateways, toggle_admin_payment_gateway, delete_admin_payment_gateway)
from routers.admin_modules.whatsapp_templates_logs import (create_whatsapp_template, list_whatsapp_templates, get_whatsapp_template, update_whatsapp_template, delete_whatsapp_template, toggle_whatsapp_template, get_whatsapp_stats, get_whatsapp_message_logs, get_whatsapp_message_log, clear_whatsapp_message_logs, get_webhook_events, clear_webhook_events, run_webhook_self_test)
from routers.admin_modules.dashboard_audit_cron_reset import (get_admin_dashboard, get_all_audit_logs, get_admin_payment_reports, get_saas_revenue_report, get_saas_subscriptions, _dispatch_cron_job, trigger_invoice_generation, trigger_reminders, trigger_scheduled_reminders, trigger_expiry_check, trigger_wallet_check, trigger_operator_report, get_cron_run_status, get_cron_status, get_error_logs, get_error_logs_stats, clear_error_logs, _generate_reset_otp, request_system_reset_otp, execute_system_reset)
