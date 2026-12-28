"""Operator addon store, checkout, subscription, and renewals."""
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Request
from fastapi.responses import Response
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta, date as date_type
from typing import List, Optional
import asyncio
import os
import csv
import io
import logging
import uuid
from dateutil.relativedelta import relativedelta

from models import (
    OperatorResponse, OperatorUpdate, InvoiceCustomization, WhatsAppWebTemplateConfig,
    AnnouncementCreate, OperatorPlanCreate, OperatorPlanResponse,
    SubscriberCreate, SubscriberResponse,
    InvoiceCreate, InvoiceUpdate, InvoiceStatusUpdate, InvoiceResponse, PaymentLinkResponse,
    StaffCreate, StaffUpdate, StaffResponse, AuditLogResponse,
    PaymentGatewayConfig, SendNotificationRequest, BulkNotificationRequest,
)
from sanitization import sanitize_filename, sanitize_text
from services.invoice_view_service import normalize_invoice_settings, build_public_invoice_url, build_public_invoice_path
from routers._module_proxy import ModuleFacadeProxy

logger = logging.getLogger(__name__)
router = APIRouter()
_op = ModuleFacadeProxy("routers.operator")

# ─── Addon Store & Subscription & Checkout ──────────────────────────────────────

@router.get("/addons/store")
async def get_addon_store(current_user: dict = Depends(_op.require_operator_no_staff)):
    # Block pure admin (not impersonating)
    if current_user["role"] == "admin" and not current_user.get("impersonated_by"):
        raise HTTPException(status_code=400, detail="Admin does not purchase addons")
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    all_addons = await _op.db.addons.find({"deleted_at": None}, {"_id": 0}).to_list(100)
    active = operator.get("active_addons", [])
    addon_expiry = operator.get("addon_expiry", {})
    plan_addons = []
    if operator.get("saas_plan_id"):
        plan = await _op.db.saas_plans.find_one({"id": operator["saas_plan_id"], "deleted_at": None}, {"_id": 0})
        if plan:
            plan_addons = plan.get("included_addons", [])
    result = []
    for addon in all_addons:
        status = "available"
        expires_at = None
        if addon["code"] in active:
            status = "purchased"
            expires_at = addon_expiry.get(addon["code"])
        elif addon["code"] in plan_addons:
            status = "included_in_plan"
            expires_at = operator.get("subscription_ends_at")
        result.append({
            "id": addon["id"], "name": addon["name"], "code": addon["code"],
            "price": addon["price"], "description": addon.get("description", ""),
            "status": status, "expires_at": expires_at
        })
    return result


@router.post("/checkout/validate-coupon")
async def validate_coupon(
    code: str, amount: float,
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    """Validate a discount code and return the discount amount."""
    if current_user["role"] == "admin" and not current_user.get("impersonated_by"):
        raise HTTPException(status_code=400, detail="Admin cannot use coupons")
    now = datetime.now(timezone.utc)
    doc = await _op.db.discount_codes.find_one({"code": code.upper(), "deleted_at": None}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Invalid discount code")
    if not doc.get("is_active", True):
        raise HTTPException(status_code=400, detail="Discount code is inactive")
    if doc.get("expiry_date"):
        expiry = datetime.fromisoformat(doc["expiry_date"])
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if now > expiry:
            raise HTTPException(status_code=400, detail="Discount code has expired")
    max_r = doc.get("max_redemptions", 0)
    if max_r > 0 and doc.get("used_count", 0) >= max_r:
        raise HTTPException(status_code=400, detail="Discount code redemption limit reached")
    # Per-operator: each operator can only use a coupon once in their lifetime
    operator_id = current_user.get("operator_id", "")
    if operator_id and operator_id in doc.get("redeemed_by", []):
        raise HTTPException(status_code=400, detail="You have already used this discount code")
    # Calculate discount
    if doc["discount_type"] == "percentage":
        discount_amount = round(amount * doc["discount_value"] / 100, 2)
    else:
        discount_amount = min(doc["discount_value"], amount)
    final_amount = max(0, amount - discount_amount)
    return {
        "valid": True,
        "code": doc["code"],
        "discount_type": doc["discount_type"],
        "discount_value": doc["discount_value"],
        "discount_amount": discount_amount,
        "final_amount": final_amount,
        "message": f"{'{}%'.format(int(doc['discount_value'])) if doc['discount_type'] == 'percentage' else '₹{}'.format(int(doc['discount_value']))} discount applied!"
    }


@router.post("/checkout/create-order")
async def create_checkout_order(
    item_type: str, item_code: str = "", months: int = 1, plan_id: str = "",
    addon_codes: str = "", coupon_code: str = "",
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot checkout")
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    settings = await _op.db.global_settings.find_one({"type": "platform"}, {"_id": 0})
    gst_rate = settings.get("gst_rate", 18) if settings else 18
    description = base_amount = receipt_prefix = ""
    base_amount = 0
    selected_addon_codes = [c.strip() for c in addon_codes.split(",") if c.strip()] if addon_codes else []

    # Block read-only operators from purchasing add-ons, but allow subscription renewals
    if item_type == "addon" and await _op.check_operator_read_only(current_user["operator_id"]):
        raise HTTPException(status_code=403, detail="Account is in read-only mode. Please renew your subscription first.")

    if item_type == "addon":
        # Block addon purchase on trial plan
        if operator.get("status") == "trial":
            raise HTTPException(status_code=403, detail="Please subscribe to a paid plan to purchase add-ons.")
        addon = await _op.db.addons.find_one({"code": item_code, "deleted_at": None}, {"_id": 0})
        if not addon:
            raise HTTPException(status_code=404, detail="Add-on not found")
        if item_code in operator.get("active_addons", []):
            raise HTTPException(status_code=400, detail="Add-on already active")
        if operator.get("saas_plan_id"):
            sp = await _op.db.saas_plans.find_one({"id": operator["saas_plan_id"], "deleted_at": None}, {"_id": 0})
            if sp and item_code in sp.get("included_addons", []):
                active = operator.get("active_addons", [])
                active.append(item_code)
                await _op.db.operators.update_one({"id": operator["id"]}, {"$set": {"active_addons": active}})
                return {"status": "activated_free", "message": f"{addon['name']} is included in your plan and activated!"}
        base_amount = addon["price"]
        description = f"Add-on: {addon['name']} (Monthly)"
        receipt_prefix = "ADDON"

    elif item_type == "subscription":
        target_plan_id = plan_id or operator.get("saas_plan_id")
        if not target_plan_id:
            raise HTTPException(status_code=400, detail="No plan selected")
        saas_plan = await _op.db.saas_plans.find_one({"id": target_plan_id, "deleted_at": None}, {"_id": 0})
        if not saas_plan:
            raise HTTPException(status_code=404, detail="Plan not found")

        # Subscription plan logic: Base price is exclusive of GST.
        base_amount = saas_plan["monthly_price"]
        description = f"{saas_plan['name']} — Monthly Subscription"
        selected_addon_codes = []
        receipt_prefix = "SUB"
    else:
        raise HTTPException(status_code=400, detail="Invalid item_type. Use 'addon' or 'subscription'")

    if base_amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be greater than zero")

    from routers.wallet import get_referral_settings
    referral_settings = await get_referral_settings()

    # Apply referral discount on the first eligible transaction using platform settings.
    referral_discount_amount = 0.0
    if operator.get("referral_discount_eligible") and not operator.get("referral_discount_used"):
        referral_discount_amount = min(
            round(base_amount * referral_settings["referral_discount_percent"] / 100, 2),
            referral_settings["referral_discount_max_amount"],
        )

    # Apply coupon discount (before GST)
    discount_amount = 0.0
    applied_coupon = None
    if coupon_code:
        coupon_doc = await _op.db.discount_codes.find_one({"code": coupon_code.upper(), "deleted_at": None}, {"_id": 0})
        if coupon_doc and coupon_doc.get("is_active"):
            now_check = datetime.now(timezone.utc)
            valid = True
            if coupon_doc.get("expiry_date"):
                exp = datetime.fromisoformat(coupon_doc["expiry_date"])
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if now_check > exp:
                    valid = False
            max_r = coupon_doc.get("max_redemptions", 0)
            if max_r > 0 and coupon_doc.get("used_count", 0) >= max_r:
                valid = False
            if valid:
                # Per-operator: each operator can only use a coupon once in their lifetime
                if operator["id"] in coupon_doc.get("redeemed_by", []):
                    valid = False
            if valid:
                if coupon_doc["discount_type"] == "percentage":
                    discount_amount = round(base_amount * coupon_doc["discount_value"] / 100, 2)
                else:
                    discount_amount = min(coupon_doc["discount_value"], base_amount)
                applied_coupon = coupon_code.upper()
    discounted_base = round(base_amount - discount_amount - referral_discount_amount, 2)

    # Calculate GST on the discounted base amount for all SaaS checkout items (if enabled)
    platform_settings = await _op.db.global_settings.find_one({"type": "platform"}, {"_id": 0}) or {}
    gst_enabled_on_saas = platform_settings.get("gst_enabled_on_saas_plans", True)
    gst_amount = round(discounted_base * gst_rate / 100, 2) if gst_enabled_on_saas else 0
    exact_total = discounted_base + gst_amount
    import math
    rounded_total = math.floor(exact_total + 0.5)          # standard half-up rounding → int
    rounding_diff = round(rounded_total - exact_total, 2)  # +ve = rounded up, -ve = rounded down

    # Use active platform payment gateway (Razorpay or Cashfree) from DB, fallback to env vars
    from services.payment_gateway_service import get_platform_payment_gateway
    platform_gw = await get_platform_payment_gateway(_op.db)
    if not platform_gw:
        raise HTTPException(status_code=500, detail="Platform payment gateway not configured. Please contact admin.")

    gw_type = platform_gw["gateway_type"]
    order_id = _op.generate_id()
    now = datetime.now(timezone.utc)
    platform_name = settings.get("platform_name", "E-Bill") if settings else "E-Bill"

    base_order_doc = {
        "id": order_id,
        "gateway_type": gw_type,
        "operator_id": operator["id"], "item_type": item_type,
        "item_code": item_code, "plan_id": plan_id, "months": months,
        "addon_codes": selected_addon_codes,
        "base_amount": base_amount, "discount_amount": discount_amount,
        "referral_discount_amount": referral_discount_amount,
        "discounted_base": discounted_base,
        "gst_amount": gst_amount,
        "exact_total": exact_total, "rounding_diff": rounding_diff,
        "total_amount": rounded_total,
        "coupon_code": applied_coupon,
        "description": description, "status": "created",
        "created_at": now.isoformat(), "deleted_at": None
    }
    common_resp = {
        "gateway_type": gw_type,
        "currency": "INR",
        "name": platform_name, "description": description,
        "base_amount": base_amount, "discount_amount": discount_amount,
        "referral_discount_amount": referral_discount_amount,
        "discounted_base": discounted_base,
        "gst_amount": gst_amount,
        "exact_total": exact_total, "rounding_diff": rounding_diff,
        "total_amount": rounded_total,
        "coupon_code": applied_coupon,
        "prefill": {"name": operator.get("owner_name", ""), "email": operator.get("email", ""), "contact": operator.get("phone", "")}
    }

    if gw_type == "cashfree":
        from services.cashfree_service import CashfreeService
        cf = CashfreeService(platform_gw["api_key"], platform_gw["api_secret"], platform_gw.get("environment"))
        cf_order_id = f"{receipt_prefix}_{order_id[:16]}"
        cf_order = await cf.create_order(
            order_id=cf_order_id,
            amount=rounded_total,
            currency="INR",
            customer_id=operator["id"],
            customer_name=operator.get("owner_name", "") or operator.get("company_name", ""),
            customer_email=operator.get("email", ""),
            customer_phone=operator.get("phone", ""),
            order_note=description,
            order_tags={
                "type": item_type, "item_code": item_code, "plan_id": plan_id,
                "months": str(months), "operator_id": operator["id"], "internal_order_id": order_id,
            },
        )
        await _op.db.checkout_orders.insert_one({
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
            "amount": rounded_total,
        }

    from services.razorpay_service import RazorpayService
    rz = RazorpayService(platform_gw["api_key"], platform_gw["api_secret"])
    order = rz.create_order(
        amount=rounded_total, receipt=f"{receipt_prefix}-{order_id[:8]}",
        notes={"type": item_type, "item_code": item_code, "plan_id": plan_id,
               "months": str(months), "operator_id": operator["id"], "internal_order_id": order_id}
    )
    await _op.db.checkout_orders.insert_one({**base_order_doc, "razorpay_order_id": order["id"]})
    return {
        **common_resp,
        "razorpay_order_id": order["id"], "razorpay_key": platform_gw["api_key"],
        "amount": rounded_total * 100,
    }


@router.post("/checkout/verify")
async def verify_checkout_payment(
    razorpay_order_id: Optional[str] = None,
    razorpay_payment_id: Optional[str] = None,
    razorpay_signature: Optional[str] = None,
    cashfree_order_id: Optional[str] = None,
    gateway_type: Optional[str] = None,
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot verify checkout")
    from services.payment_gateway_service import get_platform_payment_gateway, normalize_gateway_type

    operator_id = current_user["operator_id"]
    if cashfree_order_id or normalize_gateway_type(gateway_type) == "cashfree":
        target_cf_id = cashfree_order_id or razorpay_order_id
        if not target_cf_id:
            raise HTTPException(status_code=400, detail="cashfree_order_id is required")
        order = await _op.db.checkout_orders.find_one(
            {"cashfree_order_id": target_cf_id, "operator_id": operator_id}, {"_id": 0}
        )
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.get("status") == "paid":
            return {"status": "success", "message": "Payment already verified"}

        platform_gw = await get_platform_payment_gateway(_op.db, preferred_type="cashfree")
        if not platform_gw or platform_gw["gateway_type"] != "cashfree":
            raise HTTPException(status_code=500, detail="Cashfree payment gateway not configured. Please contact admin.")
        from services.cashfree_service import CashfreeService
        cf = CashfreeService(platform_gw["api_key"], platform_gw["api_secret"], platform_gw.get("environment"))
        paid, payment_info = await cf.verify_order_paid(target_cf_id)
        if not paid:
            raise HTTPException(status_code=400, detail="Cashfree payment verification failed or payment pending")
        payment_ref_id = str((payment_info or {}).get("cf_payment_id") or target_cf_id)
        order_filter = {"cashfree_order_id": target_cf_id}
        order_update = {"cashfree_payment_id": payment_ref_id, "payment_id": payment_ref_id, "gateway_type": "cashfree"}
        payment_record_gw = {"cashfree_order_id": target_cf_id, "cashfree_payment_id": payment_ref_id, "gateway_type": "cashfree"}
    else:
        if not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
            raise HTTPException(status_code=400, detail="Missing payment verification parameters")
        platform_gw = await get_platform_payment_gateway(_op.db, preferred_type="razorpay")
        if not platform_gw:
            raise HTTPException(status_code=500, detail="Platform payment gateway not configured. Please contact admin.")

        from services.razorpay_service import RazorpayService
        rz = RazorpayService(platform_gw["api_key"], platform_gw["api_secret"])
        if not rz.verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
            raise HTTPException(status_code=400, detail="Payment verification failed")

        order = await _op.db.checkout_orders.find_one(
            {"razorpay_order_id": razorpay_order_id, "operator_id": operator_id}, {"_id": 0}
        )
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.get("status") == "paid":
            return {"status": "success", "message": "Payment already verified"}
        payment_ref_id = razorpay_payment_id
        order_filter = {"razorpay_order_id": razorpay_order_id}
        order_update = {"razorpay_payment_id": razorpay_payment_id, "payment_id": razorpay_payment_id, "gateway_type": "razorpay"}
        payment_record_gw = {"razorpay_order_id": razorpay_order_id, "razorpay_payment_id": razorpay_payment_id, "gateway_type": "razorpay"}

    now = datetime.now(timezone.utc)
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"]}, {"_id": 0})

    if order["item_type"] == "addon":
        active = operator.get("active_addons", [])
        addon_expiry = operator.get("addon_expiry", {})
        new_code = order["item_code"]
        if new_code not in active:
            active.append(new_code)
        # Expiry = current subscription end date
        expiry_date = operator.get("subscription_ends_at") or now.isoformat()
        addon_expiry[new_code] = expiry_date
        await _op.db.operators.update_one(
            {"id": operator["id"]},
            {"$set": {"active_addons": active, "addon_expiry": addon_expiry, "updated_at": now.isoformat()}}
        )
        result_msg = f"Add-on '{new_code}' activated"

    elif order["item_type"] == "subscription":
        from dateutil.relativedelta import relativedelta
        current_end = operator.get("subscription_ends_at")
        start = now
        if current_end:
            start = datetime.fromisoformat(current_end)
            if start < now:
                start = now
        new_end = start + relativedelta(months=order["months"])
        new_end_iso = new_end.isoformat()
        update_fields = {
            "subscription_ends_at": new_end_iso, "status": "active",
            "is_read_only": False, "updated_at": now.isoformat()
        }
        if order.get("plan_id"):
            update_fields["saas_plan_id"] = order["plan_id"]
        # Extend all existing active addons expiry to new subscription end date
        addon_expiry = operator.get("addon_expiry", {})
        active = operator.get("active_addons", [])
        for code in active:
            addon_expiry[code] = new_end_iso
        # Activate any addons bundled with this subscription order
        if order.get("addon_codes"):
            for code in order["addon_codes"]:
                if code not in active:
                    active.append(code)
                    # If staff_management addon, set max_staff = 5
                    if code == "staff_management":
                        update_fields["max_staff"] = 5
                addon_expiry[code] = new_end_iso
            update_fields["active_addons"] = active
        update_fields["addon_expiry"] = addon_expiry
        await _op.db.operators.update_one({"id": operator["id"]}, {"$set": update_fields})
        
        # Credit the operator's wallet with the pre-GST base amount
        from routers.wallet import credit_wallet
        await _op.credit_wallet(
            operator_id=operator["id"],
            amount=order["base_amount"],
            description=f"Subscription Credit: {order['item_code'] or order.get('plan_id', '')}",
            tx_type="subscription_credit"
        )
        
        result_msg = f"Subscription extended by {order['months']} month(s) and wallet credited ₹{order['base_amount']}"
    else:
        result_msg = "Payment verified"

    await _op.db.checkout_orders.update_one(
        order_filter,
        {"$set": {"status": "paid", **order_update, "paid_at": now.isoformat()}}
    )

    # Increment coupon used_count and record operator if a coupon was applied
    if order.get("coupon_code"):
        await _op.db.discount_codes.update_one(
            {"code": order["coupon_code"]},
            {
                "$inc": {"used_count": 1},
                "$addToSet": {"redeemed_by": operator["id"]}
            }
        )

    payment_record = {
        "id": _op.generate_id(), "operator_id": operator["id"],
        "order_id": order["id"], **payment_record_gw,
        "item_type": order["item_type"], "item_code": order.get("item_code", ""),
        "base_amount": order["base_amount"],
        "discount_amount": order.get("discount_amount", 0),
        "referral_discount_amount": order.get("referral_discount_amount", 0),
        "coupon_code": order.get("coupon_code"),
        "gst_amount": order["gst_amount"],
        "total_amount": order["total_amount"], "status": "completed",
        "created_at": now.isoformat(), "deleted_at": None
    }
    await _op.db.saas_payments.insert_one(payment_record)

    if order["item_type"] == "subscription":
        try:
            from routers.wallet import apply_referral_reward
            # Mark referral discount as used (first transaction)
            if operator.get("referral_discount_eligible") and not operator.get("referral_discount_used"):
                await _op.db.operators.update_one(
                    {"id": operator["id"]},
                    {"$set": {"referral_discount_used": True, "updated_at": now.isoformat()}}
                )
            # Subscription pricing is a flat SaaS fee; only referral reward affects wallet here.
            await apply_referral_reward(operator["id"], order["total_amount"], payment_ref_id)
        except Exception as e:
            logger.warning(f"Subscription post-payment wallet updates failed: {e}")

    await _op.log_audit(
        current_user["id"], current_user["name"], current_user["role"],
        "payment", "checkout", None, {"type": order["item_type"], "amount": order["total_amount"]},
        ip_address=current_user.get("_ip_address"),
        operator_id=operator["id"]
    )
    return {"status": "success", "message": result_msg}


@router.get("/subscription")
async def get_operator_subscription(current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin does not have a subscription")
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    access_state = await _op.get_operator_access_state(current_user["operator_id"])
    saas_plan = None
    current_plan_id = operator.get("saas_plan_id")
    
    if current_plan_id:
        saas_plan = await _op.db.saas_plans.find_one({"id": current_plan_id, "deleted_at": None}, {"_id": 0})
    
    available_plans = await _op.db.saas_plans.find({"deleted_at": None, "trial_enabled": False}, {"_id": 0}).to_list(50)
    subscriber_count = await _op.db.subscribers.count_documents(
        {"operator_id": operator["id"], "status": "active", "deleted_at": None}
    )
    
    # Validate that the current plan ID exists in available plans
    plan_id_valid = False
    if current_plan_id and saas_plan:
        # Check if the current plan ID matches one in available plans
        plan_id_valid = any(p["id"] == current_plan_id for p in available_plans)

    # Compute effective status: if stored as "active" but subscription has actually expired,
    # return "expired" so the frontend displays the correct state without waiting for the cron job
    raw_status = operator.get("status", "unknown")
    effective_status = raw_status
    if raw_status == "active":
        subscription_ends = operator.get("subscription_ends_at")
        if subscription_ends:
            if isinstance(subscription_ends, str):
                subscription_ends_dt = datetime.fromisoformat(subscription_ends)
            else:
                subscription_ends_dt = subscription_ends
            if subscription_ends_dt.tzinfo is None:
                subscription_ends_dt = subscription_ends_dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > subscription_ends_dt:
                effective_status = "expired"
    
    return {
        "operator_id": operator["id"], "company_name": operator.get("company_name", ""),
        "status": effective_status,
        "saas_plan_id": current_plan_id,
        "saas_plan_name": operator.get("saas_plan_name") or (saas_plan["name"] if saas_plan else None),
        "saas_plan_price": saas_plan.get("monthly_price") if saas_plan else None,
        "per_invoice_price": saas_plan.get("per_invoice_price", 10.0) if saas_plan else 10.0,
        "subscriber_count": subscriber_count,
        "subscription_ends_at": operator.get("subscription_ends_at"),
        "trial_ends_at": operator.get("trial_ends_at"),
        "is_read_only": access_state["is_read_only"],
        "maintenance_mode": access_state["maintenance_mode"],
        "maintenance_message": access_state["maintenance_message"],
        "plan_validation": {
            "is_valid": plan_id_valid,
            "current_plan_id": current_plan_id,
            "plan_exists_in_available": plan_id_valid,
        },
        "available_plans": [
            {
                "id": p["id"], "name": p["name"],
                "monthly_price": p.get("monthly_price", 0),
                "per_invoice_price": p.get("per_invoice_price", 10.0),
                "included_addons": p.get("included_addons", []),
            }
            for p in available_plans
        ]
    }


@router.get("/payment-history")
async def get_operator_payment_history(current_user: dict = Depends(_op.require_operator_no_staff)):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin does not have payment history")
    payments = await _op.db.saas_payments.find(
        {"operator_id": current_user["operator_id"], "status": "completed", "deleted_at": None}, {"_id": 0}
    ).sort("created_at", -1).to_list(200)
    return payments


@router.post("/renew-subscription")
async def renew_operator_subscription(
    plan_id: Optional[str] = None, months: int = 1,
    current_user: dict = Depends(_op.require_operator_no_staff)
):
    if current_user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Admin cannot renew")
    # Read-only operators are explicitly allowed to renew — that's how they exit read-only mode
    operator = await _op.db.operators.find_one({"id": current_user["operator_id"], "deleted_at": None}, {"_id": 0})
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")
    
    # Check renewal window: allow renewal from 3 days before expiry until the expiry date
    now = datetime.now(timezone.utc)
    subscription_ends = operator.get("subscription_ends_at") or operator.get("trial_ends_at")
    if subscription_ends:
        if isinstance(subscription_ends, str):
            subscription_ends = datetime.fromisoformat(subscription_ends)
        if subscription_ends.tzinfo is None:
            subscription_ends = subscription_ends.replace(tzinfo=timezone.utc)
        
        # Calculate the renewal window start (3 days before expiry)
        renewal_window_start = subscription_ends - timedelta(days=3)
        
        # Check if current time is within the renewal window
        if now < renewal_window_start:
            days_until_window = (renewal_window_start - now).days
            raise HTTPException(
                status_code=400, 
                detail=f"Renewal is available 3 days before expiry. You can renew in {days_until_window} days."
            )
        if now > subscription_ends:
            # Allow renewal even after expiry
            pass
    
    target_plan_id = plan_id or operator.get("saas_plan_id")
    if not target_plan_id:
        raise HTTPException(status_code=400, detail="No plan selected.")
    saas_plan = await _op.db.saas_plans.find_one({"id": target_plan_id, "deleted_at": None}, {"_id": 0})
    if not saas_plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    amount = saas_plan["monthly_price"] * months
    gst_amount = 0
    if saas_plan.get("gst_applicable"):
        settings = await _op.db.global_settings.find_one({"type": "platform"}, {"_id": 0})
        gst_rate = settings.get("gst_rate", 18) if settings else 18
        gst_amount = round(amount * gst_rate / 100, 2)
    import math
    exact_total = round(amount + gst_amount, 2)
    total_amount = math.floor(exact_total + 0.5)           # standard half-up round to int
    rounding_diff = round(total_amount - exact_total, 2)
    renewal_id = _op.generate_id()
    payment_link = None
    from services.payment_gateway_service import get_platform_payment_gateway
    platform_gw = await get_platform_payment_gateway(_op.db)
    if platform_gw and total_amount > 0:
        try:
            if platform_gw["gateway_type"] == "cashfree":
                from services.cashfree_service import CashfreeService
                cf = CashfreeService(platform_gw["api_key"], platform_gw["api_secret"], platform_gw.get("environment"))
                result = await cf.create_payment_link(
                    link_id=f"SAAS_{renewal_id[:16]}",
                    amount=total_amount,
                    purpose=f"SaaS Subscription: {saas_plan['name']} x {months} month(s)",
                    customer_name=operator.get("owner_name", "Operator"),
                    customer_email=operator.get("email", ""),
                    customer_phone=operator.get("phone", ""),
                    notes={"invoice_number": f"SAAS-{renewal_id[:8]}"},
                )
                if result:
                    payment_link = result.get("short_url")
            else:
                from services.razorpay_service import RazorpayService
                rz = RazorpayService(platform_gw["api_key"], platform_gw["api_secret"])
                result = rz.create_payment_link(
                    amount=total_amount,
                    description=f"SaaS Subscription: {saas_plan['name']} x {months} month(s)",
                    customer_name=operator.get("owner_name", "Operator"),
                    customer_email=operator.get("email", ""),
                    customer_phone=operator.get("phone", ""),
                    invoice_number=f"SAAS-{renewal_id[:8]}"
                )
                if result:
                    payment_link = result.get("short_url")
        except Exception as e:
            logger.warning(f"SaaS renewal payment link creation failed: {e}")
    renewal_now = datetime.now(timezone.utc)
    renewal = {
        "id": renewal_id, "operator_id": operator["id"],
        "plan_id": target_plan_id, "plan_name": saas_plan["name"],
        "months": months, "base_amount": amount, "gst_amount": gst_amount,
        "exact_total": exact_total, "rounding_diff": rounding_diff,
        "total_amount": total_amount, "payment_link": payment_link,
        "status": "pending", "created_at": renewal_now.isoformat(), "deleted_at": None
    }
    await _op.db.saas_payments.insert_one(renewal)
    renewal.pop("_id", None)
    return renewal


