import { useState, useEffect, useMemo } from "react";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { toast } from "sonner";
import { renderWhatsAppWebMessage, buildWhatsAppWebUrl } from "../../lib/whatsappWeb";
import {
  DEFAULT_PAGE_SIZE,
  sortItemsByField,
} from "../../components/ListControls";
import { format } from "date-fns";
import { formatDate } from "../../utils/dateFormat";
import { hasPermission } from "../../utils/permissions";
import { Plus, Search, Bell } from "lucide-react";
import { SearchableSubscriberSelect, formatSubscriberName } from "../../components/operator/invoices/SearchableSubscriberSelect";
import { InvoiceTable } from "../../components/operator/invoices/InvoiceTable";
import { InvoiceFormDialog } from "../../components/operator/invoices/InvoiceFormDialog";
import { RemindAllDialog } from "../../components/operator/invoices/RemindAllDialog";
import { InvoiceActionDialogs } from "../../components/operator/invoices/InvoiceActionDialogs";


const PAYMENT_MODE_OPTIONS = [
  { value: "cash", label: "Cash" },
  { value: "own_upi", label: "Own UPI" },
  { value: "bank_transfer", label: "Bank Transfer" },
  { value: "cheque", label: "Cheque" },
];

const OperatorInvoices = () => {
  const { authAxios, features, user } = useAuth();
  const canManageInvoices = hasPermission(user, "manage_invoices");
  const canViewSubscribers = hasPermission(user, "view_subscribers");
  const canViewPlans = hasPermission(user, "view_plans");
  const [invoices, setInvoices] = useState([]);
  const [subscribers, setSubscribers] = useState([]);
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [currentPage, setCurrentPage] = useState(1);
  const [sortConfig, setSortConfig] = useState(null);
  const PAGE_SIZE = DEFAULT_PAGE_SIZE;
  const [showDialog, setShowDialog] = useState(false);
  const [editingInvoice, setEditingInvoice] = useState(null);
  const [savingInvoice, setSavingInvoice] = useState(false);
  const [showPaymentLinkDialog, setShowPaymentLinkDialog] = useState(false);
  const [paymentLinkData, setPaymentLinkData] = useState(null);
  const [generatingLink, setGeneratingLink] = useState(false);
  const [showPaymentConfirmDialog, setShowPaymentConfirmDialog] = useState(false);
  const [paymentTargetInvoice, setPaymentTargetInvoice] = useState(null);
  const [cancelTargetInvoice, setCancelTargetInvoice] = useState(null);
  const [cancellingInvoice, setCancellingInvoice] = useState(false);
  const [planSyncConfirmState, setPlanSyncConfirmState] = useState(null);
  const [paymentForm, setPaymentForm] = useState({
    payment_mode: "cash",
    payment_date: new Date(),
    amount_paid: "",
    update_plan_dates: false,
  });
  const [showRemindAllDialog, setShowRemindAllDialog] = useState(false);
  const [remindAllPreview, setRemindAllPreview] = useState(null);
  const [remindAllPreviewLoading, setRemindAllPreviewLoading] = useState(false);
  const [remindAllSending, setRemindAllSending] = useState(false);
  const [remindAllStatuses, setRemindAllStatuses] = useState({
    pending: true,
    partial: true,
    overdue: true,
  });
  const [dashboardStats, setDashboardStats] = useState(null);
  const [sendingWebJS, setSendingWebJS] = useState(null); // invoice id being sent via WebJS
  const [invoiceSettings, setInvoiceSettings] = useState(null);
  const [gatewayConfigured, setGatewayConfigured] = useState(false);
  const [gatewayOptions, setGatewayOptions] = useState([]);
  const [linkGatewayInvoiceId, setLinkGatewayInvoiceId] = useState(null);
  const [selectedLinkGateway, setSelectedLinkGateway] = useState("");
  const [waWebTemplates, setWaWebTemplates] = useState(null);
  const [formData, setFormData] = useState({
    subscriber_id: "",
    line_items: [{
      plan_id: "",
      selected_validity: "",
      item_type: "plan", // "plan" or "custom"
      description: "",
      base_amount: 0,
      discount: 0,
      service_start_date: new Date(),
      service_end_date: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000)
    }],
    due_date: new Date(Date.now() + 5 * 24 * 60 * 60 * 1000),
    invoice_date: new Date(),
  });

  useEffect(() => {
    fetchInvoices();
    if (canManageInvoices || canViewSubscribers) fetchSubscribers();
    if (canManageInvoices || canViewPlans) fetchPlans();
    fetchDashboard();
    fetchInvoiceSettings();
  }, []);

  const fetchInvoiceSettings = async () => {
    try {
      const [settingsRes, gatewayRes, waWebTplRes] = await Promise.all([
        authAxios.get("/operator/invoice-settings").catch(() => ({ data: {} })),
        authAxios.get("/operator/payment-gateway").catch(() => ({ data: { configured: false } })),
        authAxios.get("/operator/whatsapp-web-templates").catch(() => ({ data: {} })),
      ]);
      setInvoiceSettings(settingsRes.data);
      const gwList = Array.isArray(gatewayRes.data?.gateways) ? gatewayRes.data.gateways : [];
      setGatewayOptions(gwList);
      setGatewayConfigured(
        gatewayRes.data?.configured === true || gatewayRes.data?.is_active === true || gwList.length > 0
      );
      setWaWebTemplates(waWebTplRes.data || {});
    } catch (err) {
      console.warn("Non-critical settings load failed:", err);
      // non-critical, ignore
    }
  };

  const fetchDashboard = async () => {
    try {
      const response = await authAxios.get("/operator/dashboard");
      setDashboardStats(response.data);
    } catch (error) {
      console.error("Failed to load dashboard");
    }
  };

  const fetchInvoices = async () => {
    try {
      const response = await authAxios.get("/operator/invoices");
      setInvoices(response.data);
    } catch (error) {
      toast.error("Failed to load invoices");
    } finally {
      setLoading(false);
    }
  };

  const fetchSubscribers = async () => {
    try {
      const response = await authAxios.get("/operator/subscribers");
      setSubscribers(response.data);
    } catch (error) {
      console.error("Failed to load subscribers");
    }
  };

  const fetchPlans = async () => {
    try {
      const response = await authAxios.get("/operator/plans");
      const sorted = [...response.data].sort((a, b) =>
        a.name.localeCompare(b.name, undefined, { sensitivity: "base" })
      );
      setPlans(sorted);
    } catch (error) {
      console.error("Failed to load plans");
    }
  };

  const submitInvoicePayload = async (payload) => {
    setSavingInvoice(true);
    try {
      if (editingInvoice) {
        await authAxios.put(`/operator/invoices/${editingInvoice.id}`, payload);
        toast.success("Invoice updated successfully");
      } else {
        await authAxios.post("/operator/invoices", payload);
        toast.success("Invoice created successfully");
      }
      setPlanSyncConfirmState(null);
      setShowDialog(false);
      resetForm();
      fetchInvoices();
    } catch (error) {
      toast.error(error.response?.data?.detail || `Failed to ${editingInvoice ? "update" : "create"} invoice`);
    } finally {
      setSavingInvoice(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    // Validation
    if (!formData.subscriber_id) { toast.error("Please select a subscriber"); return; }
    if (formData.line_items.length === 0) { toast.error("Please add at least one line item"); return; }
    
    for (const item of formData.line_items) {
      if (item.item_type === "custom") {
        if (!item.description?.trim()) { toast.error("Please enter a description for custom items"); return; }
      } else {
        if (!item.plan_id) { toast.error("Please select a plan for all items"); return; }
      }
      if (item.base_amount <= 0) { toast.error("Base amount must be greater than 0"); return; }
      if (item.discount < 0) { toast.error("Discount cannot be negative"); return; }
      if (item.discount > item.base_amount) { toast.error("Discount cannot exceed base amount"); return; }
      if (!item.service_start_date) { toast.error("Please select a service start date"); return; }
      if (!item.service_end_date) { toast.error("Please select a service end date"); return; }
      if (item.service_end_date <= item.service_start_date) {
        toast.error("Service end date must be after start date"); return;
      }
    }
    
    if (!formData.due_date) { toast.error("Please select a due date"); return; }

    const payload = {
      subscriber_id: formData.subscriber_id,
      due_date: formData.due_date.toISOString(),
      invoice_date: formData.invoice_date ? formData.invoice_date.toISOString() : new Date().toISOString(),
      line_items: formData.line_items.map(item => ({
        plan_id: item.item_type === "custom" ? null : item.plan_id,
        selected_validity: item.item_type === "custom" ? null : (item.selected_validity || null),
        is_custom: item.item_type === "custom",
        description: item.item_type === "custom" ? item.description : null,
        base_amount: item.base_amount,
        discount: item.discount,
        service_start_date: item.service_start_date.toISOString(),
        service_end_date: item.service_end_date.toISOString()
      })),
      sync_subscriber_plan: true,
    };

    const normalizePlanKeys = (items) =>
      items
        .map((it) => `${it.plan_id || ""}:${it.selected_validity || ""}`)
        .filter((k) => !k.startsWith(":"))
        .sort()
        .join("|");

    const invoicePlanItems = formData.line_items
      .filter((it) => it.item_type !== "custom" && it.plan_id)
      .map((it) => {
        const p = plans.find((pl) => pl.id === it.plan_id);
        return {
          plan_id: it.plan_id,
          plan_name: p?.name || it.plan_name || "Plan",
          selected_validity: it.selected_validity || p?.validity || "",
        };
      });

    if (invoicePlanItems.length > 0) {
      let targetSub = subscribers.find((s) => s.id === formData.subscriber_id);
      if (!targetSub) {
        try {
          const subRes = await authAxios.get(`/operator/subscribers/${formData.subscriber_id}`);
          targetSub = subRes.data;
        } catch {
          targetSub = null;
        }
      }
      const subBasePlans = (targetSub?.plans || []).filter((p) => p.status !== "inactive" && p.plan_id);
      const origInvPlans = editingInvoice
        ? (editingInvoice.line_items || []).filter((li) => !li.is_custom && li.plan_id)
        : [];

      const invKey = normalizePlanKeys(invoicePlanItems);
      const subKey = normalizePlanKeys(subBasePlans);
      const origKey = normalizePlanKeys(origInvPlans);

      const changedFromOrigInvoice = Boolean(editingInvoice) && invKey !== origKey;
      const differsFromSubBase = subBasePlans.length > 0 && invKey !== subKey;

      if (changedFromOrigInvoice || differsFromSubBase) {
        setPlanSyncConfirmState({
          payload,
          subscriberName: targetSub?.name || editingInvoice?.subscriber_name || "Subscriber",
          currentBasePlans: subBasePlans,
          newInvoicePlans: invoicePlanItems,
        });
        return;
      }
    }

    await submitInvoicePayload(payload);
  };

  const handleOpenRemindAll = async () => {
    setShowRemindAllDialog(true);
    setRemindAllPreview(null);
    setRemindAllStatuses({ pending: true, partial: true, overdue: true });
    setRemindAllPreviewLoading(true);
    try {
      const res = await authAxios.get("/operator/invoices/remind-all/preview");
      setRemindAllPreview(res.data);
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to calculate reminder cost and wallet balance");
      setShowRemindAllDialog(false);
    } finally {
      setRemindAllPreviewLoading(false);
    }
  };

  const selectedRemindAllStatuses = ["pending", "partial", "overdue"].filter(
    (s) => remindAllStatuses[s]
  );

  const remindAllSummary = useMemo(() => {
    if (!remindAllPreview) return null;
    const perMsg = Number(remindAllPreview.per_message_cost ?? 0.5);
    const walletBal = Number(remindAllPreview.wallet_balance ?? 0);
    const counts = remindAllPreview.status_counts || {};
    const skippedMap = remindAllPreview.skipped_by_status || {};
    const selectedCount = selectedRemindAllStatuses.reduce(
      (sum, st) => sum + Number(counts[st] || 0),
      0
    );
    const selectedSkipped = selectedRemindAllStatuses.reduce(
      (sum, st) => sum + Number(skippedMap[st] || 0),
      0
    );
    const totalCost = Number((selectedCount * perMsg).toFixed(2));
    const balanceAfter = Number((walletBal - totalCost).toFixed(2));
    return {
      selectedCount,
      selectedSkipped,
      perMsg,
      totalCost,
      walletBal,
      balanceAfter,
      sufficientBalance: walletBal >= totalCost,
    };
  }, [remindAllPreview, remindAllStatuses]);

  const handleConfirmRemindAll = async () => {
    if (selectedRemindAllStatuses.length === 0) {
      toast.error("Please select at least one invoice status.");
      return;
    }
    setRemindAllSending(true);
    try {
      const res = await authAxios.post("/operator/invoices/remind-all", {
        statuses: selectedRemindAllStatuses,
      });
      toast.success(
        res.data?.message ||
          "WhatsApp payment reminders queued in the background. Wallet will be deducted per message sent."
      );
      setShowRemindAllDialog(false);
      setRemindAllPreview(null);
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to start Remind All");
    } finally {
      setRemindAllSending(false);
    }
  };

  const addLineItem = () => {
    setFormData(prev => ({
      ...prev,
      line_items: [...prev.line_items, {
        plan_id: "",
        item_type: "plan",
        description: "",
        base_amount: 0,
        discount: 0,
        service_start_date: new Date(),
        service_end_date: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000)
      }]
    }));
  };

  const removeLineItem = (index) => {
    setFormData(prev => ({
      ...prev,
      line_items: prev.line_items.filter((_, i) => i !== index)
    }));
  };

  // Validity helpers for tenure-based pricing
  const VALIDITY_MONTHS_INV = { monthly: 1, quarterly: 3, half_yearly: 6, yearly: 12 };
  const VALIDITY_OPTIONS_INV = [
    { value: "monthly", label: "Monthly" },
    { value: "quarterly", label: "Quarterly" },
    { value: "half_yearly", label: "Half-Yearly" },
    { value: "yearly", label: "Yearly" },
  ];
  const priceForTenureInv = (basePrice, baseValidity, targetValidity) => {
    const bm = VALIDITY_MONTHS_INV[baseValidity] || 1;
    const tm = VALIDITY_MONTHS_INV[targetValidity] || bm;
    return Math.round((basePrice / bm * tm) * 100) / 100;
  };
  const serviceEndForTenure = (startDate, validity) => {
    const src = new Date(startDate);
    const months = VALIDITY_MONTHS_INV[validity] || 1;
    const origDay = src.getDate();
    const targetYear = src.getFullYear();
    const targetMonth = src.getMonth() + months;
    const lastDayInTargetMonth = new Date(targetYear, targetMonth + 1, 0).getDate();
    const d = new Date(targetYear, targetMonth, Math.min(origDay, lastDayInTargetMonth));
    d.setDate(d.getDate() - 1);
    return d;
  };

  const updateLineItem = (index, field, value) => {
    const updatedItems = [...formData.line_items];
    updatedItems[index] = { ...updatedItems[index], [field]: value };

    // Auto-fill price + tenure when plan selected
    if (field === "plan_id") {
      const plan = plans.find(p => p.id === value);
      if (plan) {
        updatedItems[index].base_amount = plan.price;
        updatedItems[index].selected_validity = plan.validity;
        updatedItems[index].service_end_date = serviceEndForTenure(
          updatedItems[index].service_start_date || new Date(), plan.validity
        );
      }
    }

    // Recalc price + service_end when tenure changes
    if (field === "selected_validity") {
      const plan = plans.find(p => p.id === updatedItems[index].plan_id);
      if (plan) {
        updatedItems[index].base_amount = priceForTenureInv(plan.price, plan.validity, value);
        updatedItems[index].service_end_date = serviceEndForTenure(
          updatedItems[index].service_start_date || new Date(), value
        );
      }
    }

    // Recalc service_end when service_start_date changes
    if (field === "service_start_date" && value) {
      const plan = plans.find(p => p.id === updatedItems[index].plan_id);
      const tenure = updatedItems[index].selected_validity || plan?.validity;
      if (tenure) {
        updatedItems[index].service_end_date = serviceEndForTenure(value, tenure);
      }
    }

    // When switching item type, reset plan_id or description
    if (field === "item_type") {
      if (value === "custom") {
        updatedItems[index].plan_id = "";
        updatedItems[index].selected_validity = "";
      } else {
        updatedItems[index].description = "";
      }
    }

    setFormData(prev => ({ ...prev, line_items: updatedItems }));
  };

  const resetForm = () => {
    setEditingInvoice(null);
    setFormData({
      subscriber_id: "",
      line_items: [{
        plan_id: "",
        selected_validity: "",
        item_type: "plan",
        description: "",
        base_amount: 0,
        discount: 0,
        service_start_date: new Date(),
        service_end_date: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000)
      }],
      due_date: new Date(Date.now() + 5 * 24 * 60 * 60 * 1000),
      invoice_date: new Date(),
    });
  };

  const toLocalDate = (val, fallback = null) => {
    if (!val) return fallback;
    if (val instanceof Date) return Number.isNaN(val.getTime()) ? fallback : val;
    const s = String(val).trim();
    const ymdMatch = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (ymdMatch) {
      return new Date(Number(ymdMatch[1]), Number(ymdMatch[2]) - 1, Number(ymdMatch[3]));
    }
    const parsed = new Date(s);
    return Number.isNaN(parsed.getTime()) ? fallback : parsed;
  };

  const inferValidityFromDates = (startVal, endVal) => {
    const start = toLocalDate(startVal);
    const end = toLocalDate(endVal);
    if (!start || !end) return "";
    const days = Math.round((end - start) / (1000 * 60 * 60 * 24));
    if (days <= 0) return "";
    if (days <= 45) return "monthly";
    if (days <= 120) return "quarterly";
    if (days <= 220) return "half_yearly";
    return "yearly";
  };

  const handleEditInvoice = (invoice) => {
    setEditingInvoice(invoice);
    const invDate = toLocalDate(invoice.invoice_date || invoice.created_at, new Date());
    const dueDate = toLocalDate(invoice.due_date, new Date(Date.now() + 5 * 24 * 60 * 60 * 1000));
    const rawItems = invoice.line_items && invoice.line_items.length > 0
      ? invoice.line_items
      : [{
          plan_id: invoice.plan_id || "",
          plan_name: invoice.plan_name || "",
          is_custom: !invoice.plan_id,
          description: invoice.plan_name || "",
          base_amount: invoice.base_amount ?? 0,
          discount: invoice.discount ?? 0,
          service_start_date: invDate,
          service_end_date: dueDate,
        }];

    setFormData({
      subscriber_id: invoice.subscriber_id || "",
      line_items: rawItems.map((item) => {
        const isCustom = Boolean(item.is_custom || !item.plan_id);
        const startD = toLocalDate(item.service_start_date, invDate);
        const endD = toLocalDate(item.service_end_date, new Date(startD.getTime() + 30 * 24 * 60 * 60 * 1000));
        const inferredValidity = !isCustom
          ? (item.selected_validity || inferValidityFromDates(startD, endD) || plans.find(p => p.id === item.plan_id)?.validity || "")
          : "";
        return {
          plan_id: isCustom ? "" : (item.plan_id || ""),
          plan_name: item.plan_name || "",
          selected_validity: inferredValidity,
          item_type: isCustom ? "custom" : "plan",
          description: isCustom ? (item.description || item.plan_name || "") : "",
          base_amount: Number(item.base_amount ?? 0),
          discount: Number(item.discount ?? 0),
          service_start_date: startD,
          service_end_date: endD,
        };
      }),
      due_date: dueDate,
      invoice_date: invDate,
    });
    setShowDialog(true);
  };

  const handleStatusUpdate = async (invoiceId, status, extra = {}) => {
    try {
      await authAxios.put(`/operator/invoices/${invoiceId}/status`, { status, ...extra });
      toast.success(status === "cancelled" ? "Invoice cancelled and changes reverted" : `Invoice marked as ${status}`);
      fetchInvoices();
      fetchDashboard();
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to update status");
    }
  };

  const confirmCancelInvoice = async () => {
    if (!cancelTargetInvoice) return;
    setCancellingInvoice(true);
    try {
      await authAxios.put(`/operator/invoices/${cancelTargetInvoice.id}/status`, { status: "cancelled" });
      toast.success(
        cancelTargetInvoice.status === "paid" || cancelTargetInvoice.status === "partial"
          ? "Invoice cancelled and payment/plan changes reverted"
          : "Invoice cancelled and plan changes reverted"
      );
      setCancelTargetInvoice(null);
      fetchInvoices();
      fetchDashboard();
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to cancel invoice");
    } finally {
      setCancellingInvoice(false);
    }
  };

  const openPaymentConfirmDialog = (invoice) => {
    setPaymentTargetInvoice(invoice);
    const remaining = invoice.final_amount - (invoice.amount_paid || 0);
    setPaymentForm({
      payment_mode: "cash",
      payment_date: new Date(),
      amount_paid: remaining.toFixed(2),
      update_plan_dates: false,
    });
    setShowPaymentConfirmDialog(true);
  };

  const submitPaymentConfirmation = async () => {
    if (!paymentTargetInvoice) return;
    const fullAmount = paymentTargetInvoice.final_amount - (paymentTargetInvoice.amount_paid || 0);
    const enteredAmount = parseFloat(paymentForm.amount_paid);
    const partialAllowed = invoiceSettings?.allow_partial_payments !== false;
    const isPartial = partialAllowed && enteredAmount < fullAmount - 0.001;
    const statusToSet = isPartial ? "partial" : "paid";
    const payDate = paymentForm.payment_date || new Date();
    await handleStatusUpdate(paymentTargetInvoice.id, statusToSet, {
      payment_mode: paymentForm.payment_mode,
      payment_date: payDate.toISOString(),
      amount_paid: enteredAmount,
      update_plan_dates:
        statusToSet === "paid" && paymentTargetInvoice.status === "overdue"
          ? Boolean(paymentForm.update_plan_dates)
          : false,
    });
    setShowPaymentConfirmDialog(false);
    setPaymentTargetInvoice(null);
  };

  const handleGeneratePaymentLink = async (invoiceId, explicitGatewayType = null) => {
    if (!explicitGatewayType && gatewayOptions.length > 1) {
      const defaultGw =
        invoiceSettings?.preferred_payment_gateway ||
        gatewayOptions[0]?.gateway_type ||
        "";
      setSelectedLinkGateway(defaultGw);
      setLinkGatewayInvoiceId(invoiceId);
      return;
    }
    setGeneratingLink(true);
    try {
      const qs = explicitGatewayType ? `?gateway_type=${encodeURIComponent(explicitGatewayType)}` : "";
      const response = await authAxios.post(`/operator/invoices/${invoiceId}/payment-link${qs}`);
      setLinkGatewayInvoiceId(null);
      setPaymentLinkData(response.data);
      setShowPaymentLinkDialog(true);
      fetchInvoices();
      toast.success("Payment link generated!");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to generate payment link");
    } finally {
      setGeneratingLink(false);
    }
  };

  const handleDownloadPDF = async (invoiceId, invoiceNumber) => {
    try {
      const inv = invoices.find(i => i.id === invoiceId);
      if (!inv) return;
      window.open(`/invoice/${inv.invoice_number}?print=true`, "_blank");
    } catch (error) {
      toast.error("Failed to open invoice");
    }
  };

  const handleSendNotification = async (invoiceId, type = "invoice") => {
    try {
      const res = await authAxios.post("/operator/send-notification", {
        invoice_id: invoiceId,
        notification_type: type
      });
      const { message_id, recipient_wa_id, wallet_balance } = res.data || {};
      const detail = recipient_wa_id
        ? `Sent to +${recipient_wa_id}${message_id ? ` (ID: ${message_id.slice(-8)})` : ""}`
        : "WhatsApp message sent!";
      
      // Show wallet balance in success message
      const balanceMsg = wallet_balance !== undefined ? ` | Wallet: ₹${wallet_balance.toFixed(2)}` : "";
      toast.success(detail + balanceMsg, { duration: 6000 });
      
      // Refresh dashboard to update wallet balance
      fetchDashboard();
    } catch (error) {
      // Handle insufficient balance error (402)
      if (error.response?.status === 402) {
        toast.error(
          error.response?.data?.detail || "Insufficient wallet balance. Please top up to send WhatsApp messages.",
          { duration: 8000 }
        );
      } else {
        toast.error(error.response?.data?.detail || "Failed to send notification");
      }
    }
  };

  const handleSendWhatsAppWeb = (invoice) => {
    const subscriber = subscribers.find(s => s.id === invoice.subscriber_id);
    if (!subscriber || !subscriber.whatsapp_number) {
      toast.error("Subscriber WhatsApp number not found");
      return;
    }

    const companyName = invoiceSettings?.company_name || "Your Service Provider";
    const publicInvoiceUrl = `${window.location.origin}/invoice/${invoice.invoice_number}`;
    const formattedDueDate = invoice.due_date ? formatDate(invoice.due_date) : "N/A";

    const msg = renderWhatsAppWebMessage({
      templates: waWebTemplates || {},
      invoice,
      subscriber,
      companyName,
      publicInvoiceUrl,
      formattedDueDate,
    });

    const url = buildWhatsAppWebUrl(subscriber.whatsapp_number, msg);
    window.open(url, "_blank");
    toast.success("WhatsApp Web opened");
  };

  const handleSendViaWebJS = async (invoice) => {
    setSendingWebJS(invoice.id);
    try {
      const res = await authAxios.post(`/operator/whatsapp-webjs/send-invoice/${invoice.id}`);
      if (res.data.success) {
        toast.success("Invoice sent via WhatsApp successfully!");
      }
    } catch (error) {
      const errorMsg = error.response?.data?.detail || "Failed to send via WhatsApp";
      if (errorMsg.includes("not connected")) {
        toast.error("WhatsApp is not connected. Please connect from Settings → WhatsApp Web first.");
      } else {
        toast.error(errorMsg);
      }
    } finally {
      setSendingWebJS(null);
    }
  };

  const handlePlanSelect = (planId) => {
    const plan = plans.find(p => p.id === planId);
    if (plan) {
      setFormData(prev => ({
        ...prev,
        plan_id: planId,
        base_amount: plan.price
      }));
    }
  };

  const filteredInvoices = useMemo(() => {
    const filtered = invoices.filter(inv => {
      const matchesSearch = 
        inv.invoice_number.toLowerCase().includes(searchTerm.toLowerCase()) ||
        inv.subscriber_name?.toLowerCase().includes(searchTerm.toLowerCase());
      const matchesStatus = statusFilter === "all" || inv.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
    return sortItemsByField(filtered, sortConfig);
  }, [invoices, searchTerm, statusFilter, sortConfig]);

  // Infer validity label from a line item's service window (in days)
  const getValidityLabel = (item) => {
    if (!item?.service_start_date || !item?.service_end_date) return null;
    const days = Math.round(
      (new Date(item.service_end_date) - new Date(item.service_start_date)) / (1000 * 60 * 60 * 24)
    );
    if (days <= 0) return null;
    if (days <= 45) return "Monthly";
    if (days <= 120) return "Quarterly";
    if (days <= 220) return "Half-Yearly";
    return "Yearly";
  };

  // Reset to page 1 whenever filters change
  useEffect(() => {
    setCurrentPage(1);
  }, [searchTerm, statusFilter]);

  const isReadOnly = dashboardStats?.is_read_only;


  if (loading) {
    return (
      <OperatorLayout title="Invoices">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
        </div>
      </OperatorLayout>
    );
  }

  return (
    <OperatorLayout title="Invoices" isReadOnly={isReadOnly}>
      <div className="space-y-8 animate-fade-in">
        {/* Header */}
        <div className="flex flex-col sm:flex-row justify-between gap-4">
          <div className="flex flex-wrap gap-3 flex-1 min-w-0">
            <div className="relative flex-1 min-w-[200px] max-w-md">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <Input
                placeholder="Search invoices..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-10"
                data-testid="search-invoices"
              />
            </div>
            <Select value={statusFilter} onValueChange={setStatusFilter}>
              <SelectTrigger className="w-full sm:w-[150px]">
                <SelectValue placeholder="Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Status</SelectItem>
                <SelectItem value="pending">Pending</SelectItem>
                <SelectItem value="partial">Partial</SelectItem>
                <SelectItem value="paid">Paid</SelectItem>
                <SelectItem value="overdue">Overdue</SelectItem>
                <SelectItem value="cancelled">Cancelled</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-wrap gap-2">
            {canManageInvoices && (
              <>
                <Button
                  variant="outline"
                  onClick={handleOpenRemindAll}
                  disabled={isReadOnly}
                  data-testid="remind-all-invoices-btn"
                  className="border-amber-300 text-amber-800 hover:bg-amber-50"
                >
                  <Bell className="w-4 h-4 mr-2 text-amber-600" />
                  Remind All
                </Button>
                <Button 
                  onClick={() => { resetForm(); setShowDialog(true); }}
                  disabled={isReadOnly}
                  data-testid="create-invoice-btn"
                >
                  <Plus className="w-4 h-4 mr-2" />
                  Create Invoice
                </Button>
              </>
            )}
          </div>
        </div>


        <InvoiceTable
          filteredInvoices={filteredInvoices}
          currentPage={currentPage}
          setCurrentPage={setCurrentPage}
          PAGE_SIZE={PAGE_SIZE}
          sortConfig={sortConfig}
          setSortConfig={setSortConfig}
          isReadOnly={isReadOnly}
          canManageInvoices={canManageInvoices}
          features={features}
          gatewayConfigured={gatewayConfigured}
          invoiceSettings={invoiceSettings}
          formatDate={formatDate}
          getValidityLabel={getValidityLabel}
          handleEditInvoice={handleEditInvoice}
          handleStatusUpdate={handleStatusUpdate}
          openPaymentConfirmDialog={openPaymentConfirmDialog}
          handleGeneratePaymentLink={handleGeneratePaymentLink}
          handleDownloadPDF={handleDownloadPDF}
          handleSendNotification={handleSendNotification}
          handleSendWhatsAppWeb={handleSendWhatsAppWeb}
          setPaymentLinkData={setPaymentLinkData}
          setShowPaymentLinkDialog={setShowPaymentLinkDialog}
          setCancelTargetInvoice={setCancelTargetInvoice}
        />

        <InvoiceFormDialog
          showDialog={showDialog}
          setShowDialog={setShowDialog}
          editingInvoice={editingInvoice}
          savingInvoice={savingInvoice}
          formData={formData}
          setFormData={setFormData}
          subscribers={subscribers}
          plans={plans}
          authAxios={authAxios}
          VALIDITY_OPTIONS_INV={VALIDITY_OPTIONS_INV}
          priceForTenureInv={priceForTenureInv}
          toLocalDate={toLocalDate}
          addLineItem={addLineItem}
          removeLineItem={removeLineItem}
          updateLineItem={updateLineItem}
          resetForm={resetForm}
          handleSubmit={handleSubmit}
        />

        <RemindAllDialog
          showRemindAllDialog={showRemindAllDialog}
          setShowRemindAllDialog={setShowRemindAllDialog}
          remindAllPreview={remindAllPreview}
          setRemindAllPreview={setRemindAllPreview}
          remindAllPreviewLoading={remindAllPreviewLoading}
          remindAllSending={remindAllSending}
          remindAllStatuses={remindAllStatuses}
          setRemindAllStatuses={setRemindAllStatuses}
          selectedRemindAllStatuses={selectedRemindAllStatuses}
          remindAllSummary={remindAllSummary}
          handleConfirmRemindAll={handleConfirmRemindAll}
        />

        <InvoiceActionDialogs
          showPaymentConfirmDialog={showPaymentConfirmDialog}
          setShowPaymentConfirmDialog={setShowPaymentConfirmDialog}
          paymentTargetInvoice={paymentTargetInvoice}
          setPaymentTargetInvoice={setPaymentTargetInvoice}
          paymentForm={paymentForm}
          setPaymentForm={setPaymentForm}
          PAYMENT_MODE_OPTIONS={PAYMENT_MODE_OPTIONS}
          invoiceSettings={invoiceSettings}
          submitPaymentConfirmation={submitPaymentConfirmation}
          showPaymentLinkDialog={showPaymentLinkDialog}
          setShowPaymentLinkDialog={setShowPaymentLinkDialog}
          paymentLinkData={paymentLinkData}
          gatewayOptions={gatewayOptions}
          linkGatewayInvoiceId={linkGatewayInvoiceId}
          setLinkGatewayInvoiceId={setLinkGatewayInvoiceId}
          selectedLinkGateway={selectedLinkGateway}
          setSelectedLinkGateway={setSelectedLinkGateway}
          generatingLink={generatingLink}
          handleGeneratePaymentLink={handleGeneratePaymentLink}
          cancelTargetInvoice={cancelTargetInvoice}
          setCancelTargetInvoice={setCancelTargetInvoice}
          cancellingInvoice={cancellingInvoice}
          confirmCancelInvoice={confirmCancelInvoice}
          planSyncConfirmState={planSyncConfirmState}
          setPlanSyncConfirmState={setPlanSyncConfirmState}
          savingInvoice={savingInvoice}
          submitInvoicePayload={submitInvoicePayload}
        />
      </div>
    </OperatorLayout>
  );
};

export default OperatorInvoices;

