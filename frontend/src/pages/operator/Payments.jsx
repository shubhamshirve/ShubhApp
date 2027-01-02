import { useState, useEffect, useRef, useCallback } from "react";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Card, CardContent } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "../../components/ui/dropdown-menu";
import { toast } from "sonner";
import {
  Search,
  Download,
  Printer,
  RefreshCw,
  ChevronDown,
  BadgeDollarSign,
  TrendingUp,
  CreditCard,
  Users,
} from "lucide-react";
import * as XLSX from "xlsx";
import { formatDate, formatDateTime } from "../../utils/dateFormat";
import {
  DEFAULT_PAGE_SIZE,
  PaginationControls,
  SortableAmountHead,
} from "../../components/ListControls";

// Payment mode labels
const MODE_LABELS = {
  cash: "Cash",
  online: "Online",
  upi: "UPI",
  own_upi: "Own UPI",
  bank_transfer: "Bank Transfer",
  cheque: "Cheque",
  card: "Card",
  neft: "NEFT",
  rtgs: "RTGS",
  imps: "IMPS",
  razorpay: "Razorpay",
  cashfree: "Cashfree",
  phonepe: "PhonePe",
  stripe: "Stripe",
  other: "Other",
};

const formatCurrency = (v) =>
  `₹${Number(v || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const StatusBadge = ({ status }) => {
  if (status === "paid")
    return (
      <Badge className="bg-emerald-100 text-emerald-700 border-emerald-200 font-medium text-xs">
        Paid
      </Badge>
    );
  if (status === "partial")
    return (
      <Badge className="bg-amber-100 text-amber-700 border-amber-200 font-medium text-xs">
        Partial
      </Badge>
    );
  return <Badge variant="outline">{status}</Badge>;
};

export default function OperatorPayments() {
  const { authAxios } = useAuth();
  const [payments, setPayments] = useState([]);
  const [total, setTotal] = useState(0);
  const [serverTotalCollected, setServerTotalCollected] = useState(null);
  const [serverUniqueSubscribers, setServerUniqueSubscribers] = useState(null);
  const [serverTopMode, setServerTopMode] = useState(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [page, setPage] = useState(1);
  const [sortConfig, setSortConfig] = useState({ field: "paid_at", order: "desc" });
  const printRef = useRef(null);

  // Debounce search
  useEffect(() => {
    const t = setTimeout(() => { setDebouncedSearch(search); setPage(1); }, 350);
    return () => clearTimeout(t);
  }, [search]);

  const fetchPayments = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        skip: String((page - 1) * DEFAULT_PAGE_SIZE),
        limit: String(DEFAULT_PAGE_SIZE),
        sort_by: sortConfig.field,
        sort_order: sortConfig.order,
      });
      if (debouncedSearch) params.set("search", debouncedSearch);
      const res = await authAxios.get(`/operator/payments?${params}`);
      setPayments(res.data.payments || []);
      setTotal(res.data.total || 0);
      setServerTotalCollected(
        typeof res.data.total_collected === "number" ? res.data.total_collected : null
      );
      setServerUniqueSubscribers(
        typeof res.data.unique_subscribers === "number" ? res.data.unique_subscribers : null
      );
      setServerTopMode(res.data.top_mode || null);
    } catch (err) {
      toast.error("Failed to load payments");
    } finally {
      setLoading(false);
    }
  }, [authAxios, debouncedSearch, page, sortConfig]);

  const handleSortAmount = (field) => {
    setSortConfig((prev) => ({
      field,
      order: prev.field === field && prev.order === "desc" ? "asc" : "desc",
    }));
    setPage(1);
  };

  useEffect(() => {
    fetchPayments();
  }, [fetchPayments]);

  // ── Stats ──────────────────────────────────────────────────────────────────
  const clientTotalAmount = payments.reduce((s, p) => s + (p.amount_paid || 0), 0);
  const totalAmount = serverTotalCollected !== null ? serverTotalCollected : clientTotalAmount;
  const uniqueSubscribers =
    serverUniqueSubscribers !== null
      ? serverUniqueSubscribers
      : new Set(payments.map((p) => p.subscriber_id)).size;
  const modesCount = payments.reduce((acc, p) => {
    const m = p.payment_mode || "unknown";
    acc[m] = (acc[m] || 0) + 1;
    return acc;
  }, {});
  const topMode =
    serverTopMode || Object.entries(modesCount).sort((a, b) => b[1] - a[1])[0]?.[0] || "—";

  // ── Export ─────────────────────────────────────────────────────────────────
  const buildExportRows = (rows) => rows.map((p, i) => ({
    "#": i + 1,
    "Invoice No.": p.invoice_number || "—",
    "Subscriber": p.subscriber_name || "—",
    "Invoice Amount": p.amount || 0,
    "Amount Paid": p.amount_paid || 0,
    "Payment Mode": MODE_LABELS[p.payment_mode] || p.payment_mode || "—",
    "Payment ID": p.payment_id || "—",
    "Paid On": p.paid_at ? formatDate(p.paid_at) : "—",
    "Invoice Date": p.created_at ? formatDate(p.created_at) : "—",
    "Status": p.status === "paid" ? "Paid" : "Partial",
  }));

  const fetchAllForExport = async () => {
    const params = new URLSearchParams({
      skip: "0",
      limit: "10000",
      sort_by: sortConfig.field,
      sort_order: sortConfig.order,
    });
    if (debouncedSearch) params.set("search", debouncedSearch);
    const res = await authAxios.get(`/operator/payments?${params}`);
    return res.data.payments || [];
  };

  const handleExportXLSX = async () => {
    try {
      const all = await fetchAllForExport();
      const ws = XLSX.utils.json_to_sheet(buildExportRows(all));
      const wb = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(wb, ws, "Payments");
      XLSX.writeFile(wb, `payments_${new Date().toISOString().slice(0, 10)}.xlsx`);
      toast.success("Exported as XLSX");
    } catch {
      toast.error("Export failed");
    }
  };

  const handleExportCSV = async () => {
    try {
      const all = await fetchAllForExport();
      const ws = XLSX.utils.json_to_sheet(buildExportRows(all));
      const csv = XLSX.utils.sheet_to_csv(ws);
      const blob = new Blob([csv], { type: "text/csv" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `payments_${new Date().toISOString().slice(0, 10)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success("Exported as CSV");
    } catch {
      toast.error("Export failed");
    }
  };

  const handlePrint = () => {
    const printContent = printRef.current?.innerHTML;
    if (!printContent) return;
    const win = window.open("", "_blank");
    win.document.write(`
      <!DOCTYPE html>
      <html>
        <head>
          <title>Payments Report</title>
          <style>
            body { font-family: Arial, sans-serif; font-size: 12px; margin: 20px; color: #111; }
            h2 { color: #0a4d7a; margin-bottom: 4px; }
            p.sub { color: #666; margin-bottom: 16px; font-size: 11px; }
            table { width: 100%; border-collapse: collapse; }
            th { background: #0a4d7a; color: #fff; padding: 6px 8px; text-align: left; font-size: 11px; }
            td { padding: 5px 8px; border-bottom: 1px solid #e2e8f0; font-size: 11px; }
            tr:nth-child(even) td { background: #f8fafc; }
            .text-right { text-align: right; }
            .badge-paid { background: #d1fae5; color: #065f46; padding: 1px 6px; border-radius: 4px; }
            .badge-partial { background: #fef3c7; color: #92400e; padding: 1px 6px; border-radius: 4px; }
            .footer { margin-top: 20px; font-size: 10px; color: #666; border-top: 1px solid #e2e8f0; padding-top: 8px; }
          </style>
        </head>
        <body>
          <h2>Payments Report</h2>
          <p class="sub">Generated on ${formatDateTime(new Date())} &nbsp;|&nbsp; Total: ${total} payments</p>
          ${printContent}
          <p class="footer">Printed from E-Bill &mdash; ${window.location.origin}</p>
        </body>
      </html>
    `);
    win.document.close();
    win.focus();
    win.print();
    win.close();
  };

  return (
    <OperatorLayout title="Payments">
      <div className="space-y-6 animate-fade-in">
        {/* Toolbar */}
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
          <div className="relative flex-1 w-full max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <Input
              placeholder="Search by name, invoice no., mode..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-10"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={fetchPayments}
              disabled={loading}
              className="gap-1.5"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button
              variant="outline"
              onClick={handlePrint}
              className="gap-1.5"
            >
              <Printer className="w-4 h-4" />
              Print
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button className="gap-1.5">
                  <Download className="w-4 h-4" />
                  Export
                  <ChevronDown className="w-3.5 h-3.5" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onClick={handleExportXLSX}>
                  Export as XLSX
                </DropdownMenuItem>
                <DropdownMenuItem onClick={handleExportCSV}>
                  Export as CSV
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card className="kpi-card card-hover">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-emerald-50 text-emerald-600 rounded-lg flex items-center justify-center shrink-0">
                <BadgeDollarSign className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value truncate">{formatCurrency(totalAmount)}</p>
                <p className="kpi-label">Total Collected</p>
              </div>
            </div>
          </Card>
          <Card className="kpi-card card-hover">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-[#e6f0f7] text-[#0a4d7a] rounded-lg flex items-center justify-center shrink-0">
                <TrendingUp className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value">{total}</p>
                <p className="kpi-label">Total Payments</p>
              </div>
            </div>
          </Card>
          <Card className="kpi-card card-hover">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-slate-100 text-slate-700 rounded-lg flex items-center justify-center shrink-0">
                <Users className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value">{uniqueSubscribers}</p>
                <p className="kpi-label">Unique Subscribers</p>
              </div>
            </div>
          </Card>
          <Card className="kpi-card card-hover">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-amber-50 text-amber-600 rounded-lg flex items-center justify-center shrink-0">
                <CreditCard className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value capitalize truncate">
                  {MODE_LABELS[topMode] || topMode}
                </p>
                <p className="kpi-label">Top Mode</p>
              </div>
            </div>
          </Card>
        </div>

        {/* Table */}
        <Card>
          <CardContent className="p-0">
            <div ref={printRef} className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-10 text-center">#</TableHead>
                    <TableHead>Invoice No.</TableHead>
                    <TableHead>Subscriber</TableHead>
                    <SortableAmountHead
                      align="right"
                      label="Invoice Amt"
                      field="amount"
                      sortConfig={sortConfig}
                      onSort={handleSortAmount}
                    />
                    <SortableAmountHead
                      align="right"
                      label="Paid Amt"
                      field="amount_paid"
                      sortConfig={sortConfig}
                      onSort={handleSortAmount}
                    />
                    <TableHead>Mode</TableHead>
                    <TableHead>Payment ID</TableHead>
                    <TableHead>Paid On</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {loading ? (
                    <TableRow>
                      <TableCell colSpan={9} className="text-center py-12 text-slate-400">
                        <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2" />
                        Loading payments...
                      </TableCell>
                    </TableRow>
                  ) : payments.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={9} className="text-center py-16 text-slate-400">
                        <BadgeDollarSign className="w-10 h-10 mx-auto mb-3 opacity-30" />
                        <p className="font-medium text-slate-600">No payments found</p>
                        <p className="text-sm mt-1">
                          {search
                            ? "Try a different search term"
                            : "Payments will appear here once invoices are marked as paid"}
                        </p>
                      </TableCell>
                    </TableRow>
                  ) : (
                    payments.map((p, i) => (
                      <TableRow key={p.id}>
                        <TableCell className="text-center text-slate-400 text-xs">
                          {(page - 1) * DEFAULT_PAGE_SIZE + i + 1}
                        </TableCell>
                        <TableCell className="font-medium text-slate-900">
                          {p.invoice_number || `#${p.id?.slice(-6)}`}
                        </TableCell>
                        <TableCell className="font-medium text-slate-800">
                          {p.subscriber_name || "—"}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatCurrency(p.amount)}
                        </TableCell>
                        <TableCell className="text-right font-semibold text-emerald-700">
                          {formatCurrency(p.amount_paid)}
                        </TableCell>
                        <TableCell>
                          <span className="px-2 py-0.5 bg-slate-100 rounded text-slate-700 text-xs font-medium whitespace-nowrap">
                            {MODE_LABELS[p.payment_mode] || p.payment_mode || "—"}
                          </span>
                        </TableCell>
                        <TableCell className="text-xs text-slate-500 font-mono">
                          {p.payment_id || "—"}
                        </TableCell>
                        <TableCell className="text-slate-600 whitespace-nowrap">
                          {p.paid_at ? formatDate(p.paid_at) : "—"}
                        </TableCell>
                        <TableCell>
                          <StatusBadge status={p.status} />
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </div>
            <PaginationControls
              currentPage={page}
              totalItems={total}
              pageSize={DEFAULT_PAGE_SIZE}
              onPageChange={setPage}
              itemLabel="payments"
            />
          </CardContent>
        </Card>
      </div>
    </OperatorLayout>
  );
}
