"""
Shared payment gateway lookup & helper utilities for Razorpay, Cashfree, and PhonePe.
"""
import os
from typing import Optional


SUPPORTED_GATEWAY_TYPES = ("razorpay", "cashfree")
ALL_GATEWAY_TYPES = ("razorpay", "cashfree", "phonepe")


def normalize_gateway_type(gateway_type: Optional[str]) -> str:
    gw = str(gateway_type or "razorpay").strip().lower()
    return gw or "razorpay"


def normalize_enabled_gateways(
    enabled_list: Optional[list],
    active_fallback: Optional[str] = None,
) -> list[str]:
    """Normalize enabled platform gateway list, keeping backward compatibility with active_payment_gateway."""
    if isinstance(enabled_list, list) and len(enabled_list) > 0:
        seen: list[str] = []
        for item in enabled_list:
            gw = normalize_gateway_type(item)
            if gw and gw not in seen:
                seen.append(gw)
        if seen:
            return seen
    if str(active_fallback or "").strip().lower() == "all":
        return list(ALL_GATEWAY_TYPES)
    if active_fallback:
        return [normalize_gateway_type(active_fallback)]
    return []


async def _find_all_docs(coll, query: dict) -> list[dict]:
    if hasattr(coll, "find"):
        return await coll.find(query, {"_id": 0}).to_list(100)
    doc = await coll.find_one(query, {"_id": 0})
    return [doc] if doc else []


def _env_platform_gateways() -> list[dict]:
    items = []
    rz_id = os.environ.get("RAZORPAY_KEY_ID")
    rz_secret = os.environ.get("RAZORPAY_KEY_SECRET")
    if rz_id and rz_secret:
        items.append({
            "gateway_type": "razorpay",
            "api_key": rz_id,
            "api_secret": rz_secret,
            "webhook_secret": os.environ.get("RAZORPAY_WEBHOOK_SECRET"),
            "is_platform_gateway": True,
            "is_active": True,
            "source": "platform_env",
        })
    cf_id = os.environ.get("CASHFREE_APP_ID")
    cf_secret = os.environ.get("CASHFREE_SECRET_KEY")
    if cf_id and cf_secret:
        items.append({
            "gateway_type": "cashfree",
            "api_key": cf_id,
            "api_secret": cf_secret,
            "webhook_secret": os.environ.get("CASHFREE_WEBHOOK_SECRET") or cf_secret,
            "environment": os.environ.get("CASHFREE_ENV") or "",
            "is_platform_gateway": True,
            "is_active": True,
            "source": "platform_env",
        })
    return items


async def list_platform_payment_gateways(target_db) -> list[dict]:
    """
    List all active & configured platform gateways filtered by `enabled_payment_gateways`
    when configured on global settings (or all active configured gateways when unset).
    Ordered with `active_payment_gateway` first when present.
    """
    platform_settings = (
        await target_db.global_settings.find_one({"type": "platform"}, {"_id": 0}) or {}
    )
    enabled_cfg = platform_settings.get("enabled_payment_gateways")
    enabled_filter = (
        set(normalize_enabled_gateways(enabled_cfg))
        if isinstance(enabled_cfg, list) and len(enabled_cfg) > 0
        else None
    )
    default_pref = normalize_gateway_type(platform_settings.get("active_payment_gateway"))

    db_gateways = await _find_all_docs(
        target_db.payment_gateways,
        {"is_platform_gateway": True, "is_active": True},
    )
    by_type: dict[str, dict] = {}
    for gw in db_gateways:
        if not (gw.get("api_key") and gw.get("api_secret")):
            continue
        gw_type = normalize_gateway_type(gw.get("gateway_type"))
        if enabled_filter is not None and gw_type not in enabled_filter:
            continue
        by_type.setdefault(gw_type, {**gw, "gateway_type": gw_type, "source": "platform"})

    for env_gw in _env_platform_gateways():
        gw_type = env_gw["gateway_type"]
        if enabled_filter is not None and gw_type not in enabled_filter:
            continue
        by_type.setdefault(gw_type, env_gw)

    ordered: list[dict] = []
    if default_pref in by_type:
        ordered.append(by_type.pop(default_pref))
    for gw_type in ALL_GATEWAY_TYPES:
        if gw_type in by_type:
            ordered.append(by_type.pop(gw_type))
    ordered.extend(by_type.values())
    return ordered


async def get_platform_payment_gateway(target_db, preferred_type: Optional[str] = None) -> Optional[dict]:
    """
    Resolve active platform payment gateway (explicit preferred_type -> active_payment_gateway
    among enabled platform gateways -> any active platform DB gateway -> env vars).
    """
    platform_settings = (
        await target_db.global_settings.find_one({"type": "platform"}, {"_id": 0}) or {}
    )
    pref = normalize_gateway_type(
        preferred_type if preferred_type else platform_settings.get("active_payment_gateway")
    )

    # 1. Exact preferred active platform gateway from DB (respecting enabled filter if not explicit)
    gw = await target_db.payment_gateways.find_one(
        {"is_platform_gateway": True, "is_active": True, "gateway_type": pref},
        {"_id": 0},
    )
    if gw and gw.get("api_key") and gw.get("api_secret"):
        return {**gw, "gateway_type": normalize_gateway_type(gw.get("gateway_type"))}

    # 2. Listed enabled/active platform gateways (DB + env)
    available = await list_platform_payment_gateways(target_db)
    for item in available:
        if item["gateway_type"] == pref:
            return item
    if available:
        return available[0]

    # 3. Legacy fallback to any active platform DB gateway or env vars
    gw = await target_db.payment_gateways.find_one(
        {"is_platform_gateway": True, "is_active": True},
        {"_id": 0},
    )
    if gw and gw.get("api_key") and gw.get("api_secret"):
        return {**gw, "gateway_type": normalize_gateway_type(gw.get("gateway_type"))}

    env_gateways = _env_platform_gateways()
    for env_gw in env_gateways:
        if env_gw["gateway_type"] == pref:
            return env_gw
    return env_gateways[0] if env_gateways else None


async def list_operator_payment_gateways(
    target_db,
    operator_id: str,
    allow_platform_fallback: bool = False,
) -> list[dict]:
    """
    List all active gateways usable by an operator (operator's own active gateways first;
    if none assigned and allow_platform_fallback=True, returns enabled platform gateways).
    """
    op_gateways_raw = await _find_all_docs(
        target_db.payment_gateways,
        {"operator_id": operator_id, "is_active": True},
    )
    op_gateways = [
        {**gw, "gateway_type": normalize_gateway_type(gw.get("gateway_type")), "source": "operator"}
        for gw in op_gateways_raw
        if gw.get("api_key") and gw.get("api_secret")
    ]

    if op_gateways:
        candidates = op_gateways
    elif allow_platform_fallback:
        candidates = await list_platform_payment_gateways(target_db)
    else:
        candidates = []

    if not candidates:
        return []

    # Check operator's preferred_payment_gateway from invoice_settings (with operators fallback)
    preferred = None
    if hasattr(target_db, "invoice_settings"):
        inv_settings = await target_db.invoice_settings.find_one(
            {"operator_id": operator_id},
            {"_id": 0, "preferred_payment_gateway": 1},
        )
        pref_raw = (inv_settings or {}).get("preferred_payment_gateway")
        if pref_raw:
            preferred = normalize_gateway_type(pref_raw)
    if not preferred and hasattr(target_db, "operators"):
        op_doc = await target_db.operators.find_one(
            {"id": operator_id, "deleted_at": None},
            {"_id": 0, "invoice_settings": 1},
        )
        pref_raw = ((op_doc or {}).get("invoice_settings") or {}).get("preferred_payment_gateway")
        if pref_raw:
            preferred = normalize_gateway_type(pref_raw)

    if preferred:
        matching = [g for g in candidates if g["gateway_type"] == preferred]
        rest = [g for g in candidates if g["gateway_type"] != preferred]
        return matching + rest
    return candidates


async def get_operator_payment_gateway(
    target_db,
    operator_id: str,
    allow_platform_fallback: bool = False,
    preferred_type: Optional[str] = None,
    strict_preferred: bool = False,
) -> Optional[dict]:
    """
    Resolve an operator's payment gateway:
    - Honors explicit `preferred_type` (or raises None if `strict_preferred=True` and unavailable)
    - Otherwise honors operator `invoice_settings.preferred_payment_gateway`
    - Otherwise uses first active operator gateway (or enabled platform gateway if `allow_platform_fallback`).
    """
    candidates = await list_operator_payment_gateways(
        target_db, operator_id, allow_platform_fallback=allow_platform_fallback
    )
    if not candidates:
        return None

    if preferred_type:
        wanted = normalize_gateway_type(preferred_type)
        for gw in candidates:
            if gw["gateway_type"] == wanted:
                return gw
        return None if strict_preferred else candidates[0]

    return candidates[0]
