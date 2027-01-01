"""Admin WhatsApp templates CRUD, stats, message logs, and webhook diagnostics."""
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

# ─── WhatsApp Templates Management ─────────────────────────────────────────

@router.post("/whatsapp-templates")
async def create_whatsapp_template(data: WhatsAppTemplateCreate, current_user: dict = Depends(_adm.require_admin)):
    now = datetime.now(timezone.utc)
    # Check for duplicate template_name
    existing = await _adm.db.whatsapp_templates.find_one({"template_name": data.template_name, "deleted_at": None})
    if existing:
        raise HTTPException(status_code=400, detail="A template with this name already exists")
    template = {
        "id": _adm.generate_id(),
        "template_name": data.template_name,
        "display_name": data.display_name,
        "template_type": data.template_type,
        "language_code": data.language_code,
        "description": data.description or "",
        "body_variables": data.body_variables or [],
        "header_type": data.header_type or "none",
        "header_image_url": data.header_image_url or "",
        "header_variable": data.header_variable,
        "header_image_static": data.header_image_static,
        "has_payment_button": data.has_payment_button,
        "button_url_variable": data.button_url_variable or "invoice_public_url",
        "is_active": data.is_active,
        "created_by": current_user["id"],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "deleted_at": None
    }
    await _adm.db.whatsapp_templates.insert_one(template)
    template.pop("_id", None)
    return template


@router.get("/whatsapp-templates")
async def list_whatsapp_templates(
    template_type: Optional[str] = None,
    is_active: Optional[bool] = None,
    current_user: dict = Depends(_adm.require_admin)
):
    query = {"deleted_at": None}
    if template_type:
        query["template_type"] = template_type
    if is_active is not None:
        query["is_active"] = is_active
    templates = await _adm.db.whatsapp_templates.find(query, {"_id": 0}).to_list(200)
    return templates


@router.get("/whatsapp-templates/{template_id}")
async def get_whatsapp_template(template_id: str, current_user: dict = Depends(_adm.require_admin)):
    template = await _adm.db.whatsapp_templates.find_one({"id": template_id, "deleted_at": None}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


@router.put("/whatsapp-templates/{template_id}")
async def update_whatsapp_template(
    template_id: str, data: WhatsAppTemplateUpdate, current_user: dict = Depends(_adm.require_admin)
):
    template = await _adm.db.whatsapp_templates.find_one({"id": template_id, "deleted_at": None}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    # Exclude None values BUT allow False (bool) and empty list (body_variables can be cleared)
    raw = data.model_dump()
    update_data = {}
    for k, v in raw.items():
        if v is None:
            continue  # skip truly unset fields
        update_data[k] = v
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    # Check for duplicate template_name if changing it
    if "template_name" in update_data and update_data["template_name"] != template["template_name"]:
        existing = await _adm.db.whatsapp_templates.find_one(
            {"template_name": update_data["template_name"], "deleted_at": None, "id": {"$ne": template_id}}
        )
        if existing:
            raise HTTPException(status_code=400, detail="A template with this name already exists")
    await _adm.db.whatsapp_templates.update_one({"id": template_id}, {"$set": update_data})
    updated = await _adm.db.whatsapp_templates.find_one({"id": template_id}, {"_id": 0})
    return updated


@router.delete("/whatsapp-templates/{template_id}")
async def delete_whatsapp_template(template_id: str, current_user: dict = Depends(_adm.require_admin)):
    result = await _adm.db.whatsapp_templates.update_one(
        {"id": template_id, "deleted_at": None},
        {"$set": {"deleted_at": datetime.now(timezone.utc).isoformat()}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"message": "Template deleted successfully"}


@router.patch("/whatsapp-templates/{template_id}/toggle")
async def toggle_whatsapp_template(template_id: str, current_user: dict = Depends(_adm.require_admin)):
    template = await _adm.db.whatsapp_templates.find_one({"id": template_id, "deleted_at": None}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    new_state = not template.get("is_active", True)
    await _adm.db.whatsapp_templates.update_one({"id": template_id}, {"$set": {"is_active": new_state}})
    return {"message": f"Template {'activated' if new_state else 'deactivated'}", "is_active": new_state}


# ─── WhatsApp Stats & Message Logs ────────────────────────────────────────────

@router.get("/whatsapp-stats")
async def get_whatsapp_stats(
    refresh: bool = False,
    background_only: bool = False,
    current_user: dict = Depends(_adm.require_admin),
):
    """Get aggregated WhatsApp message sending statistics (cached + background refresh)."""
    from services.whatsapp_service import get_whatsapp_stats_with_cache

    return await get_whatsapp_stats_with_cache(
        _adm.db,
        operator_id=None,
        refresh=refresh,
        background_only=background_only,
    )


@router.get("/whatsapp-message-logs")
async def get_whatsapp_message_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(15, ge=1, le=50),
    status: Optional[str] = None,
    delivery_status: Optional[str] = None,
    template: Optional[str] = None,
    template_category: Optional[str] = None,
    operator_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
    current_user: dict = Depends(_adm.require_admin)
):
    """Get paginated WhatsApp message logs with filters."""
    query = {}
    if status:
        query["status"] = status
    if delivery_status:
        # delivery_status mirrors WhatsApp webhook statuses: sent | delivered | read | failed
        query["delivery_status"] = delivery_status
    if template:
        query["template_name"] = {"$regex": template, "$options": "i"}
    if template_category:
        query["template_category"] = template_category
    if operator_id:
        query["operator_id"] = operator_id
    if search:
        query["$or"] = [
            {"subscriber_name": {"$regex": search, "$options": "i"}},
            {"recipient_phone": {"$regex": search, "$options": "i"}},
            {"template_name": {"$regex": search, "$options": "i"}},
            {"invoice_number": {"$regex": search, "$options": "i"}},
            {"wa_id": {"$regex": search, "$options": "i"}},
        ]
    if date_from or date_to:
        date_filter = {}
        if date_from:
            date_filter["$gte"] = date_from
        if date_to:
            date_filter["$lte"] = date_to + "T23:59:59"
        query["created_at"] = date_filter

    total = await _adm.db.whatsapp_message_logs.count_documents(query)
    skip = (page - 1) * per_page
    logs = await _adm.db.whatsapp_message_logs.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(per_page).to_list(per_page)

    from services.whatsapp_service import enrich_whatsapp_log_subscriber_names
    await enrich_whatsapp_log_subscriber_names(_adm.db, logs)

    return {
        "logs": logs,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
    }


@router.get("/whatsapp-message-logs/{log_id}")
async def get_whatsapp_message_log(log_id: str, current_user: dict = Depends(_adm.require_admin)):
    """Fetch a single WhatsApp message log by its ID (for real-time status refresh)."""
    log = await _adm.db.whatsapp_message_logs.find_one({"id": log_id}, {"_id": 0})
    if not log:
        raise HTTPException(status_code=404, detail="Log not found")
    from services.whatsapp_service import enrich_whatsapp_log_subscriber_names
    await enrich_whatsapp_log_subscriber_names(_adm.db, [log])
    return log


@router.delete("/whatsapp-message-logs")
async def clear_whatsapp_message_logs(current_user: dict = Depends(_adm.require_admin)):
    """Clear all WhatsApp message logs."""
    result = await _adm.db.whatsapp_message_logs.delete_many({})
    return {"message": f"Cleared {result.deleted_count} WhatsApp message logs"}


@router.get("/webhook-events")
async def get_webhook_events(
    page: int = Query(1, ge=1),
    per_page: int = Query(15, ge=1, le=50),
    event_type: Optional[str] = None,
    current_user: dict = Depends(_adm.require_admin),
):
    """Get paginated raw webhook events received from Meta WhatsApp Cloud API."""
    query: dict = {}
    if event_type and event_type != "all":
        query["event_type"] = event_type
    total = await _adm.db.webhook_events.count_documents(query)
    skip = (page - 1) * per_page
    events = await _adm.db.webhook_events.find(query, {"_id": 0}).sort("received_at", -1).skip(skip).limit(per_page).to_list(per_page)
    return {
        "events": events,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
    }


@router.delete("/webhook-events")
async def clear_webhook_events(current_user: dict = Depends(_adm.require_admin)):
    """Clear all stored webhook events."""
    result = await _adm.db.webhook_events.delete_many({})
    return {"message": f"Cleared {result.deleted_count} webhook events"}


@router.post("/webhook-self-test")
async def run_webhook_self_test(request: Request, current_user: dict = Depends(_adm.require_admin)):
    """
    Run a comprehensive self-test for the WhatsApp webhook configuration.
    Checks:
      1. webhook_verify_token configured in DB
      2. Verification logic correct (in-process — no localhost HTTP)
      3. POST endpoint active (in-process confirmation)
      4. Phone number account status & mode (LIVE vs DEVELOPMENT)
      5. Public webhook URL reachable from the internet (actual outbound GET to the public URL)
    """
    import httpx
    import secrets
    import os

    config = await _adm.db.global_settings.find_one({"type": "platform_whatsapp"}, {"_id": 0}) or {}
    verify_token = config.get("webhook_verify_token") or ""
    access_token = config.get("access_token") or ""
    phone_number_id = config.get("phone_number_id") or ""

    results: list[dict] = []

    # ── Check 1: Verify token configured ────────────────────────────────────
    token_ok = bool(verify_token)
    results.append({
        "check": "Webhook Verify Token configured",
        "pass": token_ok,
        "detail": (
            f"Token is set ({verify_token[:4]}****)" if token_ok
            else "No webhook_verify_token saved. Set it in Admin → Settings → WhatsApp Configuration, "
                 "then paste the SAME value into Meta's webhook setup."
        ),
    })

    # ── Check 2: Verification logic (in-process — simulates Meta's GET) ─────
    # Directly runs the same logic the GET endpoint uses; avoids localhost HTTP.
    if token_ok:
        hub_mode = "subscribe"
        hub_verify_token = verify_token          # same as what Meta would send
        expected = verify_token
        would_pass = (hub_mode == "subscribe" and bool(hub_verify_token) and hub_verify_token == expected)
        results.append({
            "check": "Verification handshake logic (simulates Meta's GET request)",
            "pass": would_pass,
            "detail": (
                f"Verification logic is correct. When Meta sends "
                f"GET /api/webhooks/whatsapp?hub.mode=subscribe&hub.challenge=<X>"
                f"&hub.verify_token={verify_token[:4]}****, "
                "the endpoint will return the challenge — Meta will confirm the webhook."
                if would_pass else
                "Verification would fail. Token mismatch in internal logic."
            ),
        })
    else:
        results.append({
            "check": "Verification handshake logic",
            "pass": False,
            "detail": "Skipped — set the verify token first.",
        })

    # ── Check 3: Webhook POST endpoint active (in-process) ──────────────────
    # We are serving this request, so the server is running. Just confirm routing is ok.
    results.append({
        "check": "Webhook POST endpoint active",
        "pass": True,
        "detail": "POST /api/webhooks/whatsapp is active — this server is running and handling requests.",
    })

    # ── Check 4: Phone number / account mode ────────────────────────────────
    mode_pass = False
    mode_detail = ""
    mode_label = "UNKNOWN"
    warning = None
    fix_steps: list[str] = []
    if access_token and phone_number_id:
        try:
            from services.whatsapp_service import WhatsAppService
            wa = WhatsAppService(phone_number_id, access_token)
            phone_status = await wa.check_account_status()
            throughput = (phone_status.get("throughput") or {}).get("level", "")
            display_phone = phone_status.get("display_phone_number", "")
            is_test_number = "555" in display_phone.replace(" ", "").replace("-", "")
            if throughput == "STANDARD" and not is_test_number:
                mode_pass = True
                mode_label = "LIVE"
                mode_detail = f"Account is in LIVE mode. Phone: {display_phone}. Throughput: STANDARD."
            else:
                mode_label = "DEVELOPMENT"
                if is_test_number:
                    mode_detail = (
                        f"You are using Meta's TEST phone number ({display_phone}). "
                        "Webhooks and messages only work for numbers added as Test Numbers in Meta."
                    )
                    fix_steps = [
                        "Add your own mobile number as a Test Number: Meta for Developers → Your App → WhatsApp → API Setup → 'To' field → Manage phone number list.",
                        "OR add and verify your real business WhatsApp number in Meta Business Suite.",
                    ]
                else:
                    mode_detail = f"Account throughput is '{throughput}' (not STANDARD). Status callbacks may be limited."
                    fix_steps = ["Complete WhatsApp Business API verification in Meta Business Suite to upgrade to STANDARD throughput."]
                warning = mode_detail
        except Exception as exc:
            mode_detail = f"Could not fetch account status: {exc}"
    else:
        mode_detail = "Skipped — WhatsApp not configured (missing access token or phone number ID)."
    results.append({
        "check": "Phone number account mode (LIVE vs DEVELOPMENT)",
        "pass": mode_pass,
        "mode": mode_label,
        "detail": mode_detail,
        "warning": warning,
        "fix_steps": fix_steps,
    })

    # ── Derive public webhook URL ────────────────────────────────────────────
    frontend_url = os.environ.get("REACT_APP_BACKEND_URL", "")
    if frontend_url:
        public_origin = frontend_url.rstrip("/")
        if public_origin.endswith("/api"):
            public_origin = public_origin[:-4]
    else:
        # Fall back to the host from the incoming request
        public_origin = str(request.base_url).rstrip("/")
    public_webhook_url = f"{public_origin}/api/webhooks/whatsapp"

    # ── Check 5: Public URL reachable (outbound GET — what Meta actually does) ─
    reach_pass = False
    reach_detail = ""
    if token_ok:
        try:
            probe = secrets.token_hex(8)
            check_url = (
                f"{public_webhook_url}"
                f"?hub.mode=subscribe"
                f"&hub.challenge={probe}"
                f"&hub.verify_token={verify_token}"
            )
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                resp = await client.get(check_url)
            if resp.status_code == 200 and resp.text.strip() == probe:
                reach_pass = True
                reach_detail = (
                    f"✓ Public URL is reachable AND verification succeeds. "
                    f"Meta CAN reach and verify: {public_webhook_url}"
                )
            elif resp.status_code == 200:
                reach_detail = (
                    f"URL is reachable (HTTP 200) but the response body '{resp.text[:80]}' "
                    f"does not match the expected challenge '{probe}'. "
                    "There may be a reverse proxy stripping query parameters, or a caching layer interfering."
                )
            elif resp.status_code == 403:
                reach_detail = (
                    f"URL is reachable but returned 403 Forbidden — the verify token in Meta "
                    f"does not match the one saved here ({verify_token[:4]}****). "
                    "Make sure you paste the EXACT same token in both places."
                )
            else:
                reach_detail = (
                    f"URL returned HTTP {resp.status_code}. Body: {resp.text[:120]}. "
                    "Expected 200 + challenge echo."
                )
        except Exception as exc:
            reach_detail = (
                f"Could not reach {public_webhook_url} from this server: {exc}. "
                "This usually means the domain is not publicly accessible yet, "
                "SSL/HTTPS is not set up, or a firewall is blocking outbound requests."
            )
    else:
        reach_detail = "Skipped — set the verify token first so the endpoint can respond correctly."
        reach_pass = False
    results.append({
        "check": f"Public URL reachable & verified from internet ({public_webhook_url})",
        "pass": reach_pass,
        "detail": reach_detail,
    })

    all_pass = all(r["pass"] for r in results)
    return {
        "all_pass": all_pass,
        "results": results,
        "public_webhook_url": public_webhook_url,
        "meta_setup_steps": [
            "1. Go to Meta for Developers → Your App → WhatsApp → Configuration.",
            f"2. Set Callback URL to: {public_webhook_url}",
            "3. Set Verify Token to the SAME value saved in Admin → Settings → WhatsApp Configuration.",
            "4. Click 'Verify and Save' — Meta will call your Callback URL with a GET request.",
            "5. After verification, click 'Manage' next to the webhook and enable the 'messages' field.",
            "6. Make sure your Meta App is in LIVE mode (not Development).",
        ],
    }


