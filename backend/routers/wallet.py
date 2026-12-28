"""Wallet router: operator wallet management, topup, referral system."""
from fastapi import APIRouter, HTTPException, Depends
from pymongo import ReturnDocument
from datetime import datetime, timezone, timedelta
from typing import Optional
import math
import os
import logging

from database import db
from utils import generate_id, generate_unique_referral_code
from audit import log_audit
from dependencies import require_operator, require_operator_no_staff, require_admin, check_operator_read_only, get_operator_access_state
from models import WalletAdjustmentRequest, WalletSuspendRequest

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Wallet"])

DEFAULT_REFERRAL_SETTINGS = {
    "referral_discount_percent": 10.0,
    "referral_discount_max_amount": 500.0,
    "referral_reward_percent": 5.0,
    "referral_reward_valid_days": 90,
}


# ─── Wallet Helpers (also used by operator.py, cron) ─────────────────────────

async def get_or_create_wallet(operator_id: str) -> dict:
    """Get or atomically initialize wallet for operator."""
    now_iso = datetime.now(timezone.utc).isoformat()
    wallet = await db.operator_wallets.find_one_and_update(
        {"operator_id": operator_id},
        {
            "$setOnInsert": {
                "operator_id": operator_id,
                "balance": 0.0,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
        projection={"_id": 0},
    )
    return wallet


async def credit_wallet(
    operator_id: str,
    amount: float,
    description: str,
    reference_id: str = None,
    tx_type: str = "credit",
    idempotency_key: Optional[str] = None,
) -> float:
    """Atomically credit wallet using $inc and return rounded new balance."""
    credit_amount = round(float(amount or 0), 2)
    if credit_amount <= 0:
        wallet = await get_or_create_wallet(operator_id)
        return round(float(wallet.get("balance", 0)), 2)

    if idempotency_key:
        existing_tx = await db.wallet_transactions.find_one(
            {"operator_id": operator_id, "idempotency_key": idempotency_key},
            {"_id": 0, "balance_after": 1},
        )
        if existing_tx:
            return round(float(existing_tx.get("balance_after", 0)), 2)

    now_iso = datetime.now(timezone.utc).isoformat()
    wallet = await db.operator_wallets.find_one_and_update(
        {"operator_id": operator_id},
        {
            "$inc": {"balance": credit_amount},
            "$set": {"updated_at": now_iso},
            "$setOnInsert": {
                "operator_id": operator_id,
                "created_at": now_iso,
            },
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
        projection={"_id": 0},
    )
    new_balance = round(float((wallet or {}).get("balance", 0)), 2)
    tx_doc = {
        "id": generate_id(),
        "operator_id": operator_id,
        "type": tx_type,
        "amount": credit_amount,
        "balance_after": new_balance,
        "description": description,
        "reference_id": reference_id,
        "created_at": now_iso,
    }
    if idempotency_key:
        tx_doc["idempotency_key"] = idempotency_key
    await db.wallet_transactions.insert_one(tx_doc)
    return new_balance


async def deduct_wallet(
    operator_id: str,
    amount: float,
    description: str,
    reference_id: str = None,
    *,
    allow_negative: bool = False,
    idempotency_key: Optional[str] = None,
) -> tuple:
    """Atomically deduct from wallet. Returns (new_balance, became_suspended)."""
    deduct_amount = round(float(amount or 0), 2)
    if deduct_amount <= 0:
        wallet = await get_or_create_wallet(operator_id)
        return round(float(wallet.get("balance", 0)), 2), False

    if idempotency_key:
        existing_tx = await db.wallet_transactions.find_one(
            {"operator_id": operator_id, "idempotency_key": idempotency_key},
            {"_id": 0, "balance_after": 1},
        )
        if existing_tx:
            return round(float(existing_tx.get("balance_after", 0)), 2), False

    await get_or_create_wallet(operator_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    query = {"operator_id": operator_id}
    if not allow_negative:
        query["balance"] = {"$gte": deduct_amount}

    wallet = await db.operator_wallets.find_one_and_update(
        query,
        {
            "$inc": {"balance": -deduct_amount},
            "$set": {"updated_at": now_iso},
        },
        return_document=ReturnDocument.AFTER,
        projection={"_id": 0},
    )
    if wallet is None:
        current = await get_or_create_wallet(operator_id)
        current_bal = round(float(current.get("balance", 0)), 2)
        raise HTTPException(
            status_code=400,
            detail=f"Debit amount ₹{deduct_amount:.2f} exceeds wallet balance ₹{current_bal:.2f}",
        )

    new_balance = round(float(wallet.get("balance", 0)), 2)
    tx_doc = {
        "id": generate_id(),
        "operator_id": operator_id,
        "type": "deduction",
        "amount": -deduct_amount,
        "balance_after": new_balance,
        "description": description,
        "reference_id": reference_id,
        "created_at": now_iso,
    }
    if idempotency_key:
        tx_doc["idempotency_key"] = idempotency_key
    await db.wallet_transactions.insert_one(tx_doc)

    # Atomically suspend operator if balance drops below 50
    became_suspended = False
    if new_balance < 50:
        suspended_op = await db.operators.find_one_and_update(
            {"id": operator_id, "deleted_at": None, "wallet_suspended": {"$ne": True}},
            {"$set": {"wallet_suspended": True, "is_read_only": True, "updated_at": now_iso}},
            projection={"_id": 0, "id": 1},
        )
        became_suspended = suspended_op is not None

    return new_balance, became_suspended


async def deduct_wallet_for_invoice(operator_id: str, invoice_id: str) -> float:
    """Deduct per_invoice_price from operator wallet for invoice generation."""
    # Get operator's current plan to find per_invoice_price
    per_invoice_price = 10.0  # default fallback
    try:
        operator = await db.operators.find_one({"id": operator_id}, {"_id": 0, "saas_plan_id": 1})
        if operator and operator.get("saas_plan_id"):
            plan = await db.saas_plans.find_one(
                {"id": operator["saas_plan_id"]}, {"_id": 0, "per_invoice_price": 1}
            )
            if plan and plan.get("per_invoice_price") is not None:
                per_invoice_price = float(plan["per_invoice_price"])
    except Exception:
        pass

    new_balance, _ = await deduct_wallet(
        operator_id, per_invoice_price,
        f"Invoice generation charge (₹{per_invoice_price})",
        reference_id=invoice_id,
    )
    return new_balance


async def get_referral_settings() -> dict:
    settings = await db.global_settings.find_one({"type": "platform"}, {"_id": 0})
    merged = {**DEFAULT_REFERRAL_SETTINGS, **(settings or {})}
    return {
        "referral_discount_percent": float(merged.get("referral_discount_percent", 10) or 10),
        "referral_discount_max_amount": float(merged.get("referral_discount_max_amount", 500) or 500),
        "referral_reward_percent": float(merged.get("referral_reward_percent", 5) or 5),
        "referral_reward_valid_days": int(merged.get("referral_reward_valid_days", 90) or 90),
    }


async def is_referral_reward_active(operator: dict) -> bool:
    """Check if the referral reward period is still active based on platform settings."""
    if not operator.get("referred_by_code"):
        return False
    created_at = operator.get("created_at")
    if not created_at:
        return False
    reg_date = datetime.fromisoformat(created_at) if isinstance(created_at, str) else created_at
    if reg_date.tzinfo is None:
        reg_date = reg_date.replace(tzinfo=timezone.utc)
    referral_settings = await get_referral_settings()
    return datetime.now(timezone.utc) < (reg_date + timedelta(days=referral_settings["referral_reward_valid_days"]))


async def apply_referral_reward(operator_id: str, payment_amount: float, payment_ref: str):
    """Give a referral reward to the referrer using the configured platform settings."""
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator or not await is_referral_reward_active(operator):
        return
    referrer = await db.operators.find_one(
        {"referral_code": operator["referred_by_code"], "deleted_at": None}, {"_id": 0}
    )
    if referrer:
        referral_settings = await get_referral_settings()
        reward = round(payment_amount * referral_settings["referral_reward_percent"] / 100, 2)
        await credit_wallet(
            referrer["id"], reward,
            f"Referral reward {referral_settings['referral_reward_percent']}% from {operator.get('company_name', 'operator')}",
            reference_id=payment_ref,
            tx_type="referral_reward",
            idempotency_key=f"referral:{payment_ref}:{referrer['id']}",
        )


async def get_platform_gst_rate() -> float:
    """Read platform GST rate from admin settings with a safe fallback."""
    settings = await db.global_settings.find_one({"type": "platform"}, {"_id": 0, "gst_rate": 1})
    try:
        return float((settings or {}).get("gst_rate", 18))
    except (TypeError, ValueError):
        return 18.0


# ─── Operator Wallet Endpoints ─────────────────────────────────────────────────

@router.get("/operator/wallet")
async def get_wallet(current_user: dict = Depends(require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin doesn't have a wallet")
    operator_id = current_user["operator_id"]
    wallet = await get_or_create_wallet(operator_id)
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    
    # Ensure operator has a referral code (for legacy operators)
    if operator and not operator.get("referral_code"):
        referral_code = await generate_unique_referral_code(db)
        now = datetime.now(timezone.utc)
        await db.operators.update_one(
            {"id": operator_id},
            {"$set": {"referral_code": referral_code, "updated_at": now.isoformat()}}
        )
        operator["referral_code"] = referral_code
    
    access_state = await get_operator_access_state(operator_id)
    return {
        "balance": wallet.get("balance", 0),
        "operator_id": operator_id,
        "referral_code": operator.get("referral_code", "") if operator else "",
        "referred_by_code": operator.get("referred_by_code", "") if operator else "",
        "referral_discount_used": operator.get("referral_discount_used", False) if operator else False,
        "referral_reward_active": await is_referral_reward_active(operator) if operator else False,
        "wallet_suspended": operator.get("wallet_suspended", False) if operator else False,
        "is_read_only": access_state["is_read_only"],
        "maintenance_mode": access_state["maintenance_mode"],
        "maintenance_message": access_state["maintenance_message"],
        "updated_at": wallet.get("updated_at"),
    }


@router.get("/operator/wallet/transactions")
async def get_wallet_transactions(
    skip: int = 0, limit: int = 15,
    sort_by: Optional[str] = "created_at",
    sort_order: Optional[str] = "desc",
    current_user: dict = Depends(require_operator_no_staff),
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin doesn't have a wallet")
    valid_sort = {"created_at", "amount", "balance_after"}
    sort_field = sort_by if sort_by in valid_sort else "created_at"
    sort_dir = -1 if (sort_order or "desc").lower() == "desc" else 1
    txs = await db.wallet_transactions.find(
        {"operator_id": current_user["operator_id"]}, {"_id": 0}
    ).sort(sort_field, sort_dir).skip(skip).limit(limit).to_list(limit)
    total = await db.wallet_transactions.count_documents({"operator_id": current_user["operator_id"]})
    return {"transactions": txs, "total": total}


@router.post("/operator/wallet/topup/create-order")
async def create_topup_order(
    amount: float,
    current_user: dict = Depends(require_operator_no_staff),
):
    """Create payment gateway order (Razorpay or Cashfree) for wallet topup."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin doesn't have a wallet")
    if await check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode")
    if amount < 100:
        raise HTTPException(status_code=400, detail="Minimum topup amount is Rs.100")
    if amount > 50000:
        raise HTTPException(status_code=400, detail="Maximum topup amount is Rs.50,000")

    operator = await db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    from services.payment_gateway_service import get_platform_payment_gateway
    platform_gw = await get_platform_payment_gateway(db)
    if not platform_gw:
        raise HTTPException(status_code=500, detail="Payment gateway not configured. Contact admin.")

    gw_type = platform_gw["gateway_type"]
    order_id = generate_id()

    # Get GST settings from platform settings
    platform_settings = await db.global_settings.find_one({"type": "platform"}, {"_id": 0}) or {}
    gst_enabled = platform_settings.get("gst_enabled_on_wallet_topup", True)
    gst_rate = await get_platform_gst_rate() if gst_enabled else 0

    base_amount = round(amount, 2)
    gst_amount = round(base_amount * gst_rate / 100, 2) if gst_enabled else 0
    exact_total = round(base_amount + gst_amount, 2)
    rounded_amount = math.floor(exact_total + 0.5)
    rounding_diff = round(rounded_amount - exact_total, 2)

    settings = await db.global_settings.find_one({"type": "platform"}, {"_id": 0})
    platform_name = (settings or {}).get("platform_name", "E-Bill")
    now = datetime.now(timezone.utc)

    base_order_doc = {
        "id": order_id,
        "gateway_type": gw_type,
        "operator_id": operator["id"],
        "item_type": "wallet_topup",
        "base_amount": base_amount,
        "gst_rate": gst_rate,
        "gst_amount": gst_amount,
        "exact_total": exact_total,
        "rounding_diff": rounding_diff,
        "total_amount": rounded_amount,
        "status": "created",
        "created_at": now.isoformat(),
        "deleted_at": None,
    }
    common_resp = {
        "gateway_type": gw_type,
        "currency": "INR",
        "name": platform_name,
        "description": f"Wallet Topup - Rs.{base_amount}",
        "wallet_credit_amount": base_amount,
        "gst_rate": gst_rate,
        "gst_amount": gst_amount,
        "exact_total": exact_total,
        "rounding_diff": rounding_diff,
        "total_amount": rounded_amount,
        "prefill": {
            "name": operator.get("owner_name", ""),
            "email": operator.get("email", ""),
            "contact": operator.get("phone", ""),
        },
    }

    if gw_type == "cashfree":
        from services.cashfree_service import CashfreeService
        cf = CashfreeService(platform_gw["api_key"], platform_gw["api_secret"], platform_gw.get("environment"))
        cf_order_id = f"WALLET_{order_id[:16]}"
        cf_order = await cf.create_order(
            order_id=cf_order_id,
            amount=rounded_amount,
            currency="INR",
            customer_id=operator["id"],
            customer_name=operator.get("owner_name", "") or operator.get("company_name", ""),
            customer_email=operator.get("email", ""),
            customer_phone=operator.get("phone", ""),
            order_note=f"Wallet Topup - Rs.{base_amount}",
            order_tags={"type": "wallet_topup", "operator_id": operator["id"], "internal_order_id": order_id},
        )
        await db.checkout_orders.insert_one({
            **base_order_doc,
            "cashfree_order_id": cf_order["id"],
            "cf_order_id": cf_order.get("cf_order_id"),
            "payment_session_id": cf_order.get("payment_session_id"),
        })
        return {
            **common_resp,
            "cashfree_order_id": cf_order["id"],
            "payment_session_id": cf_order.get("payment_session_id"),
            "cashfree_environment": cf_order.get("environment", cf.environment),
            "amount": rounded_amount,
        }

    from services.razorpay_service import RazorpayService
    rz = RazorpayService(platform_gw["api_key"], platform_gw["api_secret"])
    order = rz.create_order(
        amount=rounded_amount,
        receipt=f"WALLET-{order_id[:8]}",
        notes={"type": "wallet_topup", "operator_id": operator["id"], "internal_order_id": order_id},
    )
    await db.checkout_orders.insert_one({
        **base_order_doc,
        "razorpay_order_id": order["id"],
    })
    return {
        **common_resp,
        "razorpay_order_id": order["id"],
        "razorpay_key": platform_gw["api_key"],
        "amount": rounded_amount * 100,
    }


@router.post("/operator/wallet/topup/verify")
async def verify_topup_payment(
    razorpay_order_id: Optional[str] = None,
    razorpay_payment_id: Optional[str] = None,
    razorpay_signature: Optional[str] = None,
    cashfree_order_id: Optional[str] = None,
    gateway_type: Optional[str] = None,
    current_user: dict = Depends(require_operator_no_staff),
):
    """Verify wallet topup (Razorpay or Cashfree) and credit wallet."""
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin doesn't have a wallet")

    from services.payment_gateway_service import get_platform_payment_gateway, normalize_gateway_type
    operator_id = current_user["operator_id"]

    if cashfree_order_id or normalize_gateway_type(gateway_type) == "cashfree":
        target_cf_id = cashfree_order_id or razorpay_order_id
        if not target_cf_id:
            raise HTTPException(status_code=400, detail="cashfree_order_id is required")
        order = await db.checkout_orders.find_one(
            {"cashfree_order_id": target_cf_id, "operator_id": operator_id},
            {"_id": 0},
        )
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order["status"] == "paid":
            raise HTTPException(status_code=400, detail="Payment already processed")

        platform_gw = await get_platform_payment_gateway(db, preferred_type="cashfree")
        if not platform_gw or platform_gw["gateway_type"] != "cashfree":
            raise HTTPException(status_code=500, detail="Cashfree payment gateway not configured. Contact admin.")

        from services.cashfree_service import CashfreeService
        cf = CashfreeService(platform_gw["api_key"], platform_gw["api_secret"], platform_gw.get("environment"))
        paid, payment_info = await cf.verify_order_paid(target_cf_id)
        if not paid:
            raise HTTPException(status_code=400, detail="Cashfree payment verification failed or payment pending")

        payment_ref_id = str((payment_info or {}).get("cf_payment_id") or target_cf_id)
        order_filter = {"cashfree_order_id": target_cf_id}
        order_update = {"status": "paid", "cashfree_payment_id": payment_ref_id, "payment_id": payment_ref_id}
    else:
        if not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
            raise HTTPException(status_code=400, detail="Missing Razorpay verification parameters")
        platform_gw = await get_platform_payment_gateway(db, preferred_type="razorpay")
        if not platform_gw:
            raise HTTPException(status_code=500, detail="Payment gateway not configured. Contact admin.")

        from services.razorpay_service import RazorpayService
        rz = RazorpayService(platform_gw["api_key"], platform_gw["api_secret"])
        if not rz.verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
            raise HTTPException(status_code=400, detail="Payment verification failed")

        order = await db.checkout_orders.find_one(
            {"razorpay_order_id": razorpay_order_id, "operator_id": operator_id}, {"_id": 0}
        )
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order["status"] == "paid":
            raise HTTPException(status_code=400, detail="Payment already processed")

        payment_ref_id = razorpay_payment_id
        order_filter = {"razorpay_order_id": razorpay_order_id}
        order_update = {"status": "paid", "razorpay_payment_id": razorpay_payment_id, "payment_id": razorpay_payment_id}

    credited_amount = round(float(order.get("base_amount", order["total_amount"])), 2)
    gst_amount = round(float(order.get("gst_amount", 0)), 2)
    paid_amount = round(float(order.get("total_amount", 0)), 2)
    gst_rate = round(float(order.get("gst_rate", 18)), 2)
    now = datetime.now(timezone.utc)

    # Atomically claim the checkout order before crediting to prevent double-topup races
    claimed_order = await db.checkout_orders.find_one_and_update(
        {**order_filter, "operator_id": operator_id, "status": {"$ne": "paid"}},
        {"$set": {**order_update, "paid_at": now.isoformat()}},
        return_document=ReturnDocument.AFTER,
        projection={"_id": 0},
    )
    if not claimed_order:
        raise HTTPException(status_code=400, detail="Payment already processed")

    # Credit wallet atomically (with idempotency key per payment_ref_id)
    new_balance = await credit_wallet(
        operator_id, credited_amount,
        f"Wallet Topup (Ref: {payment_ref_id[-8:]})",
        reference_id=payment_ref_id,
        tx_type="topup",
        idempotency_key=f"topup:{payment_ref_id}",
    )

    # Atomically resume if wallet was suspended and balance recovered >= 50
    if new_balance >= 50:
        await db.operators.find_one_and_update(
            {"id": operator_id, "deleted_at": None, "wallet_suspended": True},
            {"$set": {"wallet_suspended": False, "is_read_only": False, "updated_at": now.isoformat()}},
        )

    # Referral reward to referrer (idempotent per payment_ref)
    await apply_referral_reward(operator_id, credited_amount, payment_ref_id)

    return {
        "status": "success",
        "message": f"Wallet credited with Rs.{credited_amount:.2f}",
        "credited_amount": credited_amount,
        "gst_rate": gst_rate,
        "gst_amount": gst_amount,
        "paid_amount": paid_amount,
        "new_balance": new_balance,
    }


# ─── Admin Wallet Endpoints ────────────────────────────────────────────────────

@router.get("/admin/wallets")
async def admin_get_all_wallets(
    skip: int = 0, limit: int = 50,
    current_user: dict = Depends(require_admin),
):
    """Admin: view all operator wallets sorted by lowest balance."""
    wallets = await db.operator_wallets.find({}, {"_id": 0}).sort("balance", 1).skip(skip).limit(limit).to_list(limit)
    total = await db.operator_wallets.count_documents({})
    enriched = []
    for w in wallets:
        op = await db.operators.find_one(
            {"id": w["operator_id"]}, {"_id": 0, "company_name": 1, "status": 1, "wallet_suspended": 1}
        )
        enriched.append({
            **w,
            "company_name": (op or {}).get("company_name", "Unknown"),
            "operator_status": (op or {}).get("status", "unknown"),
            "wallet_suspended": (op or {}).get("wallet_suspended", False),
        })
    return {"wallets": enriched, "total": total}


@router.get("/admin/wallets/{operator_id}/transactions")
async def admin_get_wallet_transactions(
    operator_id: str,
    skip: int = 0, limit: int = 100,
    current_user: dict = Depends(require_admin),
):
    txs = await db.wallet_transactions.find(
        {"operator_id": operator_id}, {"_id": 0}
    ).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    return txs


# ─── Admin Wallet Adjustment Endpoints ────────────────────────────────────────

@router.post("/admin/wallets/{operator_id}/credit")
async def admin_credit_wallet(
    operator_id: str,
    data: WalletAdjustmentRequest,
    current_user: dict = Depends(require_admin),
):
    """Admin: manually credit an operator's wallet."""
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    new_balance = await credit_wallet(
        operator_id=operator_id,
        amount=data.amount,
        description=f"Admin credit: {data.reason}",
        tx_type="admin_credit",
    )

    # Atomically auto-unsuspend if wallet was suspended and balance now >= 50
    now = datetime.now(timezone.utc)
    auto_unsuspended = False
    if new_balance >= 50:
        unsuspended_op = await db.operators.find_one_and_update(
            {"id": operator_id, "deleted_at": None, "wallet_suspended": True},
            {"$set": {"wallet_suspended": False, "is_read_only": False, "updated_at": now.isoformat()}},
        )
        auto_unsuspended = unsuspended_op is not None

    await log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "admin_credit", "operator_wallet",
        {"balance_before": round(new_balance - data.amount, 2)},
        {"amount": data.amount, "reason": data.reason, "new_balance": new_balance},
        operator_id=operator_id,
        ip_address=current_user.get("_ip_address"),
    )

    return {
        "message": f"Wallet credited ₹{data.amount:.2f}. New balance: ₹{new_balance:.2f}",
        "new_balance": new_balance,
        "auto_unsuspended": auto_unsuspended,
    }


@router.post("/admin/wallets/{operator_id}/debit")
async def admin_debit_wallet(
    operator_id: str,
    data: WalletAdjustmentRequest,
    current_user: dict = Depends(require_admin),
):
    """Admin: manually debit an operator's wallet."""
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    new_balance, became_suspended = await deduct_wallet(
        operator_id=operator_id,
        amount=data.amount,
        description=f"Admin debit: {data.reason}",
        allow_negative=False,
    )

    await log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "admin_debit", "operator_wallet",
        {"balance_before": round(new_balance + data.amount, 2)},
        {"amount": data.amount, "reason": data.reason, "new_balance": new_balance, "auto_suspended": became_suspended},
        operator_id=operator_id,
        ip_address=current_user.get("_ip_address"),
    )

    return {
        "message": f"Wallet debited ₹{data.amount:.2f}. New balance: ₹{new_balance:.2f}",
        "new_balance": new_balance,
        "auto_suspended": became_suspended,
    }


@router.post("/admin/wallets/{operator_id}/suspend")
async def admin_toggle_wallet_suspension(
    operator_id: str,
    data: WalletSuspendRequest,
    current_user: dict = Depends(require_admin),
):
    """Admin: suspend or unsuspend an operator's wallet."""
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    now = datetime.now(timezone.utc)
    await db.operators.update_one(
        {"id": operator_id},
        {"$set": {
            "wallet_suspended": data.suspend,
            "is_read_only": data.suspend,
            "updated_at": now.isoformat(),
        }},
    )

    action = "wallet_suspend" if data.suspend else "wallet_unsuspend"
    await log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        action, "operator_wallet",
        {"wallet_suspended": not data.suspend},
        {"wallet_suspended": data.suspend, "reason": data.reason},
        operator_id=operator_id,
        ip_address=current_user.get("_ip_address"),
    )

    status = "suspended" if data.suspend else "unsuspended"
    return {
        "message": f"Operator wallet {status} successfully.",
        "wallet_suspended": data.suspend,
    }
