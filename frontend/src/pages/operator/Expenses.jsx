import { useState, useEffect, useCallback } from "react";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Card, CardContent } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Textarea } from "../../components/ui/textarea";
import { Badge } from "../../components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../../components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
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
  Plus,
  Pencil,
  Trash2,
  Receipt,
  Package,
  Users,
  Wallet,
  Search,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { formatDate } from "../../utils/dateFormat";
import {
  DEFAULT_PAGE_SIZE,
  PaginationControls,
  SortableAmountHead,
} from "../../components/ListControls";

const CATEGORY_META = {
  daily_expense: { label: "Daily Expense", badge: "bg-blue-50 text-blue-700 border-blue-200" },
  material_cost: { label: "Material Cost", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  salary: { label: "Staff Salary", badge: "bg-purple-50 text-purple-700 border-purple-200" },
};

const PAYMENT_MODES = [
  { value: "cash", label: "Cash" },
  { value: "upi", label: "UPI" },
  { value: "bank_transfer", label: "Bank Transfer" },
  { value: "card", label: "Card" },
  { value: "other", label: "Other" },
];

const formatCurrency = (v) =>
  `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const todayYMD = () => new Date().toISOString().slice(0, 10);
const monthStartYMD = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
};

const OperatorExpenses = () => {
  const { authAxios, user } = useAuth();
  const isStaff = user?.role === "staff";
  const canManageExpenses = !isStaff || (user?.permissions || []).includes("manage_expenses");

  const [expenses, setExpenses] = useState([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState({ daily_expense: 0, material_cost: 0, salary: 0, total: 0 });
  const [dashboardStats, setDashboardStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [startDate, setStartDate] = useState(monthStartYMD());
  const [endDate, setEndDate] = useState(todayYMD());
  const [page, setPage] = useState(1);
  const [sortConfig, setSortConfig] = useState({ field: "expense_date", order: "desc" });

  const [showDialog, setShowDialog] = useState(false);
  const [editingExpense, setEditingExpense] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formData, setFormData] = useState({
    category: "daily_expense",
    title: "",
    amount: "",
    expense_date: todayYMD(),
    payment_mode: "cash",
    notes: "",
  });

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [search]);

  useEffect(() => {
    authAxios.get("/operator/dashboard").then((res) => setDashboardStats(res.data)).catch(() => {});
  }, [authAxios]);

  const fetchExpenses = useCallback(async () => {
    if (!canManageExpenses) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const params = new URLSearchParams({
        page: String(page),
        limit: String(DEFAULT_PAGE_SIZE),
        sort_by: sortConfig.field,
        sort_order: sortConfig.order,
      });
      if (categoryFilter && categoryFilter !== "all") params.set("category", categoryFilter);
      if (startDate) params.set("start_date", startDate);
      if (endDate) params.set("end_date", endDate);
      if (debouncedSearch.trim()) params.set("search", debouncedSearch.trim());

      const res = await authAxios.get(`/operator/expenses?${params.toString()}`);
      setExpenses(res.data.expenses || []);
      setTotal(res.data.total || 0);
      setSummary(res.data.summary || { daily_expense: 0, material_cost: 0, salary: 0, total: 0 });
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to load expenses");
    } finally {
      setLoading(false);
    }
  }, [authAxios, canManageExpenses, page, sortConfig, categoryFilter, startDate, endDate, debouncedSearch]);

  useEffect(() => {
    fetchExpenses();
  }, [fetchExpenses]);

  const handleSort = (field) => {
    setSortConfig((prev) => ({
      field,
      order: prev.field === field && prev.order === "desc" ? "asc" : "desc",
    }));
    setPage(1);
  };

  const resetForm = () => {
    setEditingExpense(null);
    setFormData({
      category: "daily_expense",
      title: "",
      amount: "",
      expense_date: todayYMD(),
      payment_mode: "cash",
      notes: "",
    });
  };

  const openEdit = (exp) => {
    setEditingExpense(exp);
    setFormData({
      category: exp.category,
      title: exp.title,
      amount: String(exp.amount ?? ""),
      expense_date: exp.expense_date || todayYMD(),
      payment_mode: exp.payment_mode || "cash",
      notes: exp.notes || "",
    });
    setShowDialog(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const numericAmount = parseFloat(formData.amount);
    if (!formData.title.trim()) {
      toast.error("Please enter an expense title");
      return;
    }
    if (!Number.isFinite(numericAmount) || numericAmount <= 0) {
      toast.error("Amount must be greater than 0");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        ...formData,
        title: formData.title.trim(),
        amount: numericAmount,
        notes: formData.notes?.trim() || null,
      };
      if (editingExpense) {
        await authAxios.put(`/operator/expenses/${editingExpense.id}`, payload);
        toast.success("Expense updated");
      } else {
        await authAxios.post("/operator/expenses", payload);
        toast.success("Expense added");
      }
      setShowDialog(false);
      resetForm();
      fetchExpenses();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to save expense");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    if (!confirm("Delete this expense entry?")) return;
    try {
      await authAxios.delete(`/operator/expenses/${id}`);
      toast.success("Expense deleted");
      fetchExpenses();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to delete expense");
    }
  };

  const isReadOnly = dashboardStats?.is_read_only;

  if (!canManageExpenses) {
    return (
      <OperatorLayout title="Expenses" isReadOnly={isReadOnly}>
        <Card className="p-8 text-center max-w-lg mx-auto mt-8">
          <ShieldAlert className="w-10 h-10 mx-auto mb-3 text-amber-500" />
          <h2 className="text-lg font-semibold text-slate-900">Access Restricted</h2>
          <p className="text-sm text-slate-500 mt-1">
            You need the <strong>Manage Expenses</strong> permission to view or add expenses. Contact your operator to enable it.
          </p>
        </Card>
      </OperatorLayout>
    );
  }

  return (
    <OperatorLayout title="Expenses" isReadOnly={isReadOnly}>
      <div className="space-y-6 animate-fade-in">
        {/* Toolbar */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2 flex-1 min-w-0">
            <div className="relative flex-1 min-w-[200px] max-w-sm">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <Input
                placeholder="Search title, notes..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-10"
                data-testid="search-expenses"
              />
            </div>
            <Select value={categoryFilter} onValueChange={(v) => { setCategoryFilter(v); setPage(1); }}>
              <SelectTrigger className="w-full sm:w-[170px]" data-testid="expense-category-filter">
                <SelectValue placeholder="All Categories" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Categories</SelectItem>
                <SelectItem value="daily_expense">Daily Expenses</SelectItem>
                <SelectItem value="material_cost">Material Costs</SelectItem>
                {!isStaff && <SelectItem value="salary">Staff Salaries</SelectItem>}
              </SelectContent>
            </Select>
            <Input
              type="date"
              value={startDate}
              onChange={(e) => { setStartDate(e.target.value); setPage(1); }}
              className="w-[145px]"
              data-testid="expense-start-date"
            />
            <Input
              type="date"
              value={endDate}
              onChange={(e) => { setEndDate(e.target.value); setPage(1); }}
              className="w-[145px]"
              data-testid="expense-end-date"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={fetchExpenses} disabled={loading} className="gap-1.5">
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button
              onClick={() => { resetForm(); setShowDialog(true); }}
              disabled={isReadOnly}
              data-testid="add-expense-btn"
            >
              <Plus className="w-4 h-4 mr-2" />
              Add Expense
            </Button>
          </div>
        </div>

        {/* Summary Cards */}
        <div className={`grid grid-cols-1 sm:grid-cols-2 ${isStaff ? "lg:grid-cols-3" : "lg:grid-cols-4"} gap-4`}>
          <Card className="kpi-card card-hover" data-testid="expense-total-card">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-slate-100 text-slate-700 rounded-lg flex items-center justify-center shrink-0">
                <Wallet className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value truncate">{formatCurrency(summary.total)}</p>
                <p className="kpi-label">Total Expenses</p>
              </div>
            </div>
          </Card>
          <Card className="kpi-card card-hover" data-testid="expense-daily-card">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-lg flex items-center justify-center shrink-0">
                <Receipt className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value truncate">{formatCurrency(summary.daily_expense)}</p>
                <p className="kpi-label">Daily Expenses</p>
              </div>
            </div>
          </Card>
          <Card className="kpi-card card-hover" data-testid="expense-material-card">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-amber-50 text-amber-600 rounded-lg flex items-center justify-center shrink-0">
                <Package className="w-6 h-6" />
              </div>
              <div className="min-w-0">
                <p className="kpi-value truncate">{formatCurrency(summary.material_cost)}</p>
                <p className="kpi-label">Material Costs</p>
              </div>
            </div>
          </Card>
          {!isStaff && (
            <Card className="kpi-card card-hover" data-testid="expense-salary-card">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 bg-purple-50 text-purple-600 rounded-lg flex items-center justify-center shrink-0">
                  <Users className="w-6 h-6" />
                </div>
                <div className="min-w-0">
                  <p className="kpi-value truncate">{formatCurrency(summary.salary)}</p>
                  <p className="kpi-label">Staff Salaries</p>
                </div>
              </div>
            </Card>
          )}
        </div>

        {/* Expenses Table */}
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <SortableAmountHead
                      label="Date"
                      field="expense_date"
                      sortConfig={sortConfig}
                      onSort={handleSort}
                    />
                    <TableHead>Category</TableHead>
                    <TableHead>Title / Notes</TableHead>
                    <TableHead>Payment Mode</TableHead>
                    <TableHead>Logged By</TableHead>
                    <SortableAmountHead
                      align="right"
                      label="Amount"
                      field="amount"
                      sortConfig={sortConfig}
                      onSort={handleSort}
                    />
                    <TableHead className="w-[100px] text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {loading ? (
                    <TableRow>
                      <TableCell colSpan={7} className="text-center py-12 text-slate-400">
                        <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2" />
                        Loading expenses...
                      </TableCell>
                    </TableRow>
                  ) : expenses.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={7} className="text-center py-12 text-slate-400">
                        <Receipt className="w-10 h-10 mx-auto mb-3 opacity-30" />
                        <p className="font-medium text-slate-600">No expenses found</p>
                        <p className="text-sm mt-1">Add daily expenses or material costs for the selected date range.</p>
                      </TableCell>
                    </TableRow>
                  ) : (
                    expenses.map((exp) => {
                      const meta = CATEGORY_META[exp.category] || { label: exp.category, badge: "bg-slate-100 text-slate-700" };
                      return (
                        <TableRow key={exp.id} data-testid={`expense-row-${exp.id}`}>
                          <TableCell className="whitespace-nowrap text-slate-600">
                            {exp.expense_date ? formatDate(exp.expense_date) : "—"}
                          </TableCell>
                          <TableCell>
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <Badge variant="outline" className={meta.badge}>
                                {meta.label}
                              </Badge>
                              {exp.is_auto_salary && (
                                <span className="text-[10px] bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded">
                                  Auto Monthly
                                </span>
                              )}
                            </div>
                          </TableCell>
                          <TableCell>
                            <p className="font-medium text-slate-900">{exp.title}</p>
                            {exp.notes && <p className="text-xs text-slate-500 truncate max-w-xs">{exp.notes}</p>}
                          </TableCell>
                          <TableCell className="capitalize text-sm text-slate-600">
                            {(exp.payment_mode || "cash").replace(/_/g, " ")}
                          </TableCell>
                          <TableCell className="text-xs text-slate-500">
                            {exp.created_by_name || "—"}
                          </TableCell>
                          <TableCell className="text-right font-semibold text-slate-900">
                            {formatCurrency(exp.amount)}
                          </TableCell>
                          <TableCell className="text-right">
                            <div className="flex justify-end gap-1">
                              <Button
                                variant="ghost"
                                size="icon"
                                className="text-blue-600 hover:text-blue-700 hover:bg-blue-50"
                                onClick={() => openEdit(exp)}
                                disabled={isReadOnly}
                                title="Edit expense"
                              >
                                <Pencil className="w-4 h-4" />
                              </Button>
                              {!isStaff && (
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  className="text-red-600 hover:text-red-700 hover:bg-red-50"
                                  onClick={() => handleDelete(exp.id)}
                                  disabled={isReadOnly}
                                  title="Delete expense"
                                >
                                  <Trash2 className="w-4 h-4" />
                                </Button>
                              )}
                            </div>
                          </TableCell>
                        </TableRow>
                      );
                    })
                  )}
                </TableBody>
              </Table>
            </div>
            <PaginationControls
              currentPage={page}
              totalItems={total}
              pageSize={DEFAULT_PAGE_SIZE}
              onPageChange={setPage}
              itemLabel="expenses"
            />
          </CardContent>
        </Card>

        {/* Add/Edit Dialog */}
        <Dialog open={showDialog} onOpenChange={setShowDialog}>
          <DialogContent className="max-w-md">
            <DialogHeader>
              <DialogTitle>{editingExpense ? "Edit Expense" : "Add Expense"}</DialogTitle>
              <DialogDescription>
                Record daily operating costs or materials purchased.
              </DialogDescription>
            </DialogHeader>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-2">
                <Label>Category *</Label>
                <Select
                  value={formData.category}
                  onValueChange={(v) => setFormData((p) => ({ ...p, category: v }))}
                >
                  <SelectTrigger data-testid="expense-category-input">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="daily_expense">Daily Expense</SelectItem>
                    <SelectItem value="material_cost">Material Cost</SelectItem>
                    {!isStaff && <SelectItem value="salary">Staff Salary</SelectItem>}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Title / Description *</Label>
                <Input
                  value={formData.title}
                  onChange={(e) => setFormData((p) => ({ ...p, title: e.target.value }))}
                  placeholder="e.g., Fiber drop cable 500m, Fuel, Office tea"
                  required
                  data-testid="expense-title-input"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label>Amount (₹) *</Label>
                  <Input
                    type="number"
                    min="0.01"
                    step="0.01"
                    value={formData.amount}
                    onChange={(e) => setFormData((p) => ({ ...p, amount: e.target.value }))}
                    placeholder="500"
                    required
                    data-testid="expense-amount-input"
                  />
                </div>
                <div className="space-y-2">
                  <Label>Date *</Label>
                  <Input
                    type="date"
                    value={formData.expense_date}
                    onChange={(e) => setFormData((p) => ({ ...p, expense_date: e.target.value }))}
                    required
                    data-testid="expense-date-input"
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label>Payment Mode</Label>
                <Select
                  value={formData.payment_mode}
                  onValueChange={(v) => setFormData((p) => ({ ...p, payment_mode: v }))}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {PAYMENT_MODES.map((m) => (
                      <SelectItem key={m.value} value={m.value}>{m.label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Notes (Optional)</Label>
                <Textarea
                  rows={2}
                  value={formData.notes}
                  onChange={(e) => setFormData((p) => ({ ...p, notes: e.target.value }))}
                  placeholder="Vendor name, bill reference..."
                />
              </div>
              <div className="flex justify-end gap-2 pt-3 border-t">
                <Button type="button" variant="outline" onClick={() => { setShowDialog(false); resetForm(); }}>
                  Cancel
                </Button>
                <Button type="submit" disabled={saving} data-testid="save-expense-btn">
                  {saving ? "Saving..." : editingExpense ? "Update Expense" : "Save Expense"}
                </Button>
              </div>
            </form>
          </DialogContent>
        </Dialog>
      </div>
    </OperatorLayout>
  );
};

export default OperatorExpenses;
