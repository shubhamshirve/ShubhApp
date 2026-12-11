"""
Shared payment gateway lookup & helper utilities for Razorpay and Cashfree.
"""
import os
from typing import Optional


SUPPORTED_GATEWAY_TYPES = ("razorpay", "cashfree")


def normalize_gateway_type(gateway_type: Optional[str]) -> str:
    gw = str(gateway_type or "razorpay").strip().lower()
    return gw or "razorpay"


async def get_platform_payment_gateway(target_db, preferred_type: Optional[str] = None) -> Optional[dict]:
    """
    Resolve active platform payment gateway (DB preferred -> any active platform DB gateway -> env vars).
    Returns normalized gateway dict with `gateway_type`, `api_key`, `api_secret`, `webhook_secret`.
    """
    pref = preferred_type
    if not pref:
        platform_settings = await target_db.global_settings.find_one({"type": "platform"}, {"_id": 0}) or {}
        pref = normalize_gateway_type(platform_settings.get("active_payment_gateway"))
    else:
        pref = normalize_gateway_type(pref)

    # 1. Exact preferred active platform gateway from DB
    gw = await target_db.payment_gateways.find_one(
        {"is_platform_gateway": True, "is_active": True, "gateway_type": pref},
        {"_id": 0},
    )
    if gw and gw.get("api_key") and gw.get("api_secret"):
        return {**gw, "gateway_type": normalize_gateway_type(gw.get("gateway_type"))}

    # 2. Any active platform gateway from DB
    gw = await target_db.payment_gateways.find_one(
        {"is_platform_gateway": True, "is_active": True},
        {"_id": 0},
    )
    if gw and gw.get("api_key") and gw.get("api_secret"):
        return {**gw, "gateway_type": normalize_gateway_type(gw.get("gateway_type"))}

    # 3. Environment variable fallbacks
    cf_id = os.environ.get("CASHFREE_APP_ID")
    cf_secret = os.environ.get("CASHFREE_SECRET_KEY")
    rz_id = os.environ.get("RAZORPAY_KEY_ID")
    rz_secret = os.environ.get("RAZORPAY_KEY_SECRET")

    if pref == "cashfree" and cf_id and cf_secret:
        return {
            "gateway_type": "cashfree",
            "api_key": cf_id,
            "api_secret": cf_secret,
            "webhook_secret": os.environ.get("CASHFREE_WEBHOOK_SECRET") or cf_secret,
            "environment": os.environ.get("CASHFREE_ENV") or "",
            "is_platform_gateway": True,
            "is_active": True,
        }
    if rz_id and rz_secret:
        return {
            "gateway_type": "razorpay",
            "api_key": rz_id,
            "api_secret": rz_secret,
            "webhook_secret": os.environ.get("RAZORPAY_WEBHOOK_SECRET"),
            "is_platform_gateway": True,
            "is_active": True,
        }
    if cf_id and cf_secret:
        return {
            "gateway_type": "cashfree",
            "api_key": cf_id,
            "api_secret": cf_secret,
            "webhook_secret": os.environ.get("CASHFREE_WEBHOOK_SECRET") or cf_secret,
            "environment": os.environ.get("CASHFREE_ENV") or "",
            "is_platform_gateway": True,
            "is_active": True,
        }
    return None


async def get_operator_payment_gateway(
    target_db,
    operator_id: str,
    allow_platform_fallback: bool = False,
) -> Optional[dict]:
    """Resolve an operator's configured active payment gateway (with optional platform fallback)."""
    gw = await target_db.payment_gateways.find_one(
        {"operator_id": operator_id, "is_active": True},
        {"_id": 0},
    )
    if gw and gw.get("api_key") and gw.get("api_secret"):
        return {**gw, "gateway_type": normalize_gateway_type(gw.get("gateway_type"))}
    if allow_platform_fallback:
        return await get_platform_payment_gateway(target_db)
    return None
