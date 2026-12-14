"""Admin platform WhatsApp config, template assignment, test sends, and payment gateways."""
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

# ─── Platform WhatsApp Config ─────────────────────────────────────────────────

@router.get("/whatsapp-config")
async def get_platform_whatsapp_config(current_user: dict = Depends(_adm.require_admin)):
    config = await _adm.db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0})
    if not config:
        return {"phone_number_id": "", "access_token_preview": "", "business_account_id": "", "webhook_verify_token_preview": "", "is_configured": False}
    # Mask the access_token for display
    token = config.get("access_token", "")
    masked_token = token[:8] + "****" if len(token) > 8 else ("****" if token else "")
    verify_token = config.get("webhook_verify_token", "")
    masked_verify = verify_token[:4] + "****" if len(verify_token) > 4 else ("****" if verify_token else "")
    return {
        "phone_number_id": config.get("phone_number_id", ""),
        "access_token_preview": masked_token,
        "business_account_id": config.get("business_account_id", ""),
        "webhook_verify_token_preview": masked_verify,
        "is_configured": bool(token)
    }


@router.get("/whatsapp-diagnostics")
async def get_whatsapp_diagnostics(current_user: dict = Depends(_adm.require_admin)):
    """
    Fetch live account diagnostics from Meta WhatsApp API.
    Returns phone number status, throughput (live vs development mode), and WABA details.
    """
    from services.whatsapp_service import WhatsAppService
    config = await _adm.db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0})
    if not config or not config.get("access_token") or not config.get("phone_number_id"):
        raise HTTPException(status_code=400, detail="WhatsApp is not configured yet.")
    wa = WhatsAppService(config["phone_number_id"], config["access_token"])
    result = {}

    # Phone number details
    phone_status = await wa.check_account_status()
    result["phone_number"] = phone_status

    # WABA details (if business_account_id configured)
    waba_id = config.get("business_account_id", "")
    if waba_id:
        waba_status = await wa.check_waba_status(waba_id)
        result["waba"] = waba_status
    else:
        result["waba"] = {"note": "business_account_id not configured"}

    # Determine mode
    throughput = (phone_status.get("throughput") or {}).get("level", "")
    display_phone = phone_status.get("display_phone_number", "")

    # Meta's test/demo phone numbers use the US +1 555-xxx-xxxx range
    is_test_number = "555" in display_phone.replace(" ", "").replace("-", "")

    result["mode"] = "LIVE" if (throughput == "STANDARD" and not is_test_number) else "DEVELOPMENT"
    result["throughput_level"] = throughput
    result["is_test_number"] = is_test_number

    if is_test_number:
        result["warning"] = (
            f"You are using Meta's TEST phone number ({display_phone}). "
            "This is the default sandbox number provided by Meta — it is NOT your real business number. "
            "Messages sent from this number are ONLY delivered to phone numbers you add as 'Test Numbers' "
            "in the Meta for Developers portal. All other recipients get a 200 OK but never receive the message."
        )
        result["fix_steps"] = [
            "OPTION A (Quick test): Add your own mobile number as a 'Test Number' — "
            "Meta for Developers → Your App → WhatsApp → API Setup → 'To' field → Manage phone number list",
            "OPTION B (Production): Add and verify your real business WhatsApp number — "
            "Meta Business Suite → WhatsApp → Phone Numbers → Add Number",
        ]
    elif throughput not in ("STANDARD",):
        result["warning"] = (
            "Your account throughput is not STANDARD. Messages may only be delivered to test numbers."
        )
        result["fix_steps"] = [
            "Complete WhatsApp Business API verification in Meta Business Suite to upgrade to STANDARD throughput."
        ]
    else:
        result["warning"] = None
        result["fix_steps"] = []

    return result


@router.put("/whatsapp-config")
async def update_platform_whatsapp_config(data: WhatsAppConfig, current_user: dict = Depends(_adm.require_admin)):
    now = datetime.now(timezone.utc)
    # Fetch existing config so we can preserve sensitive fields if not re-entered
    existing_cfg = await _adm.db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0}) or {}

    # Only overwrite access_token / webhook_verify_token when a new non-empty value is provided.
    # This prevents accidental erasure when the admin updates other fields (e.g. business_account_id)
    # without re-entering the token.
    resolved_token = data.access_token if data.access_token else existing_cfg.get("access_token") or ""
    resolved_verify = (
        data.webhook_verify_token
        if data.webhook_verify_token
        else existing_cfg.get("webhook_verify_token") or ""
    )

    config = {
        "type": "platform_whatsapp",
        "phone_number_id": data.phone_number_id,
        "access_token": resolved_token,
        "business_account_id": data.business_account_id or "",
        "webhook_verify_token": resolved_verify,
        "updated_at": now.isoformat(),
        "updated_by": current_user["id"]
    }
    await _adm.db.global_settings.update_one({"type": "platform_whatsapp"}, {"$set": config}, upsert=True)
    await _adm.log_audit(current_user["id"], current_user["name"], current_user["role"],
                    "update", "whatsapp_config",
                    None, {"phone_number_id": data.phone_number_id},
                    ip_address=current_user.get("_ip_address"))
    return {"message": "WhatsApp configuration updated successfully"}


# ─── WhatsApp Template Assignment Settings ────────────────────────────────────

@router.get("/whatsapp-template-settings")
async def get_whatsapp_template_settings(current_user: dict = Depends(_adm.require_admin)):
    settings = await _adm.db.global_settings.find_one({"type": "whatsapp_template_settings"}, {"_id": 0})
    if not settings:
        return {
            "invoice_template": "",
            "reminder_template": "",
            "payment_confirmation_template": "",
            "partial_payment_template": "",
            "announcement_template": "",
            "payment_due_reminder_template": "",
            "operator_low_balance_template": "",
            "operator_account_expiry_template": "",
            "operator_renewal_template": "",
            "operator_daily_report_template": "",
        }
    return {
        "invoice_template": settings.get("invoice_template", ""),
        "reminder_template": settings.get("reminder_template", ""),
        "payment_confirmation_template": settings.get("payment_confirmation_template", ""),
        "partial_payment_template": settings.get("partial_payment_template", ""),
        "announcement_template": settings.get("announcement_template", ""),
        "payment_due_reminder_template": settings.get("payment_due_reminder_template", ""),
        "operator_low_balance_template": settings.get("operator_low_balance_template", ""),
        "operator_account_expiry_template": settings.get("operator_account_expiry_template", ""),
        "operator_renewal_template": settings.get("operator_renewal_template", ""),
        "operator_daily_report_template": settings.get("operator_daily_report_template", ""),
    }


@router.put("/whatsapp-template-settings")
async def update_whatsapp_template_settings(data: WhatsAppTemplateSettings, current_user: dict = Depends(_adm.require_admin)):
    now = datetime.now(timezone.utc)
    settings = {
        "type": "whatsapp_template_settings",
        # Subscriber-facing templates
        "invoice_template": data.invoice_template or "",
        "reminder_template": data.reminder_template or "",
        "payment_confirmation_template": data.payment_confirmation_template or "",
        "partial_payment_template": data.partial_payment_template or "",
        "announcement_template": data.announcement_template or "",
        "payment_due_reminder_template": data.payment_due_reminder_template or "",
        # Operator-facing templates (used by cron jobs)
        "operator_low_balance_template": data.operator_low_balance_template or "",
        "operator_account_expiry_template": data.operator_account_expiry_template or "",
        "operator_renewal_template": data.operator_renewal_template or "",
        "operator_daily_report_template": data.operator_daily_report_template or "",
        "updated_at": now.isoformat(),
        "updated_by": current_user["id"]
    }
    await _adm.db.global_settings.update_one({"type": "whatsapp_template_settings"}, {"$set": settings}, upsert=True)
    await _adm.log_audit(current_user["id"], current_user["name"], current_user["role"],
                    "update", "whatsapp_template_settings",
                    None, {"templates": {
                        "invoice": data.invoice_template,
                        "reminder": data.reminder_template,
                        "payment_confirmation": data.payment_confirmation_template,
                        "partial_payment": data.partial_payment_template,
                        "announcement": data.announcement_template,
                        "payment_due_reminder": data.payment_due_reminder_template,
                        "operator_low_balance": data.operator_low_balance_template,
                        "operator_account_expiry": data.operator_account_expiry_template,
                        "operator_renewal": data.operator_renewal_template,
                        "operator_daily_report": data.operator_daily_report_template,
                    }},
                    ip_address=current_user.get("_ip_address"))
    return {"message": "Template settings updated successfully"}


# ─── WhatsApp Test Message ────────────────────────────────────────────────────

@router.post("/whatsapp-test")
async def send_whatsapp_test_message(data: WhatsAppTestMessage, current_user: dict = Depends(_adm.require_admin)):
    """Send a test WhatsApp message using the pre-approved 'hello_world' template."""
    wa_config = await _adm.db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0})
    if not wa_config or not wa_config.get("access_token"):
        raise HTTPException(status_code=400, detail="WhatsApp is not configured. Please save your WhatsApp config first.")

    if not data.phone_number or not data.phone_number.strip():
        raise HTTPException(status_code=400, detail="Phone number is required.")

    from services.whatsapp_service import WhatsAppService
    try:
        wa_service = WhatsAppService(wa_config["phone_number_id"], wa_config["access_token"])
        result = await wa_service.send_template_message(
            recipient_phone=data.phone_number.strip(),
            template_name="hello_world",
            language_code="en_US",
        )
        message_id = None
        if result and "messages" in result and len(result["messages"]) > 0:
            message_id = result["messages"][0].get("id")
        return {"success": True, "message": "Test message sent successfully!", "message_id": message_id}
    except Exception as e:
        error_str = str(e)
        # Log to error_logs
        from error_logger import log_error
        await log_error(
            error_type="whatsapp_error",
            message=f"WhatsApp test message failed: {error_str}",
            module="admin_whatsapp",
            endpoint="/admin/whatsapp-test",
            user_id=current_user["id"],
            user_name=current_user.get("name", ""),
            user_role="admin",
            request_method="POST",
            request_path="/api/admin/whatsapp-test",
            status_code=400,
            extra_data={"phone_number": data.phone_number},
        )
        if "not in allowed list" in error_str:
            raise HTTPException(status_code=400, detail="Recipient phone number not in allowed list. In test mode, add the number to your WhatsApp Business allowed recipients first.")
        elif "does not exist" in error_str and "template" in error_str.lower():
            raise HTTPException(status_code=400, detail="The hello_world template is not available on your WhatsApp Business account. Please check your template configuration in Meta Business Suite.")
        raise HTTPException(status_code=500, detail=f"Failed to send test message: {error_str}")


# ─── WhatsApp Template Test ───────────────────────────────────────────────────

@router.post("/whatsapp-test-template")
async def test_whatsapp_template(data: WhatsAppTemplateTestRequest, current_user: dict = Depends(_adm.require_admin)):
    """Send a test message using a specific configured template to a test number."""
    wa_config = await _adm.db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0})
    if not wa_config or not wa_config.get("access_token"):
        raise HTTPException(status_code=400, detail="WhatsApp is not configured. Please save your WhatsApp config first.")

    template = await _adm.db.whatsapp_templates.find_one({"id": data.template_id, "deleted_at": None}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found.")

    from services.whatsapp_service import WhatsAppService

    # Build body variables — use user-supplied values first, then sensible defaults for any gaps
    body_var_names = template.get("body_variables") or []
    _defaults = {
        "customer_name": "Test Customer",
        "invoice_number": "INV-TEST-001",
        "amount": "₹999.00",
        "due_date": "31 Jul 2025",
        "plan_name": "Test Plan",
        "tenure": "Monthly",
        "days_overdue": "3",
        "payment_link": "https://example.com/pay",
        "business_name": "Test Business",
        "invoice_public_url": "https://example.com/invoice/INV-TEST-001",
        "start_date": "01 Jul 2025",
        "end_date": "31 Jul 2025",
    }
    variables: list = list(data.test_variables or [])
    for i in range(len(variables), len(body_var_names)):
        var_name = body_var_names[i]
        variables.append(_defaults.get(var_name, f"Test {var_name}"))

    # Build header params
    header_type = template.get("header_type", "none")
    header_params = None
    if header_type == "image":
        img_url = data.header_image_url or template.get("header_image_url") or ""
        header_params = [img_url] if img_url else None

    # Build button params (must match the structure expected by send_template_message)
    button_params = None
    if template.get("has_payment_button"):
        test_url = data.button_url or "https://example.com/pay/test-invoice"
        button_params = [{"sub_type": "url", "parameters": [{"type": "text", "text": test_url}]}]

    wa_service = WhatsAppService(wa_config["phone_number_id"], wa_config["access_token"])
    try:
        result = await wa_service.send_template_message(
            recipient_phone=data.phone_number,
            template_name=template["template_name"],
            language_code=template.get("language_code", "en"),
            variables=variables if variables else None,
            header_params=header_params,
            header_type=header_type,
            button_params=button_params,
        )
        message_id = None
        if result and result.get("messages"):
            message_id = result["messages"][0].get("id")
        return {
            "success": True,
            "message": f"Test message sent to {data.phone_number} using template '{template['display_name']}'",
            "message_id": message_id,
            "template_name": template["template_name"],
            "variables_used": variables,
        }
    except Exception as e:
        error_str = str(e)
        from error_logger import log_error
        await log_error(
            error_type="whatsapp_error",
            message=f"WhatsApp template test failed: {error_str}",
            module="admin_whatsapp",
            endpoint="/admin/whatsapp-test-template",
            user_id=current_user["id"],
            user_name=current_user.get("name", ""),
            user_role="admin",
            request_method="POST",
            request_path="/api/admin/whatsapp-test-template",
            status_code=400,
            extra_data={"phone_number": data.phone_number, "template_id": data.template_id},
        )
        if "not in allowed list" in error_str:
            raise HTTPException(status_code=400, detail="Phone not in WhatsApp allowed list (test mode). Add the number in Meta Business Manager first.")
        if "does not exist" in error_str and "template" in error_str.lower():
            raise HTTPException(status_code=400, detail=f"Template '{template['template_name']}' not found in Meta Business. Verify the template name and language code are correct.")
        raise HTTPException(status_code=500, detail=f"Template test failed: {error_str}")


# ─── Payment Gateways ────────────────────────────────────────────────────────

@router.post("/payment-gateways")
async def create_admin_payment_gateway(
    data: AdminPaymentGatewayConfig, current_user: dict = Depends(_adm.require_admin)
):
    from services.payment_gateway_service import normalize_gateway_type

    now = datetime.now(timezone.utc)
    operator_id = data.for_operator_id or None
    gw_type = normalize_gateway_type(data.gateway_type)
    if operator_id:
        operator = await _adm.db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0, "id": 1})
        if not operator:
            raise HTTPException(status_code=404, detail="Operator not found")
    gateway = {
        "id": _adm.generate_id(), "gateway_type": gw_type,
        "api_key": data.api_key, "api_secret": data.api_secret,
        "webhook_secret": data.webhook_secret, "is_active": data.is_active,
        "operator_id": operator_id,
        "is_platform_gateway": operator_id is None,
        "created_by": current_user["id"],
        "created_at": now.isoformat(), "updated_at": now.isoformat()
    }
    query = {"operator_id": operator_id, "gateway_type": gw_type} if operator_id else {"operator_id": None, "gateway_type": gw_type}
    await _adm.db.payment_gateways.update_one(
        query,
        {"$set": gateway}, upsert=True
    )
    return {"message": "Payment gateway configured successfully", "id": gateway["id"]}


@router.patch("/payment-gateways/{gateway_id}/toggle")
async def toggle_admin_payment_gateway(gateway_id: str, current_user: dict = Depends(_adm.require_admin)):
    gw = await _adm.db.payment_gateways.find_one({"id": gateway_id}, {"_id": 0})
    if not gw:
        raise HTTPException(status_code=404, detail="Gateway not found")
    new_active = not bool(gw.get("is_active", False))
    await _adm.db.payment_gateways.update_one(
        {"id": gateway_id},
        {"$set": {"is_active": new_active, "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return {"id": gateway_id, "is_active": new_active}


@router.get("/payment-gateways")
async def get_admin_payment_gateways(current_user: dict = Depends(_adm.require_admin)):
    gateways = await _adm.db.payment_gateways.find({}, {"_id": 0, "api_secret": 0}).to_list(100)
    operator_ids = [g["operator_id"] for g in gateways if g.get("operator_id")]
    operator_map = {}
    if operator_ids:
        operators = await _adm.db.operators.find(
            {"id": {"$in": operator_ids}, "deleted_at": None},
            {"_id": 0, "id": 1, "company_name": 1}
        ).to_list(200)
        operator_map = {op["id"]: op.get("company_name", op["id"]) for op in operators}
    for g in gateways:
        if g.get("api_key"):
            g["api_key"] = g["api_key"][:8] + "****"
        if g.get("operator_id"):
            g["operator_name"] = operator_map.get(g["operator_id"], g["operator_id"])
    return gateways


@router.delete("/payment-gateways/{gateway_id}")
async def delete_admin_payment_gateway(gateway_id: str, current_user: dict = Depends(_adm.require_admin)):
    result = await _adm.db.payment_gateways.delete_one({"id": gateway_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Gateway not found")
    return {"message": "Gateway deleted"}


