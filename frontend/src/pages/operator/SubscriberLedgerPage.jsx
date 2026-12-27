import { useState, useEffect, useCallback, useMemo } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { formatDate, formatDateTime } from "../../utils/dateFormat";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import { toast } from "sonner";
import {
  ArrowLeft,
  User,
  Phone,
  Mail,
  MapPin,
  RefreshCw,
  FileText,
  Download,
  CheckCircle2,
  Clock,
  XCircle,
  AlertCircle,
  Calendar,
  TrendingUp,
  Wallet,
  BadgeIndianRupee,
  CreditCard,
  Banknote,
  Smartphone,
  Building2,
  Receipt,
  BarChart3,
  List,
  ArrowUpDown,
  ArrowUp,
  ArrowDown,
} from "lucide-react";
import {
  DEFAULT_PAGE_SIZE,
  PaginationControls,
  SortableAmountHead,
  paginateItems,
  sortItemsByField,
  toggleSortConfig,
} from "../../components/ListControls";

const fmt = (val) =>
  val != null
    ? `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : "—";

const fmtDate = (iso) => {
  if (!iso) return "—";
  try {
    return formatDate(iso);
  } catch {
    return iso;
  }
};

const VALIDITY_LABELS = {
  monthly: "Monthly",
  quarterly: "Quarterly",
  half_yearly: "Half-Yearly",
  yearly: "Yearly",
};

const PAYMENT_MODE_LABELS = {
  cash: "Cash",
  own_upi: "UPI",
  bank_transfer: "Bank Transfer",
  cheque: "Cheque",
  online: "Online",
  razorpay: "Razorpay",
  cashfree: "Cashfree",
  phonepe: "PhonePe",
};

const PAYMENT_MODE_ICONS = {
  cash: Banknote,
  own_upi: Smartphone,
  bank_transfer: Building2,
  cheque: FileText,
};

function StatusBadge({ status }) {
  const map = {
    paid: { cls: "bg-emerald-100 text-emerald-700 border-emerald-200", icon: CheckCircle2, label: "Paid" },
    pending: { cls: "bg-amber-100 text-amber-700 border-amber-200", icon: Clock, label: "Pending" },
    overdue: { cls: "bg-red-100 text-red-700 border-red-200", icon: AlertCircle, label: "Overdue" },
    cancelled: { cls: "bg-slate-100 text-slate-500 border-slate-200", icon: XCircle, label: "Cancelled" },
    partial: { cls: "bg-orange-100 text-orange-700 border-orange-200", icon: Clock, label: "Partially Paid" },
    consolidated: { cls: "bg-slate-100 text-slate-400 border-slate-200", icon: XCircle, label: "Consolidated" },
  };
  const { cls, icon: Icon, label } = map[status] || map.pending;
  return (
    <Badge variant="outline" className={`gap-1 font-medium text-xs ${cls}`}>
      <Icon className="w-3 h-3" /> {label}
    </Badge>
  );
}

function SubscriberStatusBadge({ status }) {
  const map = {
    active: "bg-emerald-100 text-emerald-700 border-emerald-200",
    suspended: "bg-red-100 text-red-700 border-red-200",
    inactive: "bg-slate-100 text-slate-600 border-slate-200",
  };
  return (
    <Badge variant="outline" className={`capitalize text-xs font-medium ${map[status] || map.inactive}`}>
      {status}
    </Badge>
  );
}

function DaysChip({ days }) {
  if (days == null) return null;
  if (days < 0) return <span className="text-xs font-medium text-red-600 bg-red-50 px-2 py-0.5 rounded-full border border-red-200">Expired {Math.abs(days)}d ago</span>;
  if (days === 0) return <span className="text-xs font-medium text-red-600 bg-red-50 px-2 py-0.5 rounded-full border border-red-200">Expires today</span>;
  if (days <= 7) return <span className="text-xs font-medium text-red-600 bg-red-50 px-2 py-0.5 rounded-full border border-red-200">{days}d left</span>;
  if (days <= 30) return <span className="text-xs font-medium text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full border border-amber-200">{days}d left</span>;
  return <span className="text-xs font-medium text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">{days}d left</span>;
}

export default function SubscriberLedgerPage() {
  const { subscriberId } = useParams();
  const navigate = useNavigate();
  const { authAxios } = useAuth();
  const backendUrl = process.env.REACT_APP_BACKEND_URL || "";

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState("overview");
  const [invPage, setInvPage] = useState(1);
  const [invSort, setInvSort] = useState(null);
  const [payPage, setPayPage] = useState(1);
  const [paySort, setPaySort] = useState(null);

  const fetchLedger = useCallback(async () => {
    if (!subscriberId) return;
    setLoading(true);
    try {
      const res = await authAxios.get(`/operator/subscribers/${subscriberId}/ledger`);
      setData(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to load ledger");
      navigate("/operator/subscribers");
    } finally {
      setLoading(false);
    }
  }, [subscriberId, authAxios, navigate]);

  useEffect(() => {
    fetchLedger();
  }, [fetchLedger]);

  const handlePdf = (invoiceId) => {
    window.open(`${backendUrl}/api/operator/invoices/${invoiceId}/pdf`, "_blank");
  };

  const sub = data?.subscriber;
  const summary = data?.summary;
  const invoices = data?.invoices || [];
  const allPayments = data?.summary?.all_payments || [];

  const sortedInvoices = useMemo(
    () => sortItemsByField(invoices, invSort),
    [invoices, invSort]
  );
  const {
    pagedItems: pagedInvoices,
    totalItems: totalInvoices,
    safePage: invSafePage,
  } = paginateItems(sortedInvoices, invPage, DEFAULT_PAGE_SIZE);

  const sortedPayments = useMemo(
    () => sortItemsByField(allPayments, paySort),
    [allPayments, paySort]
  );
  const {
    pagedItems: pagedPayments,
    totalItems: totalPayments,
    safePage: paySafePage,
  } = paginateItems(sortedPayments, payPage, DEFAULT_PAGE_SIZE);

  const pageTitle = sub?.name ? `${sub.name} — Account Ledger` : "Account Ledger";

  if (loading && !data) {
    return (
      <OperatorLayout title="Account Ledger">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
        </div>
      </OperatorLayout>
    );
  }

  return (
    <OperatorLayout title={pageTitle}>
      <div className="space-y-6 animate-fade-in">
        {/* Top Action Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <Button
              variant="outline"
              onClick={() => navigate("/operator/subscribers")}
              className="gap-1.5"
              data-testid="ledger-back-btn"
            >
              <ArrowLeft className="w-4 h-4" />
              Back to Subscribers
            </Button>
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-full bg-blue-50 text-blue-600 flex items-center justify-center shrink-0">
                <User className="w-4 h-4" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-900">{sub?.name || "Subscriber"}</span>
                  {sub?.status && <SubscriberStatusBadge status={sub.status} />}
                </div>
                <p className="text-xs text-slate-500">Subscriber Account Ledger</p>
              </div>
            </div>
          </div>
          <Button
            variant="outline"
            onClick={fetchLedger}
            disabled={loading}
            className="gap-1.5 self-start sm:self-auto"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>

        {!data ? null : (
          <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-6">
            <TabsList>
              <TabsTrigger value="overview" data-testid="ledger-tab-overview">
                <BarChart3 className="w-4 h-4 mr-1.5" />
                Overview
              </TabsTrigger>
              <TabsTrigger value="invoices" data-testid="ledger-tab-invoices">
                <Receipt className="w-4 h-4 mr-1.5" />
                Invoice History ({invoices.length})
              </TabsTrigger>
              <TabsTrigger value="payments" data-testid="ledger-tab-payments">
                <List className="w-4 h-4 mr-1.5" />
                All Payments ({allPayments.length})
              </TabsTrigger>
            </TabsList>

            {/* Overview Tab */}
            <TabsContent value="overview" className="space-y-6">
              {/* Subscriber Information */}
              <Card>
                <CardHeader className="pb-3 border-b border-slate-100">
                  <CardTitle className="text-base">Subscriber Information</CardTitle>
                </CardHeader>
                <CardContent className="pt-5">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
                    <div className="flex items-center gap-3 text-slate-600">
                      <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
                        <Phone className="w-4 h-4 text-slate-500" />
                      </div>
                      <div>
                        <p className="text-xs text-slate-400">Mobile / WhatsApp</p>
                        <p className="font-mono font-medium text-slate-900">{sub?.whatsapp_number || "—"}</p>
                      </div>
                    </div>
                    {sub?.email && (
                      <div className="flex items-center gap-3 text-slate-600">
                        <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
                          <Mail className="w-4 h-4 text-slate-500" />
                        </div>
                        <div className="min-w-0">
                          <p className="text-xs text-slate-400">Email</p>
                          <p className="truncate text-slate-900">{sub.email}</p>
                        </div>
                      </div>
                    )}
                    {sub?.address && (
                      <div className="flex items-start gap-3 text-slate-600">
                        <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
                          <MapPin className="w-4 h-4 text-slate-500" />
                        </div>
                        <div>
                          <p className="text-xs text-slate-400">Address</p>
                          <p className="text-slate-900">{sub.address}</p>
                        </div>
                      </div>
                    )}
                    {sub?.gst_number && (
                      <div className="flex items-center gap-3 text-slate-600">
                        <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
                          <BadgeIndianRupee className="w-4 h-4 text-slate-500" />
                        </div>
                        <div>
                          <p className="text-xs text-slate-400">GST Number</p>
                          <p className="font-mono text-slate-900">{sub.gst_number}</p>
                        </div>
                      </div>
                    )}
                    {sub?.created_at && (
                      <div className="flex items-center gap-3 text-slate-600">
                        <div className="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
                          <Calendar className="w-4 h-4 text-slate-500" />
                        </div>
                        <div>
                          <p className="text-xs text-slate-400">Joined</p>
                          <p className="text-slate-900">{fmtDate(sub.created_at)}</p>
                        </div>
                      </div>
                    )}
                  </div>

                  {sub?.plans?.length > 0 && (
                    <div className="mt-5 pt-4 border-t border-slate-100">
                      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-3">Active Plans</p>
                      <div className="flex flex-wrap gap-3">
                        {sub.plans.map((p, i) => (
                          <div key={i} className="bg-slate-50 border border-slate-200 rounded-lg px-4 py-3 text-sm flex flex-wrap items-center gap-4">
                            <div>
                              <p className="font-semibold text-slate-900">{p.plan_name || "Plan"}</p>
                              <p className="text-slate-500 text-xs">{VALIDITY_LABELS[p.selected_validity] || p.selected_validity || ""}</p>
                            </div>
                            <div className="border-l border-slate-200 pl-4">
                              <p className="text-slate-400 text-xs">Expires</p>
                              <p className="font-medium text-slate-800">{fmtDate(p.plan_expiry_date)}</p>
                            </div>
                            <DaysChip days={p.days_remaining} />
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Financial Summary KPI Cards */}
              <section>
                <h2 className="text-lg font-heading font-semibold text-slate-900 mb-4">Financial Summary</h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  <Card className="kpi-card card-hover" data-testid="ledger-total-invoiced-card">
                    <div className="flex items-center gap-4">
                      <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-lg flex items-center justify-center shrink-0">
                        <TrendingUp className="w-6 h-6" />
                      </div>
                      <div className="min-w-0">
                        <p className="kpi-value truncate">{fmt(summary?.total_invoiced)}</p>
                        <p className="kpi-label">Total Invoiced ({summary?.invoice_count ?? 0})</p>
                      </div>
                    </div>
                  </Card>

                  <Card className="kpi-card card-hover" data-testid="ledger-total-paid-card">
                    <div className="flex items-center gap-4">
                      <div className="w-12 h-12 bg-emerald-50 text-emerald-600 rounded-lg flex items-center justify-center shrink-0">
                        <CheckCircle2 className="w-6 h-6" />
                      </div>
                      <div className="min-w-0">
                        <p className="kpi-value truncate">{fmt(summary?.total_paid)}</p>
                        <p className="kpi-label">Total Paid ({summary?.paid_count ?? 0} paid)</p>
                      </div>
                    </div>
                  </Card>

                  <Card className="kpi-card card-hover" data-testid="ledger-total-pending-card">
                    <div className="flex items-center gap-4">
                      <div className="w-12 h-12 bg-amber-50 text-amber-600 rounded-lg flex items-center justify-center shrink-0">
                        <Clock className="w-6 h-6" />
                      </div>
                      <div className="min-w-0">
                        <p className="kpi-value truncate">{fmt(summary?.total_pending)}</p>
                        <p className="kpi-label">Pending ({summary?.pending_count ?? 0})</p>
                      </div>
                    </div>
                  </Card>

                  <Card className="kpi-card card-hover" data-testid="ledger-total-overdue-card">
                    <div className="flex items-center gap-4">
                      <div className="w-12 h-12 bg-rose-50 text-rose-600 rounded-lg flex items-center justify-center shrink-0">
                        <AlertCircle className="w-6 h-6" />
                      </div>
                      <div className="min-w-0">
                        <p className="kpi-value truncate">{fmt(summary?.total_overdue)}</p>
                        <p className="kpi-label">Overdue ({summary?.overdue_count ?? 0})</p>
                      </div>
                    </div>
                  </Card>
                </div>
              </section>

              {/* Last Payment Card */}
              {summary?.last_payment && (() => {
                const lp = summary.last_payment;
                const ModeIcon = PAYMENT_MODE_ICONS[lp.mode] || CreditCard;
                return (
                  <Card className="border-emerald-200 bg-emerald-50/50">
                    <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                        <div className="text-sm">
                          <span className="font-semibold text-emerald-900">Last Payment Received:</span>{" "}
                          <span className="font-bold text-slate-900">{fmt(lp.amount)}</span>{" "}
                          <span className="text-slate-600">on {fmtDate(lp.date)}</span>
                        </div>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="flex items-center gap-1.5 text-xs font-medium text-slate-600 bg-white px-2.5 py-1 rounded border border-slate-200">
                          <ModeIcon className="w-3.5 h-3.5 text-slate-500" />
                          {PAYMENT_MODE_LABELS[lp.mode] || lp.mode || "—"}
                        </span>
                        {lp.invoice_number && (
                          <span className="font-mono text-xs text-slate-700 bg-white border border-slate-200 px-2.5 py-1 rounded">
                            {lp.invoice_number}
                          </span>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                );
              })()}

              {/* Recent Invoices Preview */}
              {invoices.length > 0 && (
                <Card>
                  <CardHeader className="pb-3 border-b border-slate-100 flex flex-row items-center justify-between">
                    <CardTitle className="text-base">Recent Invoices</CardTitle>
                    <Button variant="link" size="sm" onClick={() => setActiveTab("invoices")} className="h-auto p-0">
                      View all {invoices.length} →
                    </Button>
                  </CardHeader>
                  <CardContent className="p-0">
                    <div className="divide-y divide-slate-100">
                      {invoices.slice(0, 3).map((inv) => (
                        <div key={inv.id} className="px-6 py-3 flex flex-wrap items-center justify-between gap-4">
                          <span className="font-mono text-sm text-slate-900 font-medium">{inv.invoice_number}</span>
                          <span className="text-sm text-slate-600 flex-1">{fmtDate(inv.invoice_date || inv.created_at)}</span>
                          <span className="text-sm font-semibold text-slate-900">{fmt(inv.final_amount)}</span>
                          <StatusBadge status={inv.status} />
                          <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" onClick={() => handlePdf(inv.id)}>
                            <Download className="w-4 h-4 text-slate-500" />
                          </Button>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              )}
            </TabsContent>

            {/* Invoice History Tab */}
            <TabsContent value="invoices">
              <Card>
                <CardContent className="p-0">
                  {invoices.length === 0 ? (
                    <div className="text-center py-16 text-slate-400">
                      <FileText className="w-10 h-10 mx-auto mb-3 text-slate-300" />
                      <p className="text-sm">No invoices yet</p>
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Invoice #</TableHead>
                            <TableHead>Plan</TableHead>
                            <TableHead>Service Period</TableHead>
                            <SortableAmountHead
                              align="right"
                              label="Amount"
                              field="final_amount"
                              sortConfig={invSort}
                              onSort={(f) => { setInvSort((p) => toggleSortConfig(p, f)); setInvPage(1); }}
                            />
                            <TableHead>Due Date</TableHead>
                            <TableHead>Status</TableHead>
                            <TableHead>Paid On</TableHead>
                            <TableHead>Mode</TableHead>
                            <TableHead className="text-center">PDF</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {pagedInvoices.map((inv) => {
                            const item = (inv.line_items || [])[0] || {};
                            const ModeIcon = PAYMENT_MODE_ICONS[inv.payment_mode] || CreditCard;
                            const isOverdue = inv.status === "overdue" || (
                              inv.status === "pending" && inv.due_date && new Date(inv.due_date) < new Date()
                            );
                            const isPartial = inv.status === "partial";
                            const amountPaid = inv.amount_paid || 0;
                            const balanceDue = isPartial ? Math.max(0, inv.final_amount - amountPaid) : 0;
                            const paymentsReceived = inv.payments_received || [];

                            return (
                              <>
                                <TableRow
                                  key={inv.id}
                                  className={isOverdue ? "bg-red-50/40" : isPartial ? "bg-orange-50/30" : undefined}
                                >
                                  <TableCell className="font-mono font-medium text-slate-900 whitespace-nowrap">
                                    {inv.invoice_number}
                                  </TableCell>
                                  <TableCell className="max-w-[170px]">
                                    <p className="font-medium text-slate-800 truncate" title={item.plan_name}>{item.plan_name || "—"}</p>
                                    {item.selected_validity && (
                                      <p className="text-slate-400 text-xs">{VALIDITY_LABELS[item.selected_validity] || item.selected_validity}</p>
                                    )}
                                  </TableCell>
                                  <TableCell className="whitespace-nowrap text-slate-600 text-sm">
                                    {item.plan_name === "Previous Pending"
                                      ? (item.service_start_date ? `Till ${fmtDate(item.service_start_date)}` : "Carried forward")
                                      : item.service_start_date
                                        ? `${fmtDate(item.service_start_date)} – ${fmtDate(item.service_end_date)}`
                                        : "—"}
                                  </TableCell>
                                  <TableCell className="text-right font-semibold text-slate-900 whitespace-nowrap">
                                    <span>{fmt(inv.final_amount)}</span>
                                    {isPartial && (
                                      <span className="block text-[11px] font-normal text-orange-600">
                                        Paid {fmt(amountPaid)} · Bal {fmt(balanceDue)}
                                      </span>
                                    )}
                                  </TableCell>
                                  <TableCell className={`whitespace-nowrap text-sm ${isOverdue ? "text-red-600 font-medium" : "text-slate-600"}`}>
                                    {fmtDate(inv.due_date)}
                                  </TableCell>
                                  <TableCell>
                                    <StatusBadge status={inv.status} />
                                  </TableCell>
                                  <TableCell className="text-slate-600 whitespace-nowrap text-sm">
                                    {inv.paid_at
                                      ? fmtDate(inv.paid_at)
                                      : isPartial && paymentsReceived.length > 0
                                        ? fmtDate(paymentsReceived[paymentsReceived.length - 1]?.date)
                                        : "—"}
                                  </TableCell>
                                  <TableCell className="text-sm">
                                    {inv.payment_mode ? (
                                      <span className="flex items-center gap-1 text-slate-600">
                                        <ModeIcon className="w-3.5 h-3.5" />
                                        {PAYMENT_MODE_LABELS[inv.payment_mode] || inv.payment_mode}
                                      </span>
                                    ) : isPartial && paymentsReceived.length > 0 ? (
                                      (() => {
                                        const lastRec = paymentsReceived[paymentsReceived.length - 1];
                                        const RecIcon = PAYMENT_MODE_ICONS[lastRec?.mode] || CreditCard;
                                        return (
                                          <span className="flex items-center gap-1 text-slate-600">
                                            <RecIcon className="w-3.5 h-3.5" />
                                            {PAYMENT_MODE_LABELS[lastRec?.mode] || lastRec?.mode || "—"}
                                          </span>
                                        );
                                      })()
                                    ) : "—"}
                                  </TableCell>
                                  <TableCell className="text-center">
                                    <Button
                                      variant="ghost"
                                      size="icon"
                                      onClick={() => handlePdf(inv.id)}
                                      title="Download PDF"
                                    >
                                      <Download className="w-4 h-4 text-slate-500 hover:text-slate-900" />
                                    </Button>
                                  </TableCell>
                                </TableRow>

                                {isPartial && paymentsReceived.map((rec, ri) => {
                                  const RecIcon = PAYMENT_MODE_ICONS[rec.mode] || CreditCard;
                                  return (
                                    <TableRow key={`${inv.id}-rec-${ri}`} className="bg-orange-50/50 text-xs">
                                      <TableCell className="pl-8 text-slate-500 italic" colSpan={2}>
                                        Payment #{ri + 1}
                                      </TableCell>
                                      <TableCell className="text-slate-500 whitespace-nowrap">{fmtDate(rec.date)}</TableCell>
                                      <TableCell className="text-right font-semibold text-orange-700">{fmt(rec.amount)}</TableCell>
                                      <TableCell colSpan={2} />
                                      <TableCell className="text-slate-500 whitespace-nowrap">{fmtDate(rec.date)}</TableCell>
                                      <TableCell>
                                        <span className="flex items-center gap-1 text-slate-600">
                                          <RecIcon className="w-3.5 h-3.5" />
                                          {PAYMENT_MODE_LABELS[rec.mode] || rec.mode || "—"}
                                        </span>
                                      </TableCell>
                                      <TableCell />
                                    </TableRow>
                                  );
                                })}
                              </>
                            );
                          })}
                        </TableBody>
                      </Table>
                      <PaginationControls
                        currentPage={invSafePage}
                        totalItems={totalInvoices}
                        pageSize={DEFAULT_PAGE_SIZE}
                        onPageChange={setInvPage}
                        itemLabel="invoices"
                      />
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* All Payments Tab */}
            <TabsContent value="payments">
              <Card>
                <CardHeader className="pb-3 border-b border-slate-100 flex flex-row items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">All Payments</CardTitle>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {allPayments.length} payment record{allPayments.length !== 1 ? "s" : ""} received
                    </p>
                  </div>
                  {allPayments.length > 0 && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => { setPaySort((p) => toggleSortConfig(p, "amount")); setPayPage(1); }}
                      className="gap-1"
                    >
                      Amount
                      {paySort?.field !== "amount" ? (
                        <ArrowUpDown className="w-3.5 h-3.5 text-slate-400" />
                      ) : paySort.order === "asc" ? (
                        <ArrowUp className="w-3.5 h-3.5 text-slate-900" />
                      ) : (
                        <ArrowDown className="w-3.5 h-3.5 text-slate-900" />
                      )}
                    </Button>
                  )}
                </CardHeader>
                <CardContent className="p-0">
                  {allPayments.length === 0 ? (
                    <div className="text-center py-16 text-slate-400">
                      <Wallet className="w-10 h-10 mx-auto mb-3 text-slate-300" />
                      <p className="text-sm">No payments recorded yet</p>
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-100">
                      {pagedPayments.map((p, i) => {
                        const ModeIcon = PAYMENT_MODE_ICONS[p.mode] || CreditCard;
                        return (
                          <div key={i} className="px-6 py-4 flex flex-wrap items-center gap-4 hover:bg-slate-50/60 transition-colors">
                            <div className="w-8 h-8 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
                              <CheckCircle2 className="w-4 h-4" />
                            </div>
                            <div className="w-32 shrink-0">
                              <p className="text-sm font-medium text-slate-800">{fmtDate(p.date)}</p>
                              <p className="text-xs text-slate-400">{p.date ? formatDateTime(p.date) : ""}</p>
                            </div>
                            <div className="flex-1">
                              <p className="text-base font-bold text-emerald-700">{fmt(p.amount)}</p>
                            </div>
                            <div className="flex items-center gap-2 text-slate-600 text-sm">
                              <ModeIcon className="w-4 h-4 text-slate-400" />
                              {PAYMENT_MODE_LABELS[p.mode] || p.mode || "—"}
                            </div>
                            {p.invoice_number && (
                              <span className="font-mono text-xs text-slate-700 bg-slate-100 border border-slate-200 px-2.5 py-1 rounded">
                                {p.invoice_number}
                              </span>
                            )}
                          </div>
                        );
                      })}
                      <div className="px-6 py-3.5 bg-slate-50 flex items-center justify-between">
                        <span className="text-sm font-semibold text-slate-600">Total Received</span>
                        <span className="text-base font-bold text-emerald-700">
                          {fmt(allPayments.reduce((s, p) => s + (p.amount || 0), 0))}
                        </span>
                      </div>
                      <PaginationControls
                        currentPage={paySafePage}
                        totalItems={totalPayments}
                        pageSize={DEFAULT_PAGE_SIZE}
                        onPageChange={setPayPage}
                        itemLabel="payments"
                      />
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        )}
      </div>
    </OperatorLayout>
  );
}
