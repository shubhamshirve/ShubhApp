import { loadRazorpayScript } from "./razorpay";
import { loadCashfreeScript } from "./cashfree";

/**
 * Launch either Cashfree JS v3 modal or Razorpay Checkout depending on `orderData.gateway_type`.
 */
export async function openGatewayCheckout({
  orderData,
  name = "E-Bill",
  description = "",
  prefill = {},
  themeColor = "#0f172a",
  onRazorpayVerify,
  onCashfreeVerify,
  onDismiss,
  onError,
}) {
  const gatewayType = String(orderData?.gateway_type || "razorpay").toLowerCase();

  if (gatewayType === "cashfree") {
    const loaded = await loadCashfreeScript();
    if (!loaded || !window.Cashfree) {
      onError?.("Payment gateway failed to load. Please try again.");
      return;
    }
    if (!orderData?.payment_session_id || !orderData?.cashfree_order_id) {
      onError?.("Invalid Cashfree payment session.");
      return;
    }

    try {
      const cashfree = window.Cashfree({
        mode: orderData.cashfree_environment === "sandbox" ? "sandbox" : "production",
      });
      const result = await cashfree.checkout({
        paymentSessionId: orderData.payment_session_id,
        redirectTarget: "_modal",
      });

      if (result?.error) {
        onError?.(result.error.message || "Payment cancelled or failed.");
        return;
      }

      if (result?.paymentDetails || result?.redirect) {
        await onCashfreeVerify?.(orderData.cashfree_order_id);
        return;
      }

      // Modal closed cleanly without error/paymentDetails: check once or treat as dismissed
      try {
        await onCashfreeVerify?.(orderData.cashfree_order_id, { quietIfUnpaid: true });
      } catch {
        onDismiss?.();
      }
    } catch (err) {
      onError?.(err?.message || "Failed to initiate Cashfree checkout.");
    }
    return;
  }

  const scriptLoaded = await loadRazorpayScript();
  if (!scriptLoaded || !window.Razorpay) {
    onError?.("Payment gateway failed to load. Please try again.");
    return;
  }

  const options = {
    key: orderData.razorpay_key,
    amount: orderData.amount,
    currency: orderData.currency || "INR",
    name: name || orderData.name || "E-Bill",
    description: description || orderData.description || "",
    order_id: orderData.razorpay_order_id,
    prefill: prefill || orderData.prefill || {},
    theme: { color: themeColor },
    handler: async (response) => {
      await onRazorpayVerify?.(response);
    },
    modal: {
      ondismiss: () => {
        onDismiss?.();
      },
    },
  };

  const rzp = new window.Razorpay(options);
  rzp.on("payment.failed", (response) => {
    onError?.(`Payment failed: ${response?.error?.description || "Transaction failed"}`);
  });
  rzp.open();
}
