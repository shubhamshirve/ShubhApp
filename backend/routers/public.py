"""Public router: unauthenticated access to invoices for customers."""
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from datetime import datetime, timezone
import asyncio
import logging

from database import db
from services.invoice_view_service import get_invoice_view_context

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/public", tags=["Public"])


# ── Addon helper (copied since we can't import with circular deps) ──────────
async def _has_addon(operator_id: str, addon_code: str) -> bool:
    operator = await db.operators.find_one({"id": operator_id, "deleted_at": None}, {"_id": 0})
    if not operator:
        return False
    if addon_code in operator.get("active_addons", []):
        return True
    plan_id = operator.get("saas_plan_id")
    if plan_id:
        plan = await db.saas_plans.find_one({"id": plan_id, "deleted_at": None}, {"_id": 0})
        if plan and addon_code in plan.get("included_addons", []):
            return True
    return False


async def _get_payment_gateway_for_operator(operator_id: str):
    """Determine which payment gateway keys to use for an operator's subscriber payments.
    """
    if not await _has_addon(operator_id, "payment_gateway"):
        return None

    return await db.payment_gateways.find_one({"operator_id": operator_id, "is_active": True}, {"_id": 0})


# ── GET /public/invoice/{invoice_ref} ─────────────────────────────────────────
@router.get("/invoice/{invoice_ref}")
async def get_public_invoice(invoice_ref: str):
    """Get invoice details for public viewing (no auth required)."""
    context = await get_invoice_view_context(invoice_ref)
    invoice = context["invoice"]
    operator = context["operator"]
    subscriber = context["subscriber"]
    plan = context["plan"]
    inv_settings = context["invoice_settings"]
    operator_id = invoice["operator_id"]

    # Check if payment gateway is available (ordered by operator's preferred gateway)
    from services.payment_gateway_service import get_operator_payment_gateway, list_operator_payment_gateways
    available_gateways = await list_operator_payment_gateways(db, operator_id, allow_platform_fallback=False)
    gateway = await get_operator_payment_gateway(db, operator_id, allow_platform_fallback=False)
    has_payment = gateway is not None
    gw_type = gateway["gateway_type"] if gateway else None
    razorpay_key = gateway["api_key"] if (gateway and gw_type == "razorpay") else None
    cf_env = None
    if gateway and gw_type == "cashfree":
        from services.cashfree_service import CashfreeService
        cf_env = CashfreeService._resolve_environment(gateway.get("environment"), gateway.get("api_secret", ""))
    public_gateways = []
    for ag in available_gateways:
        entry = {"gateway_type": ag["gateway_type"]}
        if ag["gateway_type"] == "razorpay":
            entry["razorpay_key"] = ag["api_key"]
        elif ag["gateway_type"] == "cashfree":
            from services.cashfree_service import CashfreeService
            entry["cashfree_environment"] = CashfreeService._resolve_environment(ag.get("environment"), ag.get("api_secret", ""))
        public_gateways.append(entry)

    return {
        "invoice": {
            "id": invoice["id"],
            "invoice_number": invoice.get("invoice_number", ""),
            "subscriber_id": invoice["subscriber_id"],
            "subscriber_name": invoice.get("subscriber_name", ""),
            "plan_id": invoice.get("plan_id"),
            "plan_name": invoice.get("plan_name", ""),
            "base_amount": invoice.get("base_amount", 0),
            "discount": invoice.get("discount", 0),
            "tax_amount": invoice.get("tax_amount", 0),
            "final_amount": invoice.get("final_amount", 0),
            "service_start_date": invoice.get("service_start_date"),
            "service_end_date": invoice.get("service_end_date"),
            "due_date": invoice.get("due_date"),
            "status": invoice["status"],
            "payment_link": invoice.get("payment_link"),
            "created_at": invoice["created_at"],
            "payment_id": invoice.get("payment_id"),
            "paid_at": invoice.get("paid_at"),
            "line_items": [
                {k: v for k, v in item.items() if k != "buying_cost"}
                for item in (invoice.get("line_items") or [])
            ],
            "amount_paid": invoice.get("amount_paid") or 0,
            "payments_received": invoice.get("payments_received") or [],
        },
        "operator": {
            "company_name": operator.get("company_name", ""),
            "owner_name": operator.get("owner_name", ""),
            "gst_number": operator.get("gst_number"),
            "charge_gst": operator.get("charge_gst", False),
            "phone": inv_settings.get("company_phone", ""),
            "email": inv_settings.get("company_email", ""),
            "company_address": inv_settings.get("company_address", ""),
            "logo_url": inv_settings.get("logo_url"),
            "bank_account_name": operator.get("bank_account_name"),
            "bank_account_number": operator.get("bank_account_number"),
            "bank_ifsc": operator.get("bank_ifsc"),
            "bank_name": operator.get("bank_name"),
            "upi_id": operator.get("upi_id"),
        },
        "subscriber": {
            "name": subscriber.get("name", ""),
            "email": subscriber.get("email", ""),
            "phone": subscriber.get("whatsapp_number", ""),
            "address": subscriber.get("address", ""),
        } if subscriber else None,
        "plan": {
            "name": plan.get("name", "") if plan else "",
            "description": plan.get("description") if plan else None,
            "tax_percentage": plan.get("tax_percentage", 0) if plan else 0,
            "tax_type": plan.get("tax_type", "none") if plan else "none",
            "validity": plan.get("validity", "") if plan else "",
        } if plan else None,
        "invoice_settings": inv_settings,
        "payment": {
            "enabled": has_payment,
            "gateway_type": gw_type,
            "razorpay_key": razorpay_key,
            "cashfree_environment": cf_env,
            "available_gateways": public_gateways,
        },
    }


# ── POST /public/invoice/{invoice_ref}/create-payment-order ───────────────────
@router.post("/invoice/{invoice_ref}/create-payment-order")
async def create_public_payment_order(invoice_ref: str, gateway_type: str | None = None):
    """Create a payment gateway order (Razorpay or Cashfree) for a public invoice payment (no auth)."""
    from services.payment_gateway_service import get_operator_payment_gateway

    context = await get_invoice_view_context(invoice_ref)
    invoice = context["invoice"]

    if invoice["status"] == "paid":
        raise HTTPException(status_code=400, detail="Invoice is already paid")

    if invoice["status"] == "cancelled":
        raise HTTPException(status_code=400, detail="Invoice is cancelled")

    operator_id = invoice["operator_id"]
    if not await _has_addon(operator_id, "payment_gateway"):
        raise HTTPException(status_code=400, detail="Payment gateway not available for this invoice")
    gateway = await get_operator_payment_gateway(
        db,
        operator_id,
        allow_platform_fallback=False,
        preferred_type=gateway_type,
        strict_preferred=bool(gateway_type),
    )
    if not gateway:
        raise HTTPException(status_code=400, detail="Payment gateway not available for this invoice")

    subscriber = context["subscriber"]
    operator = context["operator"]
    gw_type = gateway["gateway_type"]

    try:
        base_meta = {
            "gateway_type": gw_type,
            "amount": invoice["final_amount"],
            "currency": "INR",
            "invoice_number": invoice["invoice_number"],
            "operator_name": operator.get("company_name", "") if operator else "",
            "subscriber_name": subscriber.get("name", "") if subscriber else "",
            "subscriber_email": subscriber.get("email", "") if subscriber else "",
            "subscriber_phone": subscriber.get("whatsapp_number", "") if subscriber else "",
        }
        if gw_type == "cashfree":
            from services.cashfree_service import CashfreeService
            cf = CashfreeService(gateway["api_key"], gateway["api_secret"], gateway.get("environment"))
            cf_order_id = f"INV_{invoice['id'][:16]}_{datetime.now(timezone.utc).strftime('%H%M%S')}"
            cf_order = await cf.create_order(
                order_id=cf_order_id,
                amount=invoice["final_amount"],
                currency="INR",
                customer_id=invoice.get("subscriber_id") or invoice["id"],
                customer_name=subscriber.get("name", "") if subscriber else "",
                customer_email=subscriber.get("email", "") if subscriber else "",
                customer_phone=subscriber.get("whatsapp_number", "") if subscriber else "",
                order_note=f"Invoice {invoice['invoice_number']}",
                order_tags={
                    "invoice_id": invoice["id"],
                    "invoice_number": invoice["invoice_number"],
                    "type": "public_invoice_payment",
                },
            )
            await db.invoices.update_one(
                {"id": invoice["id"]},
                {"$set": {
                    "cashfree_order_id": cf_order["id"],
                    "payment_gateway": "cashfree",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }},
            )
            return {
                **base_meta,
                "cashfree_order_id": cf_order["id"],
                "payment_session_id": cf_order.get("payment_session_id"),
                "cashfree_environment": cf_order.get("environment", cf.environment),
            }

        from services.razorpay_service import RazorpayService
        rz = RazorpayService(gateway["api_key"], gateway["api_secret"])
        order = rz.create_order(
            amount=invoice["final_amount"],
            currency="INR",
            receipt=f"inv_{invoice['invoice_number']}",
            notes={
                "invoice_id": invoice["id"],
                "invoice_number": invoice["invoice_number"],
                "subscriber_name": invoice.get("subscriber_name", ""),
                "type": "public_invoice_payment",
            },
        )
        return {
            **base_meta,
            "razorpay_order_id": order["id"],
            "razorpay_key": gateway["api_key"],
        }
    except Exception as e:
        logger.error(f"Public payment order creation failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create payment order: {e}")


# ── POST /public/invoice/{invoice_ref}/verify-payment ─────────────────────────
@router.post("/invoice/{invoice_ref}/verify-payment")
async def verify_public_payment(
    invoice_ref: str,
    razorpay_order_id: str | None = Query(default=None),
    razorpay_payment_id: str | None = Query(default=None),
    razorpay_signature: str | None = Query(default=None),
    cashfree_order_id: str | None = Query(default=None),
    gateway_type: str | None = Query(default=None),
):
    """Verify payment (Razorpay or Cashfree) and mark invoice as paid (no auth)."""
    from services.payment_gateway_service import get_operator_payment_gateway, normalize_gateway_type

    context = await get_invoice_view_context(invoice_ref)
    invoice = context["invoice"]

    if invoice["status"] == "paid":
        return {"message": "Invoice already paid", "status": "paid"}

    operator_id = invoice["operator_id"]
    if not await _has_addon(operator_id, "payment_gateway"):
        raise HTTPException(status_code=400, detail="Payment gateway not available")
    gateway = await get_operator_payment_gateway(
        db,
        operator_id,
        allow_platform_fallback=False,
        preferred_type=gateway_type or invoice.get("payment_gateway"),
    )
    if not gateway:
        raise HTTPException(status_code=400, detail="Payment gateway not available")

    now = datetime.now(timezone.utc)
    if cashfree_order_id or normalize_gateway_type(gateway_type) == "cashfree" or gateway["gateway_type"] == "cashfree":
        target_cf_id = cashfree_order_id or razorpay_order_id or invoice.get("cashfree_order_id")
        if not target_cf_id:
            raise HTTPException(status_code=400, detail="cashfree_order_id is required")
        if invoice.get("cashfree_order_id") and invoice["cashfree_order_id"] != target_cf_id:
            raise HTTPException(status_code=400, detail="Cashfree order ID does not match invoice")

        from services.cashfree_service import CashfreeService
        cf = CashfreeService(gateway["api_key"], gateway["api_secret"], gateway.get("environment"))
        paid, payment_info = await cf.verify_order_paid(target_cf_id)
        if not paid:
            raise HTTPException(status_code=400, detail="Cashfree payment verification failed or payment pending")

        cf_payment_id = str((payment_info or {}).get("cf_payment_id") or target_cf_id)
        await db.invoices.update_one(
            {"id": invoice["id"]},
            {"$set": {
                "status": "paid",
                "payment_id": cf_payment_id,
                "payment_mode": "online",
                "payment_gateway": "cashfree",
                "cashfree_order_id": target_cf_id,
                "paid_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }},
        )
        return {"message": "Payment successful", "status": "paid"}

    if not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        raise HTTPException(status_code=400, detail="Missing payment verification parameters")

    from services.razorpay_service import RazorpayService
    rz = RazorpayService(gateway["api_key"], gateway["api_secret"])
    if not rz.verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment verification failed")

    await db.invoices.update_one(
        {"id": invoice["id"]},
        {"$set": {
            "status": "paid",
            "payment_id": razorpay_payment_id,
            "payment_mode": "online",
            "payment_gateway": "razorpay",
            "razorpay_order_id": razorpay_order_id,
            "paid_at": now.isoformat(),
            "updated_at": now.isoformat(),
        }}
    )

    return {"message": "Payment successful", "status": "paid"}


# ── GET /public/invoice/{invoice_ref}/pdf ─────────────────────────────────────
@router.get("/invoice/{invoice_ref}/pdf")
async def get_public_invoice_pdf(invoice_ref: str):
    """Download invoice PDF without authentication."""
    from services.pdf_service import InvoicePDFService

    context = await get_invoice_view_context(invoice_ref)
    invoice = context["invoice"]
    operator = context["operator"]
    subscriber = context["subscriber"]
    plan = context["plan"]
    inv_settings = context["invoice_settings"]
    operator_id = invoice["operator_id"]

    template = inv_settings.get("invoice_template", "classic")

    def _render_pdf() -> bytes:
        qr_code = None
        if invoice.get("payment_link"):
            try:
                from services.cashfree_service import CashfreeService
                qr_code = CashfreeService.generate_qr_code(invoice["payment_link"])
            except Exception:
                pass
        pdf_service = InvoicePDFService()
        return pdf_service.generate_invoice_pdf(
            invoice_data=invoice,
            operator_data={**(operator or {}), **(inv_settings or {})},
            subscriber_data=subscriber or {},
            plan_data=plan or {},
            qr_code_base64=qr_code,
            template=template,
        )

    pdf_bytes = await asyncio.to_thread(_render_pdf)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Invoice_{invoice.get('invoice_number', invoice_ref)}.pdf"},
    )
