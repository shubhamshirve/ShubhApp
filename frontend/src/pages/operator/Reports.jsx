import { useState, useEffect, useCallback } from "react";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../../components/ui/select";
import { toast } from "sonner";
import { format } from "date-fns";
import { formatDate } from "../../utils/dateFormat";
import { hasPermission } from "../../utils/permissions";
import { 
  CalendarIcon, 
  IndianRupee, 
  TrendingUp, 
  FileText,
  AlertTriangle,
  Download,
  Search,
  ChevronLeft,
  ChevronRight,
  ArrowUpDown,
  Receipt,
  Wallet
} from "lucide-react";

const formatINR = (v) =>
  `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const EXPENSE_CAT_LABELS = {
  daily_expense: "Daily Expense",
  material_cost: "Material Cost",
  salary: "Staff Salary",
};

const OperatorReports = () => {
  const { authAxios, user } = useAuth();
  const isStaff = user?.role === "staff";
  const canViewInvoices = hasPermission(user, "view_invoices");
  const [loading, setLoading] = useState(true);
  const [dashboardStats, setDashboardStats] = useState(null);
  const [revenueReport, setRevenueReport] = useState(null);
  const [gstReport, setGstReport] = useState(null);
  const [pendingReport, setPendingReport] = useState(null);
  const [profitLossReport, setProfitLossReport] = useState(null);
  const [invoices, setInvoices] = useState([]);
  const [dateRange, setDateRange] = useState({
    start: new Date(new Date().setDate(1)),
    end: new Date()
  });

  // Recent invoices state
  const [recentInvoices, setRecentInvoices] = useState([]);
  const [invoicePage, setInvoicePage] = useState(1);
  const [invoiceTotal, setInvoiceTotal] = useState(0);
  const [invoiceTotalPages, setInvoiceTotalPages] = useState(1);
  const [invoiceLimit] = useState(15);
  const [invoiceSearch, setInvoiceSearch] = useState("");
  const [invoiceStatus, setInvoiceStatus] = useState("all");
  const [invoiceLoading, setInvoiceLoading] = useState(false);
  const [invoiceSortBy, setInvoiceSortBy] = useState("created_at");
  const [invoiceSortOrder, setInvoiceSortOrder] = useState("desc");

  useEffect(() => {
    fetchDashboard();
    fetchReports();
  }, []);

  const fetchDashboard = async () => {
    try {
      const response = await authAxios.get("/operator/dashboard");
      setDashboardStats(response.data);
    } catch (error) {
      console.error("Failed to load dashboard");
    }
  };

  const fetchReports = async () => {
    setLoading(true);
    try {
      const startDate = format(dateRange.start, "yyyy-MM-dd");
      const endDate = format(dateRange.end, "yyyy-MM-dd");

      const [revenue, gst, pending, invoiceRes, plRes] = await Promise.all([
        authAxios.get(`/operator/reports/revenue?start_date=${startDate}&end_date=${endDate}`),
        authAxios.get(`/operator/reports/gst-summary?start_date=${startDate}&end_date=${endDate}`),
        authAxios.get("/operator/reports/pending-overdue"),
        canViewInvoices
          ? authAxios.get("/operator/invoices").catch(() => ({ data: [] }))
          : Promise.resolve({ data: [] }),
        !isStaff
          ? authAxios.get(`/operator/reports/profit-loss?start_date=${startDate}&end_date=${endDate}`).catch(() => ({ data: null }))
          : Promise.resolve({ data: null })
      ]);

      setRevenueReport(revenue.data);
      setGstReport(gst.data);
      setPendingReport(pending.data);
      setInvoices(Array.isArray(invoiceRes.data) ? invoiceRes.data : []);
      setProfitLossReport(plRes.data);
    } catch (error) {
      toast.error("Failed to load reports");
    } finally {
      setLoading(false);
    }
  };

  const fetchRecentInvoices = useCallback(async (page = 1) => {
    setInvoiceLoading(true);
    try {
      const startDate = format(dateRange.start, "yyyy-MM-dd");
      const endDate = format(dateRange.end, "yyyy-MM-dd");
      const params = new URLSearchParams({
        page: String(page),
        limit: String(invoiceLimit),
        start_date: startDate,
        end_date: endDate,
        sort_by: invoiceSortBy,
        sort_order: invoiceSortOrder,
      });
      if (invoiceStatus && invoiceStatus !== "all") params.set("status", invoiceStatus);
      if (invoiceSearch.trim()) params.set("search", invoiceSearch.trim());

      const res = await authAxios.get(`/operator/reports/invoices?${params.toString()}`);
      setRecentInvoices(res.data.invoices || []);
      setInvoiceTotal(res.data.total || 0);
      setInvoiceTotalPages(res.data.total_pages || 1);
      setInvoicePage(res.data.page || 1);
    } catch {
      toast.error("Failed to load invoices");
    } finally {
      setInvoiceLoading(false);
    }
  }, [authAxios, dateRange, invoiceLimit, invoiceSearch, invoiceStatus, invoiceSortBy, invoiceSortOrder]);

  // Fetch recent invoices when tab changes or filters change
  useEffect(() => {
    fetchRecentInvoices(1);
  }, [invoiceStatus, invoiceSortBy, invoiceSortOrder]);

  const handleInvoiceSearch = (e) => {
    e.preventDefault();
    fetchRecentInvoices(1);
  };

  const handleSort = (field) => {
    if (invoiceSortBy === field) {
      setInvoiceSortOrder(prev => prev === "desc" ? "asc" : "desc");
    } else {
      setInvoiceSortBy(field);
      setInvoiceSortOrder("desc");
    }
  };

  const exportInvoicesCSV = () => {
    if (!invoices.length) {
      toast.error("No invoice data to export");
      return;
    }
    const headers = ["Invoice #", "Subscriber", "Amount", "Tax", "Total", "Status", "Due Date", "Created"];
    const rows = invoices.map(inv => [
      inv.invoice_number || "",
      inv.subscriber_name || "",
      inv.base_amount || 0,
      inv.tax_amount || 0,
      inv.final_amount || 0,
      inv.status || "",
      inv.due_date ? formatDate(inv.due_date) : "",
      inv.created_at ? formatDate(inv.created_at) : ""
    ]);
    const csv = [headers, ...rows].map(r => r.map(c => `"${c}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `invoices_${format(dateRange.start, "yyyyMMdd")}_${format(dateRange.end, "yyyyMMdd")}.csv`;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast.success("CSV exported");
  };

  const exportGSTCSV = () => {
    if (!gstReport) { toast.error("No GST data"); return; }
    const headers = ["Metric", "Amount (₹)"];
    const rows = [
      ["Taxable Amount", gstReport.total_taxable_amount || 0],
      ["Total GST", gstReport.total_gst_collected || 0],
      ["CGST (9%)", gstReport.cgst || 0],
      ["SGST (9%)", gstReport.sgst || 0]
    ];
    const csv = [headers, ...rows].map(r => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `gst_report_${format(dateRange.start, "yyyyMMdd")}_${format(dateRange.end, "yyyyMMdd")}.csv`;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast.success("GST report exported");
  };

  const exportProfitLossCSV = () => {
    if (!profitLossReport) { toast.error("No Profit & Loss data"); return; }
    const col = profitLossReport.collected || {};
    const bil = profitLossReport.billed || {};
    const exp = profitLossReport.expenses || {};
    const headers = ["Metric", "Collected Basis (INR)", "Billed Basis (INR)"];
    const rows = [
      ["Gross Revenue (incl. GST)", col.gross_revenue || 0, bil.gross_revenue || 0],
      ["GST / Tax Separated", col.tax_collected || 0, bil.tax_billed || 0],
      ["Net Revenue (excl. GST)", col.net_revenue_excl_gst || 0, bil.net_revenue_excl_gst || 0],
      ["Plan Buying Cost (COGS)", col.plan_buying_cost || 0, bil.plan_buying_cost || 0],
      ["Gross Profit", col.gross_profit || 0, bil.gross_profit || 0],
      ["Daily Expenses", exp.daily_expense || 0, exp.daily_expense || 0],
      ["Material Costs", exp.material_cost || 0, exp.material_cost || 0],
      ["Staff Salaries", exp.salary || 0, exp.salary || 0],
      ["Total Operating Expenses", exp.total_operating_expenses || 0, exp.total_operating_expenses || 0],
      ["Net Profit / Loss", col.net_profit || 0, bil.net_profit || 0],
      ["Net Margin (%)", col.net_margin_pct || 0, bil.net_margin_pct || 0],
    ];
    const csv = [headers, ...rows].map(r => r.map(c => `"${c}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `profit_loss_${format(dateRange.start, "yyyyMMdd")}_${format(dateRange.end, "yyyyMMdd")}.csv`;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast.success("Profit & Loss CSV exported");
  };

  const exportExpensesCSV = () => {
    const items = profitLossReport?.expenses?.items || [];
    if (!items.length) { toast.error("No expenses in selected range"); return; }
    const headers = ["Date", "Category", "Title", "Payment Mode", "Amount (INR)", "Logged By", "Notes"];
    const rows = items.map(e => [
      e.expense_date || "",
      EXPENSE_CAT_LABELS[e.category] || e.category || "",
      e.title || "",
      e.payment_mode || "",
      e.amount || 0,
      e.created_by_name || "",
      (e.notes || "").replace(/"/g, "'"),
    ]);
    const csv = [headers, ...rows].map(r => r.map(c => `"${c}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `expenses_${format(dateRange.start, "yyyyMMdd")}_${format(dateRange.end, "yyyyMMdd")}.csv`;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast.success("Expenses CSV exported");
  };

  const statusBadge = (status) => {
    const styles = {
      paid: "bg-emerald-100 text-emerald-700 border-emerald-200",
      pending: "bg-amber-100 text-amber-700 border-amber-200",
      overdue: "bg-red-100 text-red-700 border-red-200",
      cancelled: "bg-slate-100 text-slate-500 border-slate-200",
    };
    return (
      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${styles[status] || "bg-slate-100 text-slate-600"}`}>
        {status?.charAt(0).toUpperCase() + status?.slice(1)}
      </span>
    );
  };

  const SortHeader = ({ field, label }) => (
    <th
      className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider cursor-pointer hover:text-slate-900 select-none"
      onClick={() => handleSort(field)}
    >
      <div className="flex items-center gap-1">
        {label}
        <ArrowUpDown className={`w-3 h-3 ${invoiceSortBy === field ? "text-slate-900" : "text-slate-300"}`} />
      </div>
    </th>
  );

  const isReadOnly = dashboardStats?.is_read_only;

  return (
    <OperatorLayout title="Reports" isReadOnly={isReadOnly}>
      <div className="space-y-6 animate-fade-in">
        {/* Date Range Filter */}
        <Card className="p-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="space-y-2">
              <Label>Start Date</Label>
              <Input
                type="date"
                value={dateRange.start ? format(dateRange.start, "yyyy-MM-dd") : ""}
                onChange={(e) => e.target.value && setDateRange(prev => ({ ...prev, start: new Date(e.target.value) }))}
              />
            </div>

            <div className="space-y-2">
              <Label>End Date</Label>
              <Input
                type="date"
                value={dateRange.end ? format(dateRange.end, "yyyy-MM-dd") : ""}
                onChange={(e) => e.target.value && setDateRange(prev => ({ ...prev, end: new Date(e.target.value) }))}
              />
            </div>

            <Button onClick={() => { fetchReports(); fetchRecentInvoices(1); }} disabled={loading} data-testid="apply-filter-btn">
              Apply Filter
            </Button>
          </div>
        </Card>

        {loading ? (
          <div className="flex items-center justify-center h-64">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
          </div>
        ) : (
          <Tabs defaultValue="revenue" className="space-y-6">
            <TabsList>
              <TabsTrigger value="revenue" data-testid="tab-revenue">Revenue</TabsTrigger>
              {!isStaff && (
                <TabsTrigger value="profit-loss" data-testid="tab-profit-loss">
                  <Wallet className="w-4 h-4 mr-1" /> Profit &amp; Loss
                </TabsTrigger>
              )}
              <TabsTrigger value="gst" data-testid="tab-gst">GST Summary</TabsTrigger>
              <TabsTrigger value="pending" data-testid="tab-pending">Pending & Overdue</TabsTrigger>
              <TabsTrigger value="invoices" data-testid="tab-invoices" onClick={() => fetchRecentInvoices(1)}>
                <Receipt className="w-4 h-4 mr-1" /> Recent Invoices
              </TabsTrigger>
            </TabsList>

            {/* Revenue Tab */}
            <TabsContent value="revenue" className="space-y-4">
              <div className="flex justify-end">
                <Button variant="outline" size="sm" onClick={exportInvoicesCSV} data-testid="export-invoices-csv">
                  <Download className="w-4 h-4 mr-1" /> Export Invoices CSV
                </Button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                <Card className="kpi-card">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-emerald-100 rounded-lg flex items-center justify-center">
                      <IndianRupee className="w-6 h-6 text-emerald-600" />
                    </div>
                    <div>
                      <p className="kpi-value">₹{(revenueReport?.total_revenue || 0).toLocaleString('en-IN')}</p>
                      <p className="kpi-label">Total Revenue</p>
                    </div>
                  </div>
                </Card>

                <Card className="kpi-card">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-[#e6f0f7] rounded-lg flex items-center justify-center">
                      <FileText className="w-6 h-6 text-[#0a4d7a]" />
                    </div>
                    <div>
                      <p className="kpi-value">{revenueReport?.total_invoices || 0}</p>
                      <p className="kpi-label">Total Invoices</p>
                    </div>
                  </div>
                </Card>

                <Card className="kpi-card">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-slate-100 rounded-lg flex items-center justify-center">
                      <TrendingUp className="w-6 h-6 text-slate-700" />
                    </div>
                    <div>
                      <p className="kpi-value">₹{(revenueReport?.total_base_amount || 0).toLocaleString('en-IN')}</p>
                      <p className="kpi-label">Base Amount</p>
                    </div>
                  </div>
                </Card>

                <Card className="kpi-card">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-amber-100 rounded-lg flex items-center justify-center">
                      <IndianRupee className="w-6 h-6 text-amber-600" />
                    </div>
                    <div>
                      <p className="kpi-value">₹{(revenueReport?.total_discount || 0).toLocaleString('en-IN')}</p>
                      <p className="kpi-label">Total Discount</p>
                    </div>
                  </div>
                </Card>
              </div>
            </TabsContent>

            {/* Profit & Loss + Expenses Tab (Operator only) */}
            {!isStaff && (
              <TabsContent value="profit-loss" className="space-y-6" data-testid="profit-loss-content">
                <div className="flex flex-wrap justify-end gap-2">
                  <Button variant="outline" size="sm" onClick={exportProfitLossCSV} data-testid="export-pl-csv">
                    <Download className="w-4 h-4 mr-1" /> Export P&amp;L CSV
                  </Button>
                  <Button variant="outline" size="sm" onClick={exportExpensesCSV} data-testid="export-expenses-csv">
                    <Download className="w-4 h-4 mr-1" /> Export Expenses CSV
                  </Button>
                </div>

                {/* Collected vs Billed Profit & Loss */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {[
                    {
                      key: "collected",
                      title: "Collected Revenue Basis",
                      subtitle: "Based on actual payments received in selected range",
                      data: profitLossReport?.collected || {},
                      taxLabel: "GST / Tax Collected",
                    },
                    {
                      key: "billed",
                      title: "Billed Revenue Basis",
                      subtitle: "Based on non-cancelled invoices generated in selected range",
                      data: profitLossReport?.billed || {},
                      taxLabel: "GST / Tax Billed",
                    },
                  ].map((panel) => {
                    const netProfit = Number(panel.data.net_profit || 0);
                    const isProfit = netProfit >= 0;
                    const opExp = Number(profitLossReport?.expenses?.total_operating_expenses || 0);
                    return (
                      <Card key={panel.key} data-testid={`pl-card-${panel.key}`}>
                        <CardHeader className="pb-2">
                          <CardTitle className="text-base">{panel.title}</CardTitle>
                          <p className="text-xs text-slate-500">{panel.subtitle}</p>
                        </CardHeader>
                        <CardContent className="space-y-2.5 text-sm">
                          <div className="flex justify-between py-1 border-b border-slate-100">
                            <span className="text-slate-600">Gross Revenue ({panel.data.invoice_count || 0} invoices)</span>
                            <span className="font-medium text-slate-900 tabular-nums">{formatINR(panel.data.gross_revenue)}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-slate-100">
                            <span className="text-slate-500">Less: {panel.taxLabel}</span>
                            <span className="text-slate-600 tabular-nums">- {formatINR(panel.data.tax_collected ?? panel.data.tax_billed)}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-slate-100">
                            <span className="font-medium text-slate-700">Net Revenue (Excl. GST)</span>
                            <span className="font-semibold text-slate-900 tabular-nums">{formatINR(panel.data.net_revenue_excl_gst)}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-slate-100">
                            <span className="text-slate-600">Less: Plan Buying Cost (COGS)</span>
                            <span className="text-amber-700 font-medium tabular-nums">- {formatINR(panel.data.plan_buying_cost)}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-slate-100">
                            <span className="font-medium text-slate-700">Gross Profit</span>
                            <span className="font-semibold text-slate-900 tabular-nums">{formatINR(panel.data.gross_profit)}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-slate-100">
                            <span className="text-slate-600">Less: Operating Expenses</span>
                            <span className="text-rose-700 font-medium tabular-nums">- {formatINR(opExp)}</span>
                          </div>
                          <div className={`flex justify-between items-center p-2.5 rounded-lg ${isProfit ? "bg-emerald-50 text-emerald-900" : "bg-rose-50 text-rose-900"}`}>
                            <div>
                              <span className="font-semibold">Net {isProfit ? "Profit" : "Loss"}</span>
                              <span className="text-xs ml-2 opacity-80">({panel.data.net_margin_pct || 0}% margin)</span>
                            </div>
                            <span className="text-lg font-bold tabular-nums">{formatINR(netProfit)}</span>
                          </div>
                        </CardContent>
                      </Card>
                    );
                  })}
                </div>

                {/* Expense Category Breakdown */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  <Card className="kpi-card">
                    <p className="kpi-value">{formatINR(profitLossReport?.expenses?.total_operating_expenses)}</p>
                    <p className="kpi-label">Total Operating Expenses</p>
                  </Card>
                  <Card className="kpi-card">
                    <p className="kpi-value">{formatINR(profitLossReport?.expenses?.daily_expense)}</p>
                    <p className="kpi-label">Daily Expenses</p>
                  </Card>
                  <Card className="kpi-card">
                    <p className="kpi-value">{formatINR(profitLossReport?.expenses?.material_cost)}</p>
                    <p className="kpi-label">Material Costs</p>
                  </Card>
                  <Card className="kpi-card">
                    <p className="kpi-value">{formatINR(profitLossReport?.expenses?.salary)}</p>
                    <p className="kpi-label">Staff Salaries</p>
                  </Card>
                </div>

                {/* Itemized Expense Breakdown Table */}
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">Expenses in Selected Period ({(profitLossReport?.expenses?.items || []).length})</CardTitle>
                  </CardHeader>
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead className="bg-slate-50 border-b">
                        <tr>
                          <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase">Date</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase">Category</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase">Title</th>
                          <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase">Mode</th>
                          <th className="px-4 py-3 text-right text-xs font-semibold text-slate-500 uppercase">Amount</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(profitLossReport?.expenses?.items || []).length === 0 ? (
                          <tr>
                            <td colSpan={5} className="text-center py-8 text-slate-500 text-sm">
                              No expenses recorded for this date range
                            </td>
                          </tr>
                        ) : (
                          (profitLossReport?.expenses?.items || []).map((exp) => (
                            <tr key={exp.id} className="hover:bg-slate-50/50">
                              <td className="px-4 py-2.5 text-sm text-slate-600">{exp.expense_date ? formatDate(exp.expense_date) : "—"}</td>
                              <td className="px-4 py-2.5 text-xs font-medium text-slate-700">{EXPENSE_CAT_LABELS[exp.category] || exp.category}</td>
                              <td className="px-4 py-2.5 text-sm font-medium text-slate-900">{exp.title}</td>
                              <td className="px-4 py-2.5 text-xs capitalize text-slate-500">{(exp.payment_mode || "cash").replace(/_/g, " ")}</td>
                              <td className="px-4 py-2.5 text-sm text-right font-semibold text-slate-900">{formatINR(exp.amount)}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </TabsContent>
            )}

            {/* GST Tab */}
            <TabsContent value="gst" className="space-y-4">
              <div className="flex justify-end">
                <Button variant="outline" size="sm" onClick={exportGSTCSV} data-testid="export-gst-csv">
                  <Download className="w-4 h-4 mr-1" /> Export GST CSV
                </Button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                <Card className="kpi-card">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-blue-100 rounded-lg flex items-center justify-center">
                      <IndianRupee className="w-6 h-6 text-blue-600" />
                    </div>
                    <div>
                      <p className="kpi-value">₹{(gstReport?.total_taxable_amount || 0).toLocaleString('en-IN')}</p>
                      <p className="kpi-label">Taxable Amount</p>
                    </div>
                  </div>
                </Card>

                <Card className="kpi-card">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-emerald-100 rounded-lg flex items-center justify-center">
                      <TrendingUp className="w-6 h-6 text-emerald-600" />
                    </div>
                    <div>
                      <p className="kpi-value">₹{(gstReport?.total_gst_collected || 0).toLocaleString('en-IN')}</p>
                      <p className="kpi-label">Total GST</p>
                    </div>
                  </div>
                </Card>

                <Card className="kpi-card">
                  <div>
                    <p className="kpi-value">₹{(gstReport?.cgst || 0).toLocaleString('en-IN')}</p>
                    <p className="kpi-label">CGST (9%)</p>
                  </div>
                </Card>

                <Card className="kpi-card">
                  <div>
                    <p className="kpi-value">₹{(gstReport?.sgst || 0).toLocaleString('en-IN')}</p>
                    <p className="kpi-label">SGST (9%)</p>
                  </div>
                </Card>
              </div>
            </TabsContent>

            {/* Pending & Overdue Tab */}
            <TabsContent value="pending" className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <Card className="kpi-card border-amber-200 bg-amber-50/50">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-amber-100 rounded-lg flex items-center justify-center">
                      <FileText className="w-6 h-6 text-amber-600" />
                    </div>
                    <div>
                      <p className="kpi-value text-amber-900">{pendingReport?.pending_count || 0}</p>
                      <p className="kpi-label text-amber-700">Pending Invoices</p>
                      <p className="text-sm font-medium text-amber-800 mt-1">
                        ₹{(pendingReport?.pending_amount || 0).toLocaleString('en-IN')}
                      </p>
                    </div>
                  </div>
                </Card>

                <Card className="kpi-card border-red-200 bg-red-50/50">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-red-100 rounded-lg flex items-center justify-center">
                      <AlertTriangle className="w-6 h-6 text-red-600" />
                    </div>
                    <div>
                      <p className="kpi-value text-red-900">{pendingReport?.overdue_count || 0}</p>
                      <p className="kpi-label text-red-700">Overdue Invoices</p>
                      <p className="text-sm font-medium text-red-800 mt-1">
                        ₹{(pendingReport?.overdue_amount || 0).toLocaleString('en-IN')}
                      </p>
                    </div>
                  </div>
                </Card>
              </div>
            </TabsContent>

            {/* Recent Invoices Tab */}
            <TabsContent value="invoices" className="space-y-4">
              {/* Filters & Search */}
              <div className="flex flex-wrap items-center gap-3">
                <form onSubmit={handleInvoiceSearch} className="flex items-center gap-2 flex-1 min-w-[200px] max-w-sm">
                  <div className="relative flex-1">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                    <Input
                      placeholder="Search invoice # or subscriber..."
                      value={invoiceSearch}
                      onChange={(e) => setInvoiceSearch(e.target.value)}
                      className="pl-9"
                      data-testid="invoice-search"
                    />
                  </div>
                  <Button type="submit" size="sm" variant="outline" data-testid="invoice-search-btn">
                    Search
                  </Button>
                </form>

                <Select value={invoiceStatus} onValueChange={(v) => { setInvoiceStatus(v); setInvoicePage(1); }}>
                  <SelectTrigger className="w-[150px]" data-testid="invoice-status-filter">
                    <SelectValue placeholder="All Status" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Status</SelectItem>
                    <SelectItem value="paid">Paid</SelectItem>
                    <SelectItem value="pending">Pending</SelectItem>
                    <SelectItem value="overdue">Overdue</SelectItem>
                    <SelectItem value="cancelled">Cancelled</SelectItem>
                  </SelectContent>
                </Select>

                <div className="ml-auto text-sm text-slate-500">
                  {invoiceTotal} invoice{invoiceTotal !== 1 ? "s" : ""} found
                </div>
              </div>

              {/* Invoice Table */}
              <Card>
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead className="bg-slate-50 border-b">
                      <tr>
                        <SortHeader field="invoice_number" label="Invoice #" />
                        <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">Subscriber</th>
                        <SortHeader field="final_amount" label="Amount" />
                        <SortHeader field="tax_amount" label="Tax" />
                        <SortHeader field="status" label="Status" />
                        <SortHeader field="due_date" label="Due Date" />
                        <SortHeader field="created_at" label="Created" />
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {invoiceLoading ? (
                        <tr>
                          <td colSpan={7} className="text-center py-12">
                            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-slate-900 mx-auto"></div>
                            <p className="text-sm text-slate-500 mt-2">Loading invoices...</p>
                          </td>
                        </tr>
                      ) : recentInvoices.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="text-center py-12 text-slate-500">
                            <FileText className="w-10 h-10 mx-auto mb-2 text-slate-300" />
                            No invoices found for the selected criteria
                          </td>
                        </tr>
                      ) : (
                        recentInvoices.map((inv) => (
                          <tr key={inv.id} className="hover:bg-slate-50/50 transition-colors">
                            <td className="px-4 py-3">
                              <span className="font-mono text-sm font-medium text-slate-900">{inv.invoice_number}</span>
                            </td>
                            <td className="px-4 py-3">
                              <span className="text-sm text-slate-700">{inv.subscriber_name}</span>
                            </td>
                            <td className="px-4 py-3">
                              <span className="font-semibold text-slate-900">₹{(inv.final_amount || 0).toLocaleString('en-IN')}</span>
                            </td>
                            <td className="px-4 py-3">
                              <span className="text-sm text-slate-500">₹{(inv.tax_amount || 0).toLocaleString('en-IN')}</span>
                            </td>
                            <td className="px-4 py-3">
                              {statusBadge(inv.status)}
                            </td>
                            <td className="px-4 py-3 text-sm text-slate-600">
                              {inv.due_date ? formatDate(inv.due_date) : "—"}
                            </td>
                            <td className="px-4 py-3 text-sm text-slate-500">
                              {inv.created_at ? formatDate(inv.created_at) : "—"}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>

                {/* Pagination */}
                {invoiceTotalPages > 1 && (
                  <div className="flex items-center justify-between px-4 py-3 border-t bg-slate-50/50">
                    <div className="text-sm text-slate-600">
                      Page {invoicePage} of {invoiceTotalPages}
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={invoicePage <= 1}
                        onClick={() => fetchRecentInvoices(invoicePage - 1)}
                      >
                        <ChevronLeft className="w-4 h-4 mr-1" /> Previous
                      </Button>
                      {/* Page number buttons (show max 5) */}
                      {Array.from({ length: Math.min(5, invoiceTotalPages) }, (_, i) => {
                        let pageNum;
                        if (invoiceTotalPages <= 5) {
                          pageNum = i + 1;
                        } else if (invoicePage <= 3) {
                          pageNum = i + 1;
                        } else if (invoicePage >= invoiceTotalPages - 2) {
                          pageNum = invoiceTotalPages - 4 + i;
                        } else {
                          pageNum = invoicePage - 2 + i;
                        }
                        return (
                          <Button
                            key={pageNum}
                            variant={invoicePage === pageNum ? "default" : "outline"}
                            size="sm"
                            className="w-8 h-8 p-0"
                            onClick={() => fetchRecentInvoices(pageNum)}
                          >
                            {pageNum}
                          </Button>
                        );
                      })}
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={invoicePage >= invoiceTotalPages}
                        onClick={() => fetchRecentInvoices(invoicePage + 1)}
                      >
                        Next <ChevronRight className="w-4 h-4 ml-1" />
                      </Button>
                    </div>
                  </div>
                )}
              </Card>
            </TabsContent>
          </Tabs>
        )}
      </div>
    </OperatorLayout>
  );
};

export default OperatorReports;
