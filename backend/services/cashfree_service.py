"""
Cashfree Payment Gateway Service (PG API v2023-08-01)
Handles Cashfree order creation, payment verification, payment links, webhooks, and QR generation.
"""
import base64
import hashlib
import hmac
import io
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
import qrcode

logger = logging.getLogger(__name__)


def _clean_identifier(value: str, fallback: str = "id", max_len: int = 45) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", str(value or "").strip())
    return (cleaned or fallback)[:max_len]


def _clean_phone(phone: Optional[str]) -> str:
    digits = re.sub(r"\D", "", str(phone or ""))
    if len(digits) >= 10:
        return digits[-10:]
    return "9999999999"


class CashfreeService:
    """Async client for Cashfree Payment Gateway REST API (2023-08-01)."""

    SANDBOX_BASE_URL = "https://sandbox.cashfree.com/pg"
    PRODUCTION_BASE_URL = "https://api.cashfree.com/pg"
    API_VERSION = "2023-08-01"

    def __init__(self, app_id: str, secret_key: str, environment: Optional[str] = None):
        self.app_id = (app_id or "").strip()
        self.secret_key = (secret_key or "").strip()
        self.environment = self._resolve_environment(environment, self.secret_key)
        self.base_url = (
            self.SANDBOX_BASE_URL if self.environment == "sandbox" else self.PRODUCTION_BASE_URL
        )

    @staticmethod
    def _resolve_environment(explicit_env: Optional[str], secret_key: str) -> str:
        env = (explicit_env or os.environ.get("CASHFREE_ENV") or "").strip().lower()
        if env in ("sandbox", "test", "uat"):
            return "sandbox"
        if env in ("production", "prod", "live"):
            return "production"
        if secret_key.startswith("cfsk_ma_test_") or secret_key.lower().startswith("test_"):
            return "sandbox"
        return "production"

    def _headers(self) -> Dict[str, str]:
        return {
            "x-client-id": self.app_id,
            "x-client-secret": self.secret_key,
            "x-api-version": self.API_VERSION,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _request(self, method: str, path: str, json_body: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}{path}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.request(method, url, headers=self._headers(), json=json_body)
        if resp.status_code >= 400:
            detail = resp.text
            try:
                data = resp.json()
                detail = data.get("message") or data.get("code") or detail
            except Exception:
                pass
            logger.error("Cashfree API %s %s failed (%s): %s", method, path, resp.status_code, detail)
            raise RuntimeError(f"Cashfree API error: {detail}")
        return resp.json()

    async def create_order(
        self,
        *,
        order_id: str,
        amount: float,
        currency: str = "INR",
        customer_id: str = "customer",
        customer_name: str = "",
        customer_email: str = "",
        customer_phone: str = "",
        order_note: str = "",
        return_url: Optional[str] = None,
        notify_url: Optional[str] = None,
        order_tags: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a Cashfree PG order and return payment_session_id + cf_order_id."""
        clean_order_id = _clean_identifier(order_id, fallback="order", max_len=45)
        clean_customer_id = _clean_identifier(customer_id, fallback="cust", max_len=45)
        customer_details: Dict[str, Any] = {
            "customer_id": clean_customer_id,
            "customer_name": (customer_name or "Customer").strip()[:100] or "Customer",
            "customer_phone": _clean_phone(customer_phone),
        }
        if customer_email and "@" in customer_email:
            customer_details["customer_email"] = customer_email.strip()[:100]

        payload: Dict[str, Any] = {
            "order_id": clean_order_id,
            "order_amount": round(float(amount), 2),
            "order_currency": currency or "INR",
            "customer_details": customer_details,
        }
        if order_note:
            payload["order_note"] = str(order_note)[:250]

        order_meta: Dict[str, str] = {}
        if return_url:
            order_meta["return_url"] = return_url
        if notify_url:
            order_meta["notify_url"] = notify_url
        if order_meta:
            payload["order_meta"] = order_meta

        if order_tags:
            payload["order_tags"] = {
                str(k)[:32]: str(v)[:250]
                for k, v in order_tags.items()
                if v is not None
            }

        data = await self._request("POST", "/orders", json_body=payload)
        return {
            **data,
            "id": data.get("order_id") or clean_order_id,
            "cf_order_id": data.get("cf_order_id"),
            "payment_session_id": data.get("payment_session_id"),
            "environment": self.environment,
        }

    async def get_order(self, order_id: str) -> Dict[str, Any]:
        """Fetch order details from Cashfree."""
        return await self._request("GET", f"/orders/{order_id}")

    async def get_order_payments(self, order_id: str) -> List[Dict[str, Any]]:
        """Fetch payment attempts associated with an order."""
        data = await self._request("GET", f"/orders/{order_id}/payments")
        return data if isinstance(data, list) else []

    async def verify_order_paid(self, order_id: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Verify with Cashfree that an order is PAID and return (True, payment_dict)."""
        try:
            order = await self.get_order(order_id)
        except Exception as exc:
            logger.warning("Failed to fetch Cashfree order %s: %s", order_id, exc)
            return False, None

        payments: List[Dict[str, Any]] = []
        try:
            payments = await self.get_order_payments(order_id)
        except Exception:
            payments = []

        success_payment = next(
            (p for p in payments if str(p.get("payment_status") or "").upper() == "SUCCESS"),
            None,
        )
        is_paid = str(order.get("order_status") or "").upper() == "PAID" or success_payment is not None
        if not is_paid:
            return False, None

        resolved_payment = success_payment or {
            "cf_payment_id": str(order.get("cf_order_id") or order_id),
            "payment_status": order.get("order_status", "PAID"),
            "payment_amount": order.get("order_amount"),
        }
        return True, resolved_payment

    async def create_payment_link(
        self,
        *,
        link_id: str,
        amount: float,
        currency: str = "INR",
        purpose: str = "Invoice Payment",
        customer_name: str = "",
        customer_email: str = "",
        customer_phone: str = "",
        return_url: Optional[str] = None,
        notify_url: Optional[str] = None,
        notes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a Cashfree Payment Link and normalize id/short_url keys."""
        clean_link_id = _clean_identifier(link_id, fallback="link", max_len=45)
        customer_details: Dict[str, Any] = {
            "customer_name": (customer_name or "Customer").strip()[:100] or "Customer",
            "customer_phone": _clean_phone(customer_phone),
        }
        if customer_email and "@" in customer_email:
            customer_details["customer_email"] = customer_email.strip()[:100]

        payload: Dict[str, Any] = {
            "link_id": clean_link_id,
            "link_amount": round(float(amount), 2),
            "link_currency": currency or "INR",
            "link_purpose": (purpose or "Invoice Payment")[:500],
            "customer_details": customer_details,
            "link_notify": {"send_sms": False, "send_email": False},
        }
        link_meta: Dict[str, str] = {}
        if return_url:
            link_meta["return_url"] = return_url
        if notify_url:
            link_meta["notify_url"] = notify_url
        if link_meta:
            payload["link_meta"] = link_meta

        if notes:
            payload["link_notes"] = {
                str(k)[:32]: str(v)[:250]
                for k, v in notes.items()
                if v is not None
            }

        data = await self._request("POST", "/links", json_body=payload)
        link_url = data.get("link_url") or data.get("short_url") or ""
        resolved_id = str(data.get("link_id") or data.get("cf_link_id") or clean_link_id)
        return {
            **data,
            "id": resolved_id,
            "short_url": link_url,
            "link_url": link_url,
        }

    @staticmethod
    def verify_webhook_signature(
        raw_body: bytes,
        timestamp: str,
        signature: str,
        secret_key: str,
    ) -> bool:
        """Verify Cashfree webhook signature (`base64(hmac_sha256(secret, timestamp + raw_body))`)."""
        if not raw_body or not timestamp or not signature or not secret_key:
            return False
        try:
            signed_payload = timestamp.encode("utf-8") + raw_body
            digest = hmac.new(secret_key.encode("utf-8"), signed_payload, hashlib.sha256).digest()
            expected = base64.b64encode(digest).decode("utf-8")
            return hmac.compare_digest(signature.strip(), expected)
        except Exception as exc:
            logger.error("Cashfree webhook signature verification error: %s", exc)
            return False

    @staticmethod
    def generate_qr_code(payment_url: str) -> str:
        """Generate base64 PNG QR code for a payment URL."""
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(payment_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
