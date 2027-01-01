"""
WhatsApp Business API Service
Handles sending templated messages for invoices, reminders, and notifications
"""
import httpx
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
from services.env_service import get_env_setting

# ─── Template Variable Resolver ───────────────────────────────────────────────

def _fmt_date(value) -> str:
    """Parse datetime, ISO string, or None → 'DD Mon YYYY'."""
    if value is None:
        return ""
    try:
        if isinstance(value, datetime):
            dt = value
        else:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y")
    except (ValueError, TypeError):
        logger.warning(f"_fmt_date: could not parse '{value}'")
        return ""


def _fmt_tenure(line_items: list) -> str:
    """Format line_items service date ranges → 'DD Mon YYYY – DD Mon YYYY' (comma-joined if multiple)."""
    if not line_items:
        return ""
    ranges = []
    for item in line_items:
        start = _fmt_date(item.get("service_start_date"))
        end = _fmt_date(item.get("service_end_date"))
        if start and end:
            ranges.append(f"{start} – {end}")
    return ", ".join(ranges)


def _compute_days_overdue(due_date_value) -> str:
    """Compute days overdue from due_date. Returns '0' if not overdue or date missing."""
    if not due_date_value:
        return "0"
    try:
        from datetime import timezone
        if isinstance(due_date_value, datetime):
            due = due_date_value.replace(tzinfo=timezone.utc) if due_date_value.tzinfo is None else due_date_value
        else:
            due = datetime.fromisoformat(str(due_date_value).replace("Z", "+00:00"))
        delta = (datetime.now(timezone.utc) - due).days
        return str(max(0, delta))
    except (ValueError, TypeError):
        return "0"


KNOWN_INVOICE_VARIABLES = {
    # ── Invoice fields ──────────────────────────────────────────────────────────
    "invoice_number":     lambda inv, sub: inv.get("invoice_number", ""),
    "amount":             lambda inv, sub: f"₹{(inv.get('final_amount') or 0):,.2f}",
    "amount_raw":         lambda inv, sub: f"{(inv.get('final_amount') or 0):,.2f}",
    "due_date":           lambda inv, sub: _fmt_date(inv.get("due_date")),
    "days_overdue":       lambda inv, sub: _compute_days_overdue(inv.get("due_date")),
    "plan_name":          lambda inv, sub: ", ".join(
        li["plan_name"] for li in inv.get("line_items", []) if li.get("plan_name")
    ) or inv.get("plan_name", ""),
    "tenure":             lambda inv, sub: _fmt_tenure(inv.get("line_items", [])),
    "invoice_date":       lambda inv, sub: _fmt_date(inv.get("created_at") or inv.get("invoice_date")),
    "payment_link":       lambda inv, sub: inv.get("payment_link", "") or "",
    # Full public URL to the invoice view page (e.g. https://site.com/invoice/INV-001)
    # Injected by the calling endpoint before resolving variables
    "invoice_public_url": lambda inv, sub: inv.get("invoice_public_url", "") or inv.get("payment_link", "") or "",
    "invoice_status":     lambda inv, sub: (inv.get("status") or "").capitalize(),
    # ── Partial-payment fields ───────────────────────────────────────────────
    "amount_paid":        lambda inv, sub: f"₹{(inv.get('amount_paid') or 0):,.2f}",
    "amount_paid_raw":    lambda inv, sub: f"{(inv.get('amount_paid') or 0):,.2f}",
    "balance_due":        lambda inv, sub: f"₹{max(0, (inv.get('final_amount') or 0) - (inv.get('amount_paid') or 0)):,.2f}",
    "balance_due_raw":    lambda inv, sub: f"{max(0, (inv.get('final_amount') or 0) - (inv.get('amount_paid') or 0)):,.2f}",

    # ── Customer / Subscriber fields ─────────────────────────────────────────
    "customer_name":      lambda inv, sub: sub.get("name", ""),
    "customer_email":     lambda inv, sub: sub.get("email", "") or "",
    "customer_phone":     lambda inv, sub: sub.get("whatsapp_number", "") or "",
    "customer_address":   lambda inv, sub: sub.get("address", "") or "",
    "customer_plan":      lambda inv, sub: ", ".join(
        (p.get("plan_name") or p.get("name") or "") for p in (sub.get("plans") or []) if p.get("status") == "active"
    ) or "",

    # ── Operator / Business fields ────────────────────────────────────────────
    # These are injected into inv["_operator"] by resolve_template_variables
    # before this lambda runs, so inv.get("_operator") is always safe to call.
    "operator_name":          lambda inv, sub: (inv.get("_operator") or {}).get("company_name", ""),
    "operator_phone":         lambda inv, sub: (inv.get("_operator") or {}).get("phone", "") or "",
    "operator_email":         lambda inv, sub: (inv.get("_operator") or {}).get("email", "") or "",
    "operator_owner":         lambda inv, sub: (inv.get("_operator") or {}).get("owner_name", "") or "",
    "operator_address":       lambda inv, sub: (inv.get("_operator") or {}).get("address", "") or "",
    "operator_gst":           lambda inv, sub: (inv.get("_operator") or {}).get("gst_number", "") or "",
    "operator_upi_id":        lambda inv, sub: (inv.get("_operator") or {}).get("upi_id", "") or "",
    "operator_bank_name":     lambda inv, sub: (inv.get("_operator") or {}).get("bank_name", "") or "",
    "operator_bank_account":  lambda inv, sub: (inv.get("_operator") or {}).get("bank_account_number", "") or "",
    "operator_ifsc":          lambda inv, sub: (inv.get("_operator") or {}).get("bank_ifsc", "") or "",
    "operator_business_type": lambda inv, sub: (inv.get("_operator") or {}).get("business_type", "") or "",
    
    # ── Announcement fields ────────────────────────────────────────────────────
    "announcement_title":     lambda inv, sub: inv.get("title", ""),
    "announcement_text":      lambda inv, sub: inv.get("message", ""),
    "announcement_message":   lambda inv, sub: inv.get("message", ""),  # alias for convenience
}


async def resolve_template_variables(
    db,
    body_variables: list,
    invoice: dict,
    subscriber: dict,
    header_variable: Optional[str] = None
) -> Dict[str, Any]:
    """
    Resolve body variables + an optional header variable.
    Automatically fetches operator data when any operator_* variable is used.
    Injects operator doc into invoice["_operator"] so lambdas can access it.
    """
    needed_variables = set(body_variables)
    if header_variable:
        needed_variables.add(header_variable)

    # ── Fetch company logo if needed ──────────────────────────────────────────
    logo_url = ""
    if "company_logo" in needed_variables:
        settings = await db.invoice_settings.find_one(
            {"operator_id": invoice.get("operator_id")}, {"_id": 0}
        )
        logo_url = (settings or {}).get("logo_url", "")

    # ── Fetch operator data if any operator_* variable is used ───────────────
    needs_operator = any(k.startswith("operator_") for k in needed_variables)
    if needs_operator and not invoice.get("_operator"):
        operator_id = invoice.get("operator_id")
        if operator_id:
            op = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
            # Attach to invoice dict (mutable copy to avoid polluting caller's dict)
            invoice = {**invoice, "_operator": op or {}}

    def _resolve(key):
        if key == "company_logo":
            return logo_url
        resolver = KNOWN_INVOICE_VARIABLES.get(key)
        if resolver:
            return resolver(invoice, subscriber)
        return key   # fallback: return the variable name itself if unknown

    resolved_body = [_resolve(key) for key in body_variables]

    resolved_header = None
    if header_variable:
        resolved_header = _resolve(header_variable)

    return {
        "body": resolved_body,
        "header": resolved_header
    }


class WhatsAppService:
    """Service for WhatsApp Business API Cloud interactions"""
    
    BASE_URL = "https://graph.facebook.com/v20.0"
    
    def __init__(self, phone_number_id: str, access_token: str):
        self.phone_number_id = phone_number_id
        self.access_token = access_token
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
    
    async def send_text_message(
        self,
        recipient_phone: str,
        message_text: str
    ) -> Dict[str, Any]:
        """
        Send a simple text message (only within 24-hour window)
        
        Args:
            recipient_phone: Phone number in E.164 format (without +)
            message_text: Message content (max 4096 chars)
        """
        payload = {
            "messaging_product": "whatsapp",
            "to": self._normalize_phone(recipient_phone),
            "type": "text",
            "text": {
                "preview_url": False,
                "body": message_text
            }
        }
        
        return await self._send_request(payload)
    
    async def send_template_message(
        self,
        recipient_phone: str,
        template_name: str,
        language_code: str = "en",
        variables: Optional[List[str]] = None,
        header_params: Optional[List[Any]] = None,
        header_type: str = "text", # text, image, document, video
        button_params: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        Send a pre-approved template message
        
        Args:
            recipient_phone: Phone in E.164 format
            template_name: Approved template name
            language_code: Language code (e.g., 'en', 'hi')
            variables: Body text variables
            header_params: Header variables
            header_type: Type of header component (text, image, etc.)
            button_params: Button variables
        """
        components = []
        
        # Header component
        # IMPORTANT: For image headers, WhatsApp API ALWAYS requires the header component
        # with the image URL — even for "static/fixed" images. Omitting the header component
        # causes: "header: Format mismatch, expected IMAGE, received UNKNOWN"
        if header_type not in ("none",):
            if header_type == "image":
                image_url = str(header_params[0]) if (header_params and header_params[0]) else ""
                image_url = await self._ensure_absolute_url(image_url)

                if not image_url:
                    logger.warning(
                        "send_template_message: header_type=image but image_url is empty — "
                        "skipping header (this will cause a WhatsApp API error if template expects IMAGE header)"
                    )
                else:
                    components.append({
                        "type": "header",
                        "parameters": [
                            {
                                "type": "image",
                                "image": {"link": image_url}
                            }
                        ]
                    })
            elif header_type == "text":
                if header_params:
                    components.append({
                        "type": "header",
                        "parameters": [
                            {"type": "text", "text": str(p)} for p in header_params
                        ]
                    })
        
        # Body component
        if variables:
            components.append({
                "type": "body",
                "parameters": [
                    {"type": "text", "text": str(v)} for v in variables
                ]
            })
        
        # Button component
        if button_params:
            for idx, btn in enumerate(button_params):
                components.append({
                    "type": "button",
                    "sub_type": btn.get("sub_type", "url"),
                    "index": str(idx),
                    "parameters": btn.get("parameters", [])
                })
        
        payload = {
            "messaging_product": "whatsapp",
            "to": self._normalize_phone(recipient_phone),
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code}
            }
        }
        
        if components:
            payload["template"]["components"] = components
        
        return await self._send_request(payload)
    
    async def send_invoice_notification(
        self,
        recipient_phone: str,
        customer_name: str,
        invoice_number: str,
        amount: str,
        due_date: str,
        payment_link: str = None,
        template_name_override: str = None,
        header_params: Optional[List[Any]] = None,
        header_type: str = "text"
    ) -> Dict[str, Any]:
        """
        Send invoice notification template
        
        Template should be pre-approved with variables:
        {{1}} - Customer name
        {{2}} - Invoice number
        {{3}} - Amount
        {{4}} - Due date
        """
        variables = [customer_name, invoice_number, amount, due_date]
        
        button_params = None
        if payment_link:
            # If template has a URL button, add payment link
            button_params = [{
                "sub_type": "url",
                "parameters": [{"type": "text", "text": payment_link}]
            }]
        
        return await self.send_template_message(
            recipient_phone=recipient_phone,
            template_name=template_name_override or "invoice_notification",
            variables=variables,
            header_params=header_params,
            header_type=header_type,
            button_params=button_params
        )
    
    async def send_payment_reminder(
        self,
        recipient_phone: str,
        customer_name: str,
        invoice_number: str,
        amount_due: str,
        days_overdue: str,
        payment_link: str = None,
        template_name_override: str = None,
        header_params: Optional[List[Any]] = None,
        header_type: str = "text"
    ) -> Dict[str, Any]:
        """
        Send payment reminder template
        
        Template variables:
        {{1}} - Customer name
        {{2}} - Invoice number
        {{3}} - Amount due
        {{4}} - Days overdue
        """
        variables = [customer_name, invoice_number, amount_due, days_overdue]
        
        button_params = None
        if payment_link:
            button_params = [{
                "sub_type": "url",
                "parameters": [{"type": "text", "text": payment_link}]
            }]
        
        return await self.send_template_message(
            recipient_phone=recipient_phone,
            template_name=template_name_override or "payment_reminder",
            variables=variables,
            header_params=header_params,
            header_type=header_type,
            button_params=button_params
        )
    
    async def send_payment_confirmation(
        self,
        recipient_phone: str,
        customer_name: str,
        invoice_number: str,
        amount_paid: str,
        payment_date: str
    ) -> Dict[str, Any]:
        """Send payment confirmation template"""
        return await self.send_template_message(
            recipient_phone=recipient_phone,
            template_name="payment_confirmation",
            variables=[customer_name, invoice_number, amount_paid, payment_date]
        )
    
    async def send_bulk_messages(
        self,
        messages: List[Dict[str, Any]],
        template_name: str,
        rate_limit_delay: float = 0.1
    ) -> Dict[str, Any]:
        """
        Send multiple messages with rate limiting
        
        Args:
            messages: List of dicts with 'phone' and 'variables'
            template_name: Template to use
            rate_limit_delay: Seconds between messages
        
        Returns:
            Summary with success/failure counts
        """
        import asyncio
        
        results = {
            "total": len(messages),
            "sent": 0,
            "failed": 0,
            "errors": []
        }
        
        for msg in messages:
            try:
                await self.send_template_message(
                    recipient_phone=msg["phone"],
                    template_name=template_name,
                    variables=msg.get("variables", [])
                )
                results["sent"] += 1
                await asyncio.sleep(rate_limit_delay)
            except Exception as e:
                results["failed"] += 1
                results["errors"].append({
                    "phone": msg["phone"],
                    "error": str(e)
                })
        
        return results
    
    async def _send_request(self, payload: Dict) -> Dict[str, Any]:
        """Send request to WhatsApp API"""
        url = f"{self.BASE_URL}/{self.phone_number_id}/messages"
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                headers=self.headers,
                json=payload,
                timeout=30.0
            )
            
            if response.status_code != 200:
                error_body = response.text
                logger.error(f"WhatsApp API error: {error_body}")
                try:
                    error_json = response.json()
                    error_msg = error_json.get("error", {}).get("error_data", {}).get("details", "") or error_json.get("error", {}).get("message", "")
                    if error_msg:
                        raise Exception(f"WhatsApp API error ({response.status_code}): {error_msg}")
                except (ValueError, KeyError):
                    pass
                raise Exception(f"WhatsApp API error: {response.status_code} - {error_body}")

            result = response.json()
            # Log successful send with recipient and message ID for traceability
            msg_id = (result.get("messages") or [{}])[0].get("id", "")
            wa_id = (result.get("contacts") or [{}])[0].get("wa_id", "")
            to_input = (result.get("contacts") or [{}])[0].get("input", payload.get("to", ""))
            logger.info(
                f"WhatsApp message sent | to={to_input} | wa_id={wa_id} | msg_id={msg_id} | template={payload.get('template', {}).get('name', '')}"
            )
            return result

    async def check_account_status(self) -> Dict[str, Any]:
        """Fetch phone number status from Meta — tells us if account is in live vs development mode."""
        url = (
            f"{self.BASE_URL}/{self.phone_number_id}"
            "?fields=verified_name,code_verification_status,display_phone_number,"
            "quality_rating,platform_type,throughput,status"
        )
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=self.headers, timeout=30.0)
            return response.json()

    async def check_waba_status(self, waba_id: str) -> Dict[str, Any]:
        """Fetch WhatsApp Business Account details."""
        url = f"{self.BASE_URL}/{waba_id}?fields=id,name,message_template_namespace,account_review_status,primary_funding_id,timezone_id"
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=self.headers, timeout=30.0)
            return response.json()
    
    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number to E.164 format without +"""
        # Remove common formatting
        cleaned = ''.join(c for c in phone if c.isdigit())
        # Add India country code if not present
        if len(cleaned) == 10:
            cleaned = "91" + cleaned
        return cleaned

    async def _ensure_absolute_url(self, path: str) -> str:
        """Convert relative path /uploads/... to absolute URL using app_url setting."""
        if path.startswith("http"):
            return path
        
        base_url = await get_env_setting("api_base_url")
        if not base_url:
            # Fallback to a common default or try to detect
            # In a real prod env, api_base_url should be set in Env settings
            base_url = "http://localhost:8000" 
            
        base_url = base_url.rstrip("/")
        if not path.startswith("/"):
            path = "/" + path
            
        return f"{base_url}{path}"


def get_whatsapp_service(phone_number_id: str, access_token: str) -> Optional[WhatsAppService]:
    """Factory function to create WhatsAppService"""
    if not phone_number_id or not access_token:
        return None
    return WhatsAppService(phone_number_id, access_token)


async def get_whatsapp_service_async() -> Optional[WhatsAppService]:
    """Async factory that fetches credentials from DB/Env"""
    phone_id = await get_env_setting("whatsapp_phone_number_id")
    token = await get_env_setting("whatsapp_access_token")
    
    if not phone_id or not token:
        return None
    return WhatsAppService(phone_id, token)


async def log_whatsapp_message(
    db,
    *,
    operator_id: Optional[str] = None,
    template_name: str = "",
    template_category: str = "",
    recipient_phone: str = "",
    status: str,  # "sent" | "failed"
    message_id: str = "",
    wa_id: str = "",
    error_message: str = "",
    invoice_id: Optional[str] = None,
    invoice_number: str = "",
    trigger: str = "manual",  # "cron", "manual", "auto_invoice"
    subscriber_id: Optional[str] = None,
    subscriber_name: Optional[str] = None,
) -> None:
    """Log a WhatsApp message send attempt to the whatsapp_message_logs collection."""
    try:
        from utils import generate_id
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        log = {
            "id": generate_id(),
            "operator_id": operator_id,
            "template_name": template_name,
            "template_category": template_category,
            "recipient_phone": recipient_phone,
            "subscriber_id": subscriber_id,
            "subscriber_name": subscriber_name,
            "status": status,
            "delivery_status": status,
            "message_id": message_id,
            "wa_id": wa_id,
            "error_message": error_message,
            "error_code": None,
            "error_title": None,
            "delivered_at": None,
            "read_at": None,
            "failed_at": None,
            "events": [{"status": status, "timestamp": now_iso, "source": "send_api"}],
            "invoice_id": invoice_id,
            "invoice_number": invoice_number,
            "trigger": trigger,
            "created_at": now_iso,
            "ttl_indexed_at": now,
        }
        await db.whatsapp_message_logs.insert_one(log)
    except Exception as e:
        logger.warning(f"Failed to log WhatsApp message to DB: {e}")


def _phone_tail10(phone: Optional[str]) -> str:
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else digits


async def enrich_whatsapp_log_subscriber_names(db, logs: list[dict]) -> list[dict]:
    """
    Batch-populate `subscriber_name` on WhatsApp message logs that do not already store it.
    Resolution order: invoice lookup -> subscriber/deleted_subscriber by subscriber_id ->
    subscriber/deleted_subscriber by (operator_id, normalized phone).
    """
    if not logs:
        return logs

    missing = [
        log for log in logs
        if not log.get("subscriber_name")
        and not str(log.get("template_category") or "").startswith("operator_")
    ]
    if not missing:
        return logs

    # 1. Batch-resolve missing subscriber_id / subscriber_name via invoice_id
    inv_ids = list({
        log["invoice_id"] for log in missing
        if not log.get("subscriber_id") and log.get("invoice_id")
    })
    inv_map: dict[str, dict] = {}
    if inv_ids:
        inv_docs = await db.invoices.find(
            {"id": {"$in": inv_ids}},
            {"_id": 0, "id": 1, "subscriber_id": 1, "subscriber_name": 1},
        ).to_list(len(inv_ids))
        inv_map = {d["id"]: d for d in inv_docs if d.get("id")}

    for log in missing:
        if not log.get("subscriber_id") and log.get("invoice_id") in inv_map:
            inv = inv_map[log["invoice_id"]]
            if inv.get("subscriber_id"):
                log["subscriber_id"] = inv["subscriber_id"]
            if inv.get("subscriber_name"):
                log["subscriber_name"] = inv["subscriber_name"]

    # 2. Batch-lookup subscribers & deleted_subscribers by subscriber_id
    sub_ids = list({
        log["subscriber_id"] for log in missing
        if not log.get("subscriber_name") and log.get("subscriber_id")
    })
    sub_name_map: dict[str, str] = {}
    if sub_ids:
        active_subs = await db.subscribers.find(
            {"id": {"$in": sub_ids}},
            {"_id": 0, "id": 1, "name": 1},
        ).to_list(len(sub_ids))
        for s in active_subs:
            if s.get("id") and s.get("name"):
                sub_name_map[s["id"]] = s["name"]

        unresolved_ids = [sid for sid in sub_ids if sid not in sub_name_map]
        if unresolved_ids:
            deleted_subs = await db.deleted_subscribers.find(
                {"id": {"$in": unresolved_ids}},
                {"_id": 0, "id": 1, "name": 1},
            ).to_list(len(unresolved_ids))
            for s in deleted_subs:
                if s.get("id") and s.get("name"):
                    sub_name_map[s["id"]] = s["name"]

        for log in missing:
            sid = log.get("subscriber_id")
            if not log.get("subscriber_name") and sid and sid in sub_name_map:
                log["subscriber_name"] = sub_name_map[sid]

    # 3. Fallback: batch-lookup by recipient_phone (for announcement / legacy logs without ids)
    still_missing = [
        log for log in missing
        if not log.get("subscriber_name") and _phone_tail10(log.get("recipient_phone"))
    ]
    if still_missing:
        op_ids = list({log["operator_id"] for log in still_missing if log.get("operator_id")})
        tails = list({_phone_tail10(log.get("recipient_phone")) for log in still_missing})
        phone_query: dict = {
            "whatsapp_number": {"$regex": f"({'|'.join(tails)})$"}
        }
        if op_ids:
            phone_query["operator_id"] = {"$in": op_ids}
        phone_map: dict[tuple[Optional[str], str], str] = {}
        for coll in (db.subscribers, db.deleted_subscribers):
            docs = await coll.find(
                phone_query,
                {"_id": 0, "operator_id": 1, "whatsapp_number": 1, "name": 1},
            ).to_list(len(still_missing) * 5)
            for d in docs:
                tail = _phone_tail10(d.get("whatsapp_number"))
                if tail and d.get("name"):
                    phone_map.setdefault((d.get("operator_id"), tail), d["name"])
                    phone_map.setdefault((None, tail), d["name"])

        for log in still_missing:
            tail = _phone_tail10(log.get("recipient_phone"))
            name = phone_map.get((log.get("operator_id"), tail)) or phone_map.get((None, tail))
            if name:
                log["subscriber_name"] = name

    return logs


async def build_wa_send_params(
    db,
    tmpl_doc: Optional[dict],
    invoice: dict,
    subscriber: dict,
    invoice_public_url: Optional[str] = None,
) -> dict:
    """
    Build (variables, header_params, header_type, btn_params, language_code, template_name)
    from a template document + invoice/subscriber.
    
    Call this before invoking send_template_message to get a consistent set of params
    that correctly handles:
      - static header images (header_image_static=True)
      - dynamic header images/text
      - button URL variable (invoice_public_url vs invoice_number)
      - all known KNOWN_INVOICE_VARIABLES
    
    `invoice_public_url` should be set externally (from request or env setting).
    It is injected into the invoice dict as "invoice_public_url" for variable resolution.
    """
    if invoice_public_url:
        invoice = {**invoice, "invoice_public_url": invoice_public_url}

    body_vars = (tmpl_doc or {}).get("body_variables") or []
    header_type = (tmpl_doc or {}).get("header_type", "none")
    language_code = (tmpl_doc or {}).get("language_code", "en")
    template_name = (tmpl_doc or {}).get("template_name", "invoice_notification")

    # Resolve body variables
    res = await resolve_template_variables(db, body_vars, invoice, subscriber)
    variables = res["body"]

    # Resolve header params
    # Priority: header_image_url (fixed/static URL stored in template) > header_variable (per-invoice dynamic)
    header_params = None
    if header_type == "image":
        header_image_url = (tmpl_doc or {}).get("header_image_url", "") or ""
        if header_image_url:
            # Use the fixed URL stored in the template settings
            header_params = [header_image_url]
        elif (tmpl_doc or {}).get("header_variable"):
            # Resolve the per-invoice variable
            res_hdr = await resolve_template_variables(
                db, [], invoice, subscriber,
                header_variable=(tmpl_doc or {}).get("header_variable")
            )
            if res_hdr.get("header"):
                header_params = [res_hdr["header"]]
    elif header_type == "text":
        if (tmpl_doc or {}).get("header_variable"):
            res_hdr = await resolve_template_variables(
                db, [], invoice, subscriber,
                header_variable=(tmpl_doc or {}).get("header_variable")
            )
            if res_hdr.get("header"):
                header_params = [res_hdr["header"]]

    # Build button params
    btn_params = None
    if (tmpl_doc or {}).get("has_payment_button"):
        btn_url_var = (tmpl_doc or {}).get("button_url_variable", "invoice_public_url")
        if btn_url_var == "invoice_number":
            btn_url = invoice.get("invoice_number", "")
        else:
            btn_url = invoice_public_url or invoice.get("invoice_public_url", "") or ""
        if btn_url:
            btn_params = [{"sub_type": "url", "parameters": [{"type": "text", "text": btn_url}]}]

    return {
        "variables": variables,
        "header_params": header_params,
        "header_type": header_type,
        "btn_params": btn_params,
        "language_code": language_code,
        "template_name": template_name,
        "body_vars": body_vars,
    }


# ─── Shared WhatsApp Stats Computation & Background Cache ────────────────────

WHATSAPP_LOG_RETENTION_MONTHS = 3


def _stats_cache_scope(operator_id: Optional[str] = None) -> str:
    return f"operator:{operator_id}" if operator_id else "admin"


async def compute_whatsapp_stats(target_db, operator_id: Optional[str] = None) -> dict:
    """Compute WhatsApp message stats preserving the UI schema for Admin and Operator pages."""
    from datetime import timedelta

    base_q: Dict[str, Any] = {"operator_id": operator_id} if operator_id else {}
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%dT00:00:00")
    month_str = now.strftime("%Y-%m-01T00:00:00")

    total = await target_db.whatsapp_message_logs.count_documents(base_q)
    total_today = await target_db.whatsapp_message_logs.count_documents({**base_q, "created_at": {"$gte": today_str}})
    total_month = await target_db.whatsapp_message_logs.count_documents({**base_q, "created_at": {"$gte": month_str}})
    total_sent = await target_db.whatsapp_message_logs.count_documents({**base_q, "status": "sent"})
    total_failed = await target_db.whatsapp_message_logs.count_documents({**base_q, "status": "failed"})

    match_stage = [{"$match": base_q}] if base_q else []

    by_template = {}
    if not operator_id:
        templates_pipeline = [
            *match_stage,
            {"$group": {"_id": "$template_name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10},
        ]
        templates_agg = await target_db.whatsapp_message_logs.aggregate(templates_pipeline).to_list(10)
        by_template = {t["_id"]: t["count"] for t in templates_agg if t.get("_id")}

    categories_pipeline = [
        *match_stage,
        {"$group": {"_id": "$template_category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    categories_agg = await target_db.whatsapp_message_logs.aggregate(categories_pipeline).to_list(20)
    by_category = {c["_id"]: c["count"] for c in categories_agg if c.get("_id")}

    trigger_pipeline = [
        *match_stage,
        {"$group": {"_id": "$trigger", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    trigger_agg = await target_db.whatsapp_message_logs.aggregate(trigger_pipeline).to_list(10)
    by_trigger = {t["_id"]: t["count"] for t in trigger_agg if t.get("_id")}

    seven_days_ago = (now - timedelta(days=6)).strftime("%Y-%m-%dT00:00:00")
    recent_pipeline = [
        {"$match": {**base_q, "created_at": {"$gte": seven_days_ago}}},
        {"$group": {
            "_id": {"$substr": ["$created_at", 0, 10]},
            "sent": {"$sum": {"$cond": [{"$eq": ["$status", "sent"]}, 1, 0]}},
            "failed": {"$sum": {"$cond": [{"$eq": ["$status", "failed"]}, 1, 0]}},
        }},
        {"$sort": {"_id": 1}},
    ]
    recent_agg = await target_db.whatsapp_message_logs.aggregate(recent_pipeline).to_list(7)
    recent_7_days = [{"date": r["_id"], "sent": r["sent"], "failed": r["failed"]} for r in recent_agg]

    result = {
        "total": total,
        "today": total_today,
        "this_month": total_month,
        "sent": total_sent,
        "failed": total_failed,
        "success_rate": round(total_sent / total * 100, 1) if total > 0 else 0,
        "by_category": by_category,
        "by_trigger": by_trigger,
        "recent_7_days": recent_7_days,
        "refreshed_at": now.isoformat(),
        "retention_months": WHATSAPP_LOG_RETENTION_MONTHS,
    }
    if not operator_id:
        result["by_template"] = by_template
    return result


async def refresh_whatsapp_stats_cache(target_db, operator_id: Optional[str] = None) -> dict:
    """Compute fresh WhatsApp stats and persist them in global_settings cache."""
    scope = _stats_cache_scope(operator_id)
    stats = await compute_whatsapp_stats(target_db, operator_id=operator_id)
    doc = {
        "type": "whatsapp_stats_cache",
        "scope": scope,
        "operator_id": operator_id,
        "stats": stats,
        "updated_at": stats["refreshed_at"],
    }
    await target_db.global_settings.update_one(
        {"type": "whatsapp_stats_cache", "scope": scope},
        {"$set": doc},
        upsert=True,
    )
    return stats


async def get_whatsapp_stats_with_cache(
    target_db,
    *,
    operator_id: Optional[str] = None,
    refresh: bool = False,
    background_only: bool = False,
) -> dict:
    """
    Manage WhatsApp stats snapshots without blocking the UI with unnecessary auto-recomputes:
      - background_only=True: spawn a daemon thread to update cache in the background and return immediately.
      - refresh=True: compute fresh stats immediately, update cache, and return the new stats.
      - default (initial page load): return cached stats immediately if available (while spawning a
        background refresh thread), or compute once if no cache exists yet.
    """
    from services.background_runner import spawn_background_thread

    scope = _stats_cache_scope(operator_id)
    job_name = f"wa_stats_refresh:{scope}"

    if background_only:
        run_id, _ = spawn_background_thread(
            lambda wdb: refresh_whatsapp_stats_cache(wdb, operator_id=operator_id),
            name=job_name,
            target_db=target_db,
            prevent_overlap=True,
        )
        return {
            "status": "refreshing_in_background",
            "background": True,
            "run_id": run_id,
            "retention_months": WHATSAPP_LOG_RETENTION_MONTHS,
        }

    if refresh:
        return await refresh_whatsapp_stats_cache(target_db, operator_id=operator_id)

    cached = await target_db.global_settings.find_one(
        {"type": "whatsapp_stats_cache", "scope": scope},
        {"_id": 0},
    )
    if cached and isinstance(cached.get("stats"), dict):
        # Refresh silently in a background thread so the next manual refresh gets fresh numbers
        spawn_background_thread(
            lambda wdb: refresh_whatsapp_stats_cache(wdb, operator_id=operator_id),
            name=job_name,
            target_db=target_db,
            prevent_overlap=True,
        )
        return {
            **cached["stats"],
            "cached": True,
            "retention_months": cached["stats"].get("retention_months", WHATSAPP_LOG_RETENTION_MONTHS),
        }

    return await refresh_whatsapp_stats_cache(target_db, operator_id=operator_id)
