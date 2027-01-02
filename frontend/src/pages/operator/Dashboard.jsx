import { useState, useEffect } from "react";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { toast } from "sonner";
import WelcomeModal from "../../components/WelcomeModal";
import { formatDate } from "../../utils/dateFormat";
import { hasPermission } from "../../utils/permissions";
import {
  Users,
  FileText,
  IndianRupee,
  Clock,
  AlertTriangle,
  CheckCircle,
  XCircle,
  TrendingUp,
  Eye,
  EyeOff,
  Calendar,
  Receipt,
  Package,
  Wallet,
} from "lucide-react";

const formatCurrency = (value) => `₹${Number(value || 0).toLocaleString("en-IN")}`;

const OperatorDashboard = () => {
  const { authAxios, user } = useAuth();
  const isStaff = user?.role === "staff";
  const canViewSubscribers = hasPermission(user, "view_subscribers");
  const canManageSubscribers = hasPermission(user, "manage_subscribers");
  const canViewInvoices = hasPermission(user, "view_invoices");
  const canManageInvoices = hasPermission(user, "manage_invoices");
  const canViewReports = hasPermission(user, "view_reports");
  const canManageExpenses = hasPermission(user, "manage_expenses");
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showRevenue, setShowRevenue] = useState(false);

  useEffect(() => {
    fetchDashboard();
  }, []);

  const fetchDashboard = async () => {
    try {
      const response = await authAxios.get("/operator/dashboard");
      setStats(response.data);
    } catch (error) {
      toast.error("Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <OperatorLayout title="Dashboard">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
        </div>
      </OperatorLayout>
    );
  }

  const subscriberCards = [
    {
      title: "Total Subscribers",
      value: stats?.total_subscribers || 0,
      icon: Users,
      color: "bg-slate-100 text-slate-700"
    },
    {
      title: "Active Subscribers",
      value: stats?.active_subscribers || 0,
      icon: CheckCircle,
      color: "bg-emerald-100 text-emerald-700"
    }
  ];

  const invoiceCards = [
    {
      title: "Total Invoices",
      value: stats?.total_invoices || 0,
      icon: FileText,
      color: "bg-blue-100 text-blue-700"
    },
    {
      title: "Pending",
      value: stats?.pending_invoices || 0,
      icon: Clock,
      color: "bg-amber-100 text-amber-700"
    },
    {
      title: "Overdue",
      value: stats?.overdue_invoices || 0,
      icon: AlertTriangle,
      color: "bg-red-100 text-red-700"
    },
    {
      title: "Paid",
      value: stats?.paid_invoices || 0,
      icon: CheckCircle,
      color: "bg-emerald-100 text-emerald-700"
    },
    {
      title: "Cancelled",
      value: stats?.cancelled_invoices || 0,
      icon: XCircle,
      color: "bg-slate-100 text-slate-600"
    }
  ];

  const monthlyValueCards = [
    {
      title: "Invoice Value This Month",
      value: formatCurrency(stats?.total_invoice_value_this_month),
      icon: FileText,
      color: "bg-[#e6f0f7] text-[#0a4d7a]"
    },
    {
      title: "Received This Month",
      value: formatCurrency(stats?.total_value_received_this_month),
      icon: IndianRupee,
      color: "bg-emerald-100 text-emerald-700"
    },
    {
      title: "Pending This Month",
      value: formatCurrency(stats?.total_value_pending_this_month),
      icon: Clock,
      color: "bg-amber-100 text-amber-700"
    },
    {
      title: "Total Pending Value",
      value: formatCurrency(stats?.total_pending_value),
      icon: AlertTriangle,
      color: "bg-rose-100 text-rose-700"
    }
  ];

  const expSummary = stats?.expenses_this_month || {};
  const expenseCards = [
    {
      title: "Total Expenses (This Month)",
      value: formatCurrency(expSummary.total),
      icon: Wallet,
      color: "bg-slate-100 text-slate-700"
    },
    {
      title: "Daily Expenses",
      value: formatCurrency(expSummary.daily_expense),
      icon: Receipt,
      color: "bg-blue-100 text-blue-700"
    },
    {
      title: "Material Costs",
      value: formatCurrency(expSummary.material_cost),
      icon: Package,
      color: "bg-amber-100 text-amber-700"
    },
    ...(!isStaff ? [{
      title: "Staff Salaries",
      value: formatCurrency(expSummary.salary),
      icon: Users,
      color: "bg-cyan-50 text-cyan-700"
    }] : [])
  ];

  return (
    <OperatorLayout title="Dashboard" isReadOnly={stats?.is_read_only}>
      <WelcomeModal />
      <div className="space-y-8 animate-fade-in">
        {/* Subscription Status */}
        {!isStaff && stats?.status === "trial" && (
          <Card className="bg-[#e6f0f7] border-[#0a4d7a]/20">
            <CardContent className="p-4">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 bg-white rounded-full flex items-center justify-center border border-[#0a4d7a]/15">
                  <Clock className="w-5 h-5 text-[#0a4d7a]" />
                </div>
                <div>
                  <p className="font-medium text-[#0a4d7a]">Trial Period Active</p>
                  <p className="text-sm text-[#475569]">
                    Your trial expires on {stats?.trial_ends_at ? formatDate(stats.trial_ends_at) : "N/A"}
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Revenue Card & Monthly Financials (Operator only — hidden from Staff) */}
        {!isStaff && (
          <>
            <Card className="bg-[#0a4d7a] border-[#073554] text-white shadow-sm">
              <CardContent className="p-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <p className="text-[#e6f0f7] text-sm mb-1">Invoice Revenue (Collected)</p>
                    <p
                      className="text-3xl sm:text-4xl font-bold font-heading tracking-tight tabular-nums"
                      data-testid={showRevenue ? "revenue-value-amount" : "revenue-value-masked"}
                    >
                      {showRevenue
                        ? `₹${Number(stats?.total_revenue || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                        : "₹ ••••••"}
                    </p>
                    <p className="text-[#e6f0f7]/80 text-xs mt-1">From paid &amp; partial subscriber invoices</p>
                  </div>
                  <div className="flex items-center gap-3 ml-auto">
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      data-testid="toggle-revenue-btn"
                      onClick={() => setShowRevenue((v) => !v)}
                      className="bg-white/15 hover:bg-white/25 text-white border border-white/20"
                    >
                      {showRevenue ? (
                        <>
                          <EyeOff className="w-4 h-4 mr-1.5" />
                          Hide Value
                        </>
                      ) : (
                        <>
                          <Eye className="w-4 h-4 mr-1.5" />
                          Show Value
                        </>
                      )}
                    </Button>
                    <div className="w-12 h-12 sm:w-14 sm:h-14 bg-white/10 rounded-xl flex items-center justify-center shrink-0">
                      <IndianRupee className="w-6 h-6 sm:w-7 sm:h-7" />
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>

            <section>
              <h2 className="text-lg font-heading font-semibold text-slate-900 mb-4">Monthly Value Snapshot</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
                {monthlyValueCards.map((card) => {
                  const Icon = card.icon;
                  return (
                    <Card key={card.title} className="kpi-card card-hover">
                      <div className={`w-10 h-10 rounded-lg ${card.color} flex items-center justify-center mb-3`}>
                        <Icon className="w-5 h-5" />
                      </div>
                      <p className="kpi-value text-2xl">{card.value}</p>
                      <p className="kpi-label">{card.title}</p>
                    </Card>
                  );
                })}
              </div>
            </section>

            {/* Monthly Estimates Section (Next 3 Months) */}
            <section data-testid="monthly-estimates-section">
              <div className="mb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <div>
                  <h2 className="text-lg font-heading font-semibold text-slate-900">Monthly Estimates</h2>
                  <p className="text-xs text-slate-500">
                    Total invoice value projected to be generated over the next 3 months from active subscriber plans
                  </p>
                </div>
                <p
                  data-testid="monthly-estimates-notice"
                  className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1 self-start sm:self-auto"
                >
                  Computed once daily — based on active users till yesterday night.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {(stats?.monthly_estimates || []).map((est) => (
                  <Card key={est.month} className="kpi-card card-hover" data-testid={`monthly-estimate-${est.month}`}>
                    <div className="flex items-center justify-between gap-2 mb-3">
                      <span className="text-xs font-semibold uppercase tracking-wider text-[#0a4d7a] bg-[#e6f0f7] px-2.5 py-1 rounded-full">
                        {est.label}
                      </span>
                      <div className="w-9 h-9 rounded-lg bg-[#e6f0f7] text-[#0a4d7a] flex items-center justify-center shrink-0">
                        <Calendar className="w-4 h-4" />
                      </div>
                    </div>
                    <p className="kpi-value text-2xl">{formatCurrency(est.estimated_value)}</p>
                    <p className="kpi-label">
                      Total Monthly Invoice Value ({est.invoice_count} {est.invoice_count === 1 ? "invoice" : "invoices"})
                    </p>
                  </Card>
                ))}
              </div>
            </section>
          </>
        )}

        {/* Subscribers Section */}
        {canViewSubscribers && (
          <section>
            <h2 className="text-lg font-heading font-semibold text-slate-900 mb-4">Subscribers</h2>
            <div className="grid grid-cols-2 gap-4">
              {subscriberCards.map((card) => {
                const Icon = card.icon;
                return (
                  <Card key={card.title} className="kpi-card card-hover" data-testid={`kpi-${card.title.toLowerCase().replace(/\s+/g, '-')}`}>
                    <div className="flex items-center gap-4">
                      <div className={`w-12 h-12 rounded-lg ${card.color} flex items-center justify-center`}>
                        <Icon className="w-6 h-6" />
                      </div>
                      <div>
                        <p className="kpi-value">{card.value}</p>
                        <p className="kpi-label">{card.title}</p>
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          </section>
        )}

        {/* Expenses This Month Section */}
        {canManageExpenses && (
          <section data-testid="dashboard-expenses-section">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-heading font-semibold text-slate-900">Expenses (This Month)</h2>
                <p className="text-xs text-slate-500">
                  Daily operating costs, materials purchased{!isStaff ? ", and monthly staff salaries" : ""}
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => window.location.href = '/operator/expenses'}
                data-testid="dashboard-manage-expenses-btn"
              >
                <Receipt className="w-4 h-4 mr-1.5" />
                Manage Expenses
              </Button>
            </div>
            <div className={`grid grid-cols-1 sm:grid-cols-2 ${isStaff ? "lg:grid-cols-3" : "lg:grid-cols-4"} gap-4`}>
              {expenseCards.map((card) => {
                const Icon = card.icon;
                return (
                  <Card key={card.title} className="kpi-card card-hover" data-testid={`expense-kpi-${card.title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`}>
                    <div className={`w-10 h-10 rounded-lg ${card.color} flex items-center justify-center mb-3`}>
                      <Icon className="w-5 h-5" />
                    </div>
                    <p className="kpi-value text-2xl">{card.value}</p>
                    <p className="kpi-label">{card.title}</p>
                  </Card>
                );
              })}
            </div>
          </section>
        )}

        {/* Invoices Section */}
        {canViewInvoices && (
          <section>
            <h2 className="text-lg font-heading font-semibold text-slate-900 mb-4">Invoices</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {invoiceCards.map((card) => {
                const Icon = card.icon;
                return (
                  <Card key={card.title} className="kpi-card card-hover" data-testid={`invoice-${card.title.toLowerCase()}`}>
                    <div className={`w-10 h-10 rounded-lg ${card.color} flex items-center justify-center mb-3`}>
                      <Icon className="w-5 h-5" />
                    </div>
                    <p className="kpi-value">{card.value}</p>
                    <p className="kpi-label">{card.title}</p>
                  </Card>
                );
              })}
            </div>
          </section>
        )}

        {/* Quick Actions */}
        {(!isStaff || canManageSubscribers || canManageInvoices || canViewReports || canManageExpenses) && (
          <section>
            <h2 className="text-lg font-heading font-semibold text-slate-900 mb-4">Quick Actions</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {canManageSubscribers && (
                <Card
                  className="p-4 hover:bg-slate-50 cursor-pointer transition-colors"
                  onClick={() => window.location.href = '/operator/subscribers'}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-[#e6f0f7] rounded-lg flex items-center justify-center">
                      <Users className="w-5 h-5 text-[#0a4d7a]" />
                    </div>
                    <div>
                      <p className="font-medium text-slate-900">Add Subscriber</p>
                      <p className="text-sm text-slate-500">Create a new subscriber</p>
                    </div>
                  </div>
                </Card>
              )}

              {canManageInvoices && (
                <Card
                  className="p-4 hover:bg-slate-50 cursor-pointer transition-colors"
                  onClick={() => window.location.href = '/operator/invoices'}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-emerald-100 rounded-lg flex items-center justify-center">
                      <FileText className="w-5 h-5 text-emerald-600" />
                    </div>
                    <div>
                      <p className="font-medium text-slate-900">Create Invoice</p>
                      <p className="text-sm text-slate-500">Generate a new invoice</p>
                    </div>
                  </div>
                </Card>
              )}

              {canViewReports && (
                <Card
                  className="p-4 hover:bg-slate-50 cursor-pointer transition-colors"
                  onClick={() => window.location.href = '/operator/reports'}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-slate-100 rounded-lg flex items-center justify-center">
                      <TrendingUp className="w-5 h-5 text-slate-700" />
                    </div>
                    <div>
                      <p className="font-medium text-slate-900">View Reports</p>
                      <p className="text-sm text-slate-500">Revenue & GST reports</p>
                    </div>
                  </div>
                </Card>
              )}
            </div>
          </section>
        )}

        {isStaff && !canViewSubscribers && !canViewInvoices && !canManageExpenses && !canViewReports && (
          <Card className="p-8 text-center">
            <p className="text-base font-medium text-slate-900">Welcome, {user?.name}</p>
            <p className="text-sm text-slate-500 mt-1">
              Use the sidebar links to open the modules assigned to your account.
            </p>
          </Card>
        )}
      </div>
    </OperatorLayout>
  );
};

export default OperatorDashboard;
