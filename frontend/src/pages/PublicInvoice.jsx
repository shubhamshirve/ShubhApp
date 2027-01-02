import { useState, useEffect, useCallback } from "react";
import { useParams } from "react-router-dom";
import axios from "axios";
import { toast, Toaster } from "sonner";
import { resolveMediaUrl } from "../lib/mediaUrl";
import { openGatewayCheckout } from "../lib/paymentCheckout";
import {
  FileText, Download, CreditCard, CheckCircle2, Clock, XCircle,
  Building2, User, MapPin, Phone, Mail, Calendar, IndianRupee,
  AlertCircle, Loader2, Receipt, ArrowLeft, Smartphone
} from "lucide-react";

const API = `${process.env.REACT_APP_BACKEND_URL || ""}/api`;

// Format currency
const formatCurrency = (amount) => {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format(amount || 0);
};

// Format date
const formatDate = (dateStr) => {
  if (!dateStr) return "—";
  return new Date(dateStr).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
};

// Status badge component
const StatusBadge = ({ status }) => {
  const config = {
    pending: { bg: "bg-amber-50 border-amber-200", text: "text-amber-700", icon: Clock, label: "Unpaid" },
    paid: { bg: "bg-emerald-50 border-emerald-200", text: "text-emerald-700", icon: CheckCircle2, label: "Paid" },
    overdue: { bg: "bg-red-50 border-red-200", text: "text-red-700", icon: AlertCircle, label: "Overdue" },
    cancelled: { bg: "bg-slate-50 border-slate-200", text: "text-slate-500", icon: XCircle, label: "Cancelled" },
    partial: { bg: "bg-orange-50 border-orange-200", text: "text-orange-700", icon: Clock, label: "Partially Paid" },
    consolidated: { bg: "bg-slate-50 border-slate-200", text: "text-slate-500", icon: XCircle, label: "Consolidated" },
  };
  const c = config[status] || config.pending;
  const Icon = c.icon;
  return (
    <span className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm font-semibold border ${c.bg} ${c.text}`}>
      <Icon className="w-4 h-4" />
      {c.label}
    </span>
  );
};

export default function PublicInvoice() {
  const { invoiceRef } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [paying, setPaying] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [showUpiModal, setShowUpiModal] = useState(false);

  const fetchInvoice = useCallback(async () => {
    try {
      setLoading(true);
      const res = await axios.get(`${API}/public/invoice/${invoiceRef}`);
      setData(res.data);
    } catch (err) {
      if (err.response?.status === 404) {
        setError("Invoice not found. Please check the URL and try again.");
      } else {
        setError("Failed to load invoice. Please try again later.");
      }
    } finally {
      setLoading(false);
    }
  }, [invoiceRef]);

  useEffect(() => {
    fetchInvoice();
  }, [fetchInvoice]);

  // Set dynamic page title once data is loaded
  useEffect(() => {
    if (data?.subscriber && data?.invoice) {
      const customerName = data.subscriber.name || "Customer";
      const startDate = data.invoice.service_start_date;
      const endDate = data.invoice.service_end_date;
      let tenure = "";
      if (startDate && endDate) {
        const fmt = (d) =>
          new Date(d).toLocaleDateString("en-IN", { month: "short", year: "numeric" });
        const s = fmt(startDate);
        const e = fmt(endDate);
        tenure = s === e ? s : `${s}-${e}`;
      } else if (startDate) {
        tenure = new Date(startDate).toLocaleDateString("en-IN", { month: "short", year: "numeric" });
      } else {
        tenure = data.invoice.invoice_number || "";
      }
      document.title = `EBILL-${customerName}-${tenure}`;
    }
    return () => {
      document.title = "E-Bill";
    };
  }, [data]);

  useEffect(() => {
    if (data) {
      const urlParams = new URLSearchParams(window.location.search);
      if (urlParams.get("print") === "true") {
        setTimeout(() => window.print(), 1000);
      }
    }
  }, [data]);

  // Download PDF
  const handleDownloadPdf = () => {
    window.print();
  };

  // Handle Pay Now
  const handlePayNow = async () => {
    setPaying(true);
    try {
      // Create order (Razorpay or Cashfree based on operator config)
      const orderRes = await axios.post(`${API}/public/invoice/${invoiceRef}/create-payment-order`);
      const orderData = orderRes.data;

      await openGatewayCheckout({
        orderData: {
          ...orderData,
          amount:
            orderData.gateway_type === "cashfree"
              ? orderData.amount
              : Math.round(orderData.amount * 100),
        },
        name: orderData.operator_name,
        description: `Payment for Invoice #${orderData.invoice_number}`,
        prefill: {
          name: orderData.subscriber_name,
          email: orderData.subscriber_email,
          contact: orderData.subscriber_phone,
        },
        themeColor: "#0a4d7a",
        onRazorpayVerify: async (response) => {
          try {
            await axios.post(
              `${API}/public/invoice/${invoiceRef}/verify-payment?gateway_type=razorpay&razorpay_order_id=${response.razorpay_order_id}&razorpay_payment_id=${response.razorpay_payment_id}&razorpay_signature=${response.razorpay_signature}`
            );
            toast.success("Payment successful! Invoice has been marked as paid.");
            fetchInvoice();
          } catch {
            toast.error("Payment verification failed. Please contact support.");
          } finally {
            setPaying(false);
          }
        },
        onCashfreeVerify: async (cashfreeOrderId, { quietIfUnpaid } = {}) => {
          try {
            await axios.post(
              `${API}/public/invoice/${invoiceRef}/verify-payment?gateway_type=cashfree&cashfree_order_id=${cashfreeOrderId}`
            );
            toast.success("Payment successful! Invoice has been marked as paid.");
            fetchInvoice();
          } catch (err) {
            if (quietIfUnpaid) throw err;
            toast.error(err.response?.data?.detail || "Payment verification failed. Please contact support.");
          } finally {
            setPaying(false);
          }
        },
        onDismiss: () => setPaying(false),
        onError: (msg) => {
          toast.error(msg);
          setPaying(false);
        },
      });
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to initiate payment");
      setPaying(false);
    }
  };

  const handlePayViaUpi = (appId) => {
    if (!data?.operator?.upi_id) {
      toast.error("Operator UPI ID not found.");
      return;
    }
    const planName = data.invoice.plan_name || data.plan?.name || "";
    const startDate = data.invoice.service_start_date
      ? new Date(data.invoice.service_start_date).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })
      : "";
    const endDate = data.invoice.service_end_date
      ? new Date(data.invoice.service_end_date).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })
      : "";
    const tenurePart = startDate && endDate ? ` (${startDate} - ${endDate})` : "";
    const noteParts = [planName && `Plan: ${planName}`, tenurePart && `Tenure: ${tenurePart}`].filter(Boolean);
    const txnNote = noteParts.length > 0 ? noteParts.join(" | ") : `Invoice #${data.invoice.invoice_number}`;
    const params = `pa=${data.operator.upi_id}&pn=${encodeURIComponent(data.operator.company_name || "Merchant")}&tr=${data.invoice.invoice_number}&tn=${encodeURIComponent(txnNote)}&am=${data.invoice.final_amount}&cu=INR`;
    
    let link = `upi://pay?${params}`; // Default
    const isAndroid = /android/i.test(navigator.userAgent || "");

    if (appId === "gpay") {
      link = isAndroid 
        ? `intent://pay?${params}#Intent;scheme=upi;package=com.google.android.apps.nbu.paisa.user;end` 
        : `gpay://upi/pay?${params}`;
    } else if (appId === "phonepe") {
      link = isAndroid 
        ? `intent://pay?${params}#Intent;scheme=upi;package=com.phonepe.app;end` 
        : `phonepe://pay?${params}`;
    } else if (appId === "paytm") {
      link = isAndroid 
        ? `intent://pay?${params}#Intent;scheme=upi;package=net.one97.paytm;end` 
        : `paytmmp://pay?${params}`;
    } else if (appId === "bhim") {
      link = isAndroid 
        ? `intent://pay?${params}#Intent;scheme=upi;package=in.org.npci.upiapp;end` 
        : `bhim://pay?${params}`;
    }

    if (appId !== "other") {
      setShowUpiModal(false);
    }
    
    window.location.href = link;
  };

  // Loading state
  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <Toaster position="top-right" richColors closeButton />
        <div className="text-center">
          <Loader2 className="w-8 h-8 text-slate-700 animate-spin mx-auto mb-3" />
          <p className="text-slate-500 text-sm">Loading invoice...</p>
        </div>
      </div>
    );
  }

  // Error state
  if (error) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <Toaster position="top-right" richColors closeButton />
        <div className="text-center max-w-md bg-white border border-slate-200 rounded-xl p-8 shadow-sm">
          <div className="w-12 h-12 bg-red-50 border border-red-200 rounded-full flex items-center justify-center mx-auto mb-4">
            <AlertCircle className="w-6 h-6 text-red-600" />
          </div>
          <h2 className="text-lg font-heading font-semibold text-slate-900 mb-2">Invoice Not Found</h2>
          <p className="text-sm text-slate-500">{error}</p>
        </div>
      </div>
    );
  }

  const { invoice, operator, subscriber, plan, invoice_settings, payment } = data;
  const isUnpaid = invoice.status === "pending" || invoice.status === "overdue" || invoice.status === "partial";
  const acceptPaymentGateway = invoice_settings?.accept_payment_gateway !== false && payment?.enabled;
  const acceptUpi = invoice_settings?.accept_upi === true && operator?.upi_id;
  const showPayButton = isUnpaid && invoice.status !== "partial" && (acceptPaymentGateway || acceptUpi);
  const showGst = invoice_settings?.show_gst !== false;
  const visibleFields = invoice_settings?.visible_fields || {};
  const taxPercentage = plan?.tax_percentage || 0;
  const taxType = plan?.tax_type || "none";

  // Subtotal = sum of ALL line items' base_amount (includes Previous Pending)
  const lineItems = invoice.line_items || [];
  const lineItemsSubtotal = lineItems.reduce((s, item) => s + (item.base_amount || 0), 0);
  const subtotalAfterDiscount = lineItemsSubtotal - (invoice.discount || 0);

  const amountPaid = invoice.amount_paid || 0;
  const balanceDue = Math.max(0, invoice.final_amount - amountPaid);

  // Check if overdue
  const isOverdue = (invoice.status === "pending" || invoice.status === "overdue") && new Date(invoice.due_date) < new Date();

  return (
    <div className="min-h-screen bg-slate-50">
      <Toaster position="top-right" richColors closeButton />

      {/* Top Bar */}
      <div className="bg-white border-b border-slate-200 sticky top-0 z-10 print:hidden">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Receipt className="w-5 h-5 text-slate-700" />
            <span className="font-heading font-semibold text-slate-900 text-sm sm:text-base tabular-nums">Invoice #{invoice.invoice_number}</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleDownloadPdf}
              disabled={pdfLoading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 transition-colors disabled:opacity-50"
            >
              {pdfLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              <span className="hidden sm:inline">Download PDF</span>
            </button>
            {showPayButton && (
              <div className="flex gap-2">
                {acceptUpi && (
                  <button
                    onClick={() => setShowUpiModal(true)}
                    className="inline-flex items-center gap-1.5 px-4 py-1.5 text-sm font-semibold text-white bg-emerald-600 rounded-md hover:bg-emerald-700 transition-colors"
                  >
                    <Smartphone className="w-4 h-4" />
                    <span className="hidden sm:inline">Pay with UPI</span>
                    <span className="sm:hidden">UPI</span>
                  </button>
                )}
                {acceptPaymentGateway && (
                  <button
                    onClick={handlePayNow}
                    disabled={paying}
                    className="inline-flex items-center gap-1.5 px-4 py-1.5 text-sm font-semibold text-white bg-[#0a4d7a] rounded-md hover:bg-[#0d65a0] active:bg-[#073554] transition-colors disabled:opacity-50"
                  >
                    {paying ? <Loader2 className="w-4 h-4 animate-spin" /> : <CreditCard className="w-4 h-4" />}
                    <span className="hidden sm:inline">Pay Online</span>
                    <span className="sm:hidden">Pay</span>
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="max-w-4xl mx-auto px-4 sm:px-6 py-6 sm:py-10">
        {/* Invoice Card */}
        <div className="relative bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">

          {/* CANCELLED diagonal watermark overlay */}
          {invoice.status === "cancelled" && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-10 overflow-hidden">
              <span
                className="select-none font-black uppercase tracking-widest text-red-500 opacity-[0.12] rotate-[-35deg] whitespace-nowrap"
                style={{ fontSize: "clamp(3.5rem, 14vw, 7rem)" }}
              >
                CANCELLED
              </span>
            </div>
          )}

          {/* Header */}
          <div className="bg-[#0a4d7a] px-6 sm:px-8 py-6 sm:py-7 border-b border-[#073554]">
            <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  {visibleFields.show_logo !== false && operator.logo_url && (
                    <img
                      src={resolveMediaUrl(operator.logo_url)}
                      alt={`${invoice_settings?.company_name || operator.company_name} logo`}
                      className="h-10 w-auto rounded bg-white p-1"
                    />
                  )}
                  <div>
                    <h1 className="text-white text-2xl sm:text-3xl font-heading font-bold tracking-tight">INVOICE</h1>
                    <p className="text-[#e6f0f7] text-sm mt-0.5 font-mono">#{invoice.invoice_number}</p>
                  </div>
                </div>
              </div>
              <div className="text-left sm:text-right">
                <StatusBadge status={isOverdue ? "overdue" : invoice.status} />
                <p className="text-[#e6f0f7] text-xs mt-2 tabular-nums">
                  Issued: {formatDate(invoice.invoice_date || invoice.created_at)}
                </p>
              </div>
            </div>
          </div>

          {/* Party Details */}
          <div className="px-6 sm:px-8 py-6 grid grid-cols-1 sm:grid-cols-2 gap-6 border-b border-slate-100">
            {/* From (Operator) */}
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">From</p>
              <div className="space-y-1">
                <p className="font-semibold text-slate-900 text-lg flex items-center gap-2">
                  <Building2 className="w-4 h-4 text-slate-500 shrink-0" />
                  {invoice_settings?.company_name || operator.company_name}
                </p>
                {operator.phone && visibleFields.show_company_phone !== false && (
                  <p className="text-sm text-slate-500 flex items-center gap-2">
                    <Phone className="w-3.5 h-3.5 text-slate-400" />
                    {operator.phone}
                  </p>
                )}
                {operator.email && visibleFields.show_company_email !== false && (
                  <p className="text-sm text-slate-500 flex items-center gap-2">
                    <Mail className="w-3.5 h-3.5 text-slate-400" />
                    {operator.email}
                  </p>
                )}
                {operator.company_address && visibleFields.show_company_address !== false && (
                  <p className="text-sm text-slate-500 flex items-center gap-2">
                    <MapPin className="w-3.5 h-3.5 text-slate-400" />
                    {operator.company_address}
                  </p>
                )}
                {visibleFields.show_gst_number !== false && operator.gst_number && (
                  <p className="text-sm text-slate-600 font-medium mt-1">
                    GSTIN: {operator.gst_number}
                  </p>
                )}
              </div>
            </div>

            {/* To (Subscriber) */}
            {subscriber && (
              <div>
                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Bill To</p>
                <div className="space-y-1">
                  <p className="font-semibold text-slate-900 text-lg flex items-center gap-2">
                    <User className="w-4 h-4 text-slate-500 shrink-0" />
                    {subscriber.name}
                  </p>
                  {subscriber.phone && visibleFields.show_subscriber_phone !== false && (
                    <p className="text-sm text-slate-500 flex items-center gap-2">
                      <Phone className="w-3.5 h-3.5 text-slate-400" />
                      {subscriber.phone}
                    </p>
                  )}
                  {subscriber.email && visibleFields.show_subscriber_email !== false && (
                    <p className="text-sm text-slate-500 flex items-center gap-2">
                      <Mail className="w-3.5 h-3.5 text-slate-400" />
                      {subscriber.email}
                    </p>
                  )}
                  {subscriber.address && visibleFields.show_subscriber_address !== false && (
                    <p className="text-sm text-slate-500 flex items-center gap-2">
                      <MapPin className="w-3.5 h-3.5 text-slate-400" />
                      {subscriber.address}
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Invoice Details Row */}
          <div className="px-6 sm:px-8 py-4 bg-slate-50/50 border-b border-slate-100">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
              <div>
                <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">Invoice Date</p>
                <p className="text-sm font-medium text-slate-700 mt-0.5">{formatDate(invoice.invoice_date || invoice.created_at)}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">Due Date</p>
                <p className={`text-sm font-medium mt-0.5 ${isOverdue ? "text-red-600" : "text-slate-700"}`}>
                  {formatDate(invoice.due_date)}
                </p>
              </div>
              <div>
                <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">Customer ID</p>
                <p className="text-sm font-medium text-slate-700 mt-0.5 font-mono">{invoice.subscriber_id}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">Status</p>
                <p className="text-sm font-medium text-slate-700 mt-0.5 capitalize">{invoice.status}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">Items</p>
                <p className="text-sm font-medium text-slate-700 mt-0.5">
                  {(invoice.line_items?.length || 1)} {invoice.line_items?.length === 1 ? 'Plan' : 'Plans'}
                </p>
              </div>
            </div>
          </div>

          {/* Line Items Table */}
          <div className="px-4 sm:px-8 py-6 overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-200">
                  <th className="text-left pb-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Description</th>
                  <th className="text-right pb-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Amount</th>
                </tr>
              </thead>
              <tbody>
                {invoice.line_items && invoice.line_items.length > 0 ? (
                  invoice.line_items.map((item, idx) => {
                    const isPreviousPending = item.plan_name === "Previous Pending";
                    const isCustomItem = item.is_custom === true;
                    // Only hide dates/links for truly custom items (e.g. setup fees, equipment).
                    // Previous Pending items are also flagged is_custom but must still show
                    // their "Till <date>" and invoice links.
                    const hideCustomDetails = isCustomItem && !isPreviousPending;
                    return (
                      <tr key={idx} className="border-b border-slate-100 last:border-0">
                        <td className="py-4">
                          <p className={`font-medium ${isPreviousPending ? "text-amber-700" : "text-slate-800"}`}>
                            {item.plan_name}
                          </p>
                          {/* Hide service dates only for non-Previous-Pending custom items */}
                          {!hideCustomDetails && (
                            <p className="text-sm text-slate-500 mt-0.5">
                              {isPreviousPending
                                ? `Till ${formatDate(item.service_start_date)}`
                                : `${formatDate(item.service_start_date)} to ${formatDate(item.service_end_date)}`
                              }
                            </p>
                          )}
                          {/* Previous Pending: always show invoice links */}
                          {isPreviousPending && item.description && (
                            <p className="text-xs text-slate-400 mt-1 italic">
                              {item.description.split(",").map((num, i, arr) => {
                                const trimmed = num.trim();
                                return (
                                  <span key={i}>
                                    <a
                                      href={`/invoice/${trimmed}`}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="text-[#0a4d7a] hover:text-[#0d65a0] underline"
                                    >
                                      {trimmed}
                                    </a>
                                    {i < arr.length - 1 && ", "}
                                  </span>
                                );
                              })}
                            </p>
                          )}
                          {!isPreviousPending && (item.description || item.plan_description) && (
                            <p className="text-xs text-slate-400 mt-1 italic">{item.description || item.plan_description}</p>
                          )}
                        </td>
                        <td className="py-4 text-right font-medium text-slate-900 tabular-nums">
                          {formatCurrency(item.base_amount)}
                        </td>
                      </tr>
                    );
                  })
                ) : (
                  <tr className="border-b border-slate-100 last:border-0">
                    <td className="py-4">
                      <p className="font-medium text-slate-800">{invoice.plan_name}</p>
                      <p className="text-sm text-slate-500 mt-0.5">
                        {formatDate(invoice.service_start_date)} to {formatDate(invoice.service_end_date)}
                      </p>
                      {data?.plan?.description && (
                        <p className="text-xs text-slate-400 mt-1 italic">{data.plan.description}</p>
                      )}
                    </td>
                    <td className="py-4 text-right font-medium text-slate-900 tabular-nums">
                      {formatCurrency(invoice.base_amount)}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {/* Totals Section */}
          <div className="px-6 sm:px-8 pb-6">
            <div className="flex justify-end">
              <div className="w-full sm:w-80 tabular-nums">
                <div className="space-y-2 text-sm">
                  {/* Subtotal */}
                  <div className="flex justify-between text-slate-600">
                    <span>Subtotal</span>
                    <span>{formatCurrency(lineItemsSubtotal)}</span>
                  </div>

                  {/* Discount */}
                  {invoice.discount > 0 && (
                    <div className="flex justify-between text-emerald-600">
                      <span>Discount</span>
                      <span>- {formatCurrency(invoice.discount)}</span>
                    </div>
                  )}

                  {/* Subtotal after discount */}
                  {invoice.discount > 0 && (
                    <div className="flex justify-between text-slate-600 pt-1 border-t border-dashed border-slate-200">
                      <span>Net Amount</span>
                      <span>{formatCurrency(subtotalAfterDiscount)}</span>
                    </div>
                  )}

                  {/* Tax / GST */}
                  {showGst && invoice.tax_amount > 0 && (
                    <>
                      {taxType === "exclusive" ? (
                        <>
                          <div className="flex justify-between text-slate-600">
                            <span>
                              CGST @ {taxPercentage / 2}%
                            </span>
                            <span>{formatCurrency(invoice.tax_amount / 2)}</span>
                          </div>
                          <div className="flex justify-between text-slate-600">
                            <span>
                              SGST @ {taxPercentage / 2}%
                            </span>
                            <span>{formatCurrency(invoice.tax_amount / 2)}</span>
                          </div>
                        </>
                      ) : taxType === "inclusive" ? (
                        <div className="flex justify-between text-slate-500 italic">
                          <span>
                            Includes GST @ {taxPercentage}%
                          </span>
                          <span>{formatCurrency(invoice.tax_amount)}</span>
                        </div>
                      ) : (
                        <div className="flex justify-between text-slate-600">
                          <span>GST @ {taxPercentage}%</span>
                          <span>{formatCurrency(invoice.tax_amount)}</span>
                        </div>
                      )}
                    </>
                  )}

                  {/* Total */}
                  <div className="flex justify-between items-center pt-3 mt-2 border-t-2 border-slate-800">
                    <span className="text-base font-bold text-slate-800">Total Amount</span>
                    <span className="text-xl font-bold text-slate-800">{formatCurrency(invoice.final_amount)}</span>
                  </div>

                  {/* Partial payment summary — amount paid & balance due */}
                  {amountPaid > 0 && invoice.status === "partial" && (
                    <>
                      <div className="flex justify-between text-emerald-600 text-sm pt-1">
                        <span>Amount Paid</span>
                        <span className="font-medium">- {formatCurrency(amountPaid)}</span>
                      </div>
                      <div className="flex justify-between items-center pt-2 border-t-2 border-orange-400">
                        <span className="text-base font-bold text-orange-700">Balance Due</span>
                        <span className="text-xl font-bold text-orange-700">{formatCurrency(balanceDue)}</span>
                      </div>
                    </>
                  )}

                  {/* Amount in words - for Indian format */}
                  {invoice.final_amount > 0 && (
                    <div className="text-xs text-slate-400 text-right italic">
                      {taxType === "inclusive" && invoice.tax_amount > 0
                        ? "(Inclusive of GST)"
                        : taxType === "exclusive" && invoice.tax_amount > 0
                        ? "(Exclusive of GST added above)"
                        : ""}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Payment History — shown when payments_received is populated */}
          {invoice.payments_received && invoice.payments_received.length > 0 && (
            <div className="px-6 sm:px-8 py-5 bg-orange-50 border-t border-orange-200">
              <p className="text-xs font-semibold text-orange-400 uppercase tracking-wider mb-3">Payment History</p>
              <div className="space-y-2">
                {invoice.payments_received.map((rec, i) => {
                  const modeLabels = { cash: "Cash", own_upi: "UPI", bank_transfer: "Bank Transfer", cheque: "Cheque" };
                  return (
                    <div key={i} className="flex items-center justify-between text-sm bg-white rounded-lg px-4 py-2.5 border border-orange-100">
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-medium text-orange-500 bg-orange-100 rounded-full w-5 h-5 flex items-center justify-center">{i + 1}</span>
                        <span className="text-slate-600">{rec.date ? new Date(rec.date).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—"}</span>
                        <span className="text-slate-400 text-xs">{modeLabels[rec.mode] || rec.mode || "—"}</span>
                      </div>
                      <span className="font-semibold text-emerald-700">{formatCurrency(rec.amount)}</span>
                    </div>
                  );
                })}
              </div>
              {invoice.status === "partial" && balanceDue > 0 && (
                <div className="flex justify-between items-center mt-3 pt-3 border-t border-orange-200 text-sm font-semibold">
                  <span className="text-orange-700">Balance Due</span>
                  <span className="text-orange-700 text-base">{formatCurrency(balanceDue)}</span>
                </div>
              )}
            </div>
          )}

          {/* Bank Details (if available) */}
          {visibleFields.show_bank_details !== false && (operator.bank_account_name || operator.bank_account_number) && (
            <div className="px-6 sm:px-8 py-5 bg-slate-50 border-t border-slate-200">
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Bank Details for Payment</p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
                {operator.bank_name && (
                  <div>
                    <p className="text-slate-400 text-xs">Bank</p>
                    <p className="text-slate-700 font-medium">{operator.bank_name}</p>
                  </div>
                )}
                {operator.bank_account_name && (
                  <div>
                    <p className="text-slate-400 text-xs">Account Name</p>
                    <p className="text-slate-700 font-medium">{operator.bank_account_name}</p>
                  </div>
                )}
                {operator.bank_account_number && (
                  <div>
                    <p className="text-slate-400 text-xs">Account No.</p>
                    <p className="text-slate-700 font-medium">{operator.bank_account_number}</p>
                  </div>
                )}
                {operator.bank_ifsc && (
                  <div>
                    <p className="text-slate-400 text-xs">IFSC</p>
                    <p className="text-slate-700 font-medium">{operator.bank_ifsc}</p>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Footer / Terms */}
          <div className="px-6 sm:px-8 py-5 border-t border-slate-200">
            {invoice_settings?.terms_conditions && (
              <div className="mb-3">
                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1">Terms & Conditions</p>
                <p className="text-xs text-slate-500 whitespace-pre-line">{invoice_settings.terms_conditions}</p>
              </div>
            )}
            {invoice_settings?.invoice_footer && (
              <p className="text-xs text-slate-400 text-center">{invoice_settings.invoice_footer}</p>
            )}
            {!invoice_settings?.invoice_footer && (
              <p className="text-xs text-slate-400 text-center">
                This is a computer-generated invoice and does not require a signature. Payment status: {invoice.status}.
              </p>
            )}
          </div>
        </div>

        {/* Pay Now CTA (Large, sticky at bottom on mobile) */}
        {showPayButton && (
          <div className="mt-6 sm:hidden fixed bottom-0 left-0 right-0 bg-white border-t border-slate-200 p-3 z-20 print:hidden flex gap-2">
            {acceptUpi && (
              <button
                onClick={() => setShowUpiModal(true)}
                className="flex-1 flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold py-3 rounded-lg transition-colors"
              >
                <Smartphone className="w-5 h-5" />
                Pay with UPI
              </button>
            )}
            {acceptPaymentGateway && (
              <button
                onClick={handlePayNow}
                disabled={paying}
                className="flex-1 flex items-center justify-center gap-2 bg-[#0a4d7a] hover:bg-[#0d65a0] active:bg-[#073554] text-white font-semibold py-3 rounded-lg transition-colors disabled:opacity-50"
              >
                {paying ? <Loader2 className="w-5 h-5 animate-spin" /> : <CreditCard className="w-5 h-5" />}
                Pay Online
              </button>
            )}
          </div>
        )}

        {/* UPI App Selection Modal */}
        {showUpiModal && (
          <div className="fixed inset-0 bg-slate-900/50 z-50 flex items-end sm:items-center justify-center p-4 print:hidden">
            <div className="bg-white w-full max-w-sm rounded-xl border border-slate-200 shadow-md overflow-hidden animate-in fade-in zoom-in-95 duration-200">
              <div className="flex justify-between items-center p-5 border-b border-slate-100">
                <h3 className="font-heading font-semibold text-lg text-slate-900">Select UPI App</h3>
                <button onClick={() => setShowUpiModal(false)} aria-label="Close UPI app selector" className="text-slate-400 hover:text-slate-600 transition-colors p-1 rounded-md hover:bg-slate-100">
                  <XCircle className="w-5 h-5" />
                </button>
              </div>
              <div className="p-4 sm:p-5 grid grid-cols-2 gap-3">
                <button onClick={() => handlePayViaUpi("gpay")} className="flex flex-col items-center justify-center p-4 border border-slate-200 rounded-lg hover:bg-slate-50 hover:border-slate-300 transition-colors bg-white group">
                  <div className="w-11 h-11 rounded-full bg-blue-50 group-hover:bg-blue-100 flex items-center justify-center mb-2.5 transition-colors">
                    <span className="text-lg font-bold text-blue-600">G</span>
                  </div>
                  <span className="text-sm font-medium text-slate-700">Google Pay</span>
                </button>
                <button onClick={() => handlePayViaUpi("phonepe")} className="flex flex-col items-center justify-center p-4 border border-slate-200 rounded-lg hover:bg-slate-50 hover:border-slate-300 transition-colors bg-white group">
                  <div className="w-11 h-11 rounded-full bg-slate-100 group-hover:bg-slate-200 flex items-center justify-center mb-2.5 transition-colors">
                    <span className="text-lg font-bold text-slate-800">Ph</span>
                  </div>
                  <span className="text-sm font-medium text-slate-700">PhonePe</span>
                </button>
                <button onClick={() => handlePayViaUpi("paytm")} className="flex flex-col items-center justify-center p-4 border border-slate-200 rounded-lg hover:bg-slate-50 hover:border-slate-300 transition-colors bg-white group">
                  <div className="w-11 h-11 rounded-full bg-sky-50 group-hover:bg-sky-100 flex items-center justify-center mb-2.5 transition-colors">
                    <span className="text-lg font-bold text-sky-600">Pt</span>
                  </div>
                  <span className="text-sm font-medium text-slate-700">Paytm</span>
                </button>
                <button onClick={() => handlePayViaUpi("bhim")} className="flex flex-col items-center justify-center p-4 border border-slate-200 rounded-lg hover:bg-slate-50 hover:border-slate-300 transition-colors bg-white group">
                  <div className="w-11 h-11 rounded-full bg-amber-50 group-hover:bg-amber-100 flex items-center justify-center mb-2.5 transition-colors">
                    <span className="text-lg font-bold text-amber-600">B</span>
                  </div>
                  <span className="text-sm font-medium text-slate-700">BHIM</span>
                </button>
                <button onClick={() => handlePayViaUpi("other")} className="col-span-2 flex items-center justify-center gap-2 p-3 border border-slate-200 rounded-lg hover:bg-slate-50 hover:border-slate-300 transition-colors text-slate-700 bg-white mt-0.5">
                  <Smartphone className="w-4 h-4 text-slate-500" />
                  <span className="text-sm font-medium">Other UPI Apps</span>
                </button>
              </div>
              <div className="bg-slate-50 px-5 py-3 border-t border-slate-100 text-center">
                <p className="text-xs text-slate-500">Select an app installed on this device.</p>
              </div>
            </div>
          </div>
        )}

        {/* Cancelled Notice */}
        {invoice.status === "cancelled" && (
          <div className="mt-8 bg-slate-50 border border-slate-200 rounded-2xl p-6 sm:p-8 text-center shadow-sm">
            <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-red-100 mb-4">
              <XCircle className="w-8 h-8 text-red-500" />
            </div>
            <h3 className="text-2xl font-bold text-slate-800 mb-2">Invoice Cancelled</h3>
            <p className="text-slate-500 font-medium">
              This invoice has been cancelled and is no longer valid for payment.
            </p>
            <p className="text-slate-400 text-sm mt-2">
              Please contact the service provider for more information.
            </p>
          </div>
        )}

        {/* Paid Confirmation */}
        {invoice.status === "paid" && (
          <div className="mt-8 bg-emerald-50 border border-emerald-200 rounded-2xl p-6 sm:p-8 text-center shadow-sm">
            <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-emerald-100 mb-4">
              <CheckCircle2 className="w-8 h-8 text-emerald-600" />
            </div>
            <h3 className="text-2xl font-bold text-emerald-800 mb-2">Payment Received</h3>
            <p className="text-emerald-600 font-medium mb-6">
              Thank you! This invoice has been successfully paid.
            </p>
            {(invoice.payment_id || invoice.paid_at) && (
              <div className="max-w-md mx-auto bg-white rounded-xl shadow-sm border border-emerald-100 overflow-hidden text-left">
                <div className="px-6 py-3 bg-emerald-600 text-white text-sm font-semibold tracking-wider uppercase">
                  Payment Details
                </div>
                <div className="p-6 space-y-4">
                  {invoice.payment_id && (
                    <div>
                      <p className="text-xs text-slate-500 uppercase tracking-wider font-semibold mb-1">Transaction Ref</p>
                      <p className="font-mono text-slate-800 bg-slate-50 px-3 py-2 rounded-md text-sm border">{invoice.payment_id}</p>
                    </div>
                  )}
                  {invoice.payment_mode && (
                    <div>
                      <p className="text-xs text-slate-500 uppercase tracking-wider font-semibold mb-1">Payment Mode</p>
                      <p className="text-slate-800 font-medium capitalize">{invoice.payment_mode.replace(/_/g, ' ')}</p>
                    </div>
                  )}
                  {invoice.paid_at && (
                    <div>
                      <p className="text-xs text-slate-500 uppercase tracking-wider font-semibold mb-1">Date Paid</p>
                      <p className="text-slate-800 font-medium">{formatDate(invoice.paid_at)}</p>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Footer */}
        <div className={`text-center mt-8 ${showPayButton ? "pb-24 sm:pb-4" : "pb-8 sm:pb-4"}`}>
          <p className="text-xs text-slate-400">
            Powered by <span className="font-medium text-slate-500">E-Bill — Billing solution for cable operators and ISPs</span>
          </p>
        </div>
      </div>
    </div>
  );
}
