import { useState, useEffect, useCallback, useMemo } from "react";
import { useAuth } from "../../App";
import { OperatorLayout } from "../../components/Layout";
import { Card, CardContent } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "../../components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import { toast } from "sonner";
import { ClipboardList, Eye, RefreshCw, Search, Filter, X, Clock } from "lucide-react";
import { formatDateTime } from "../../utils/dateFormat";
import { DEFAULT_PAGE_SIZE, PaginationControls, paginateItems } from "../../components/ListControls";

const DEFAULT_ACTIONS = [
  "create", "update", "status_change", "delete", "payment",
  "upload", "reply", "login", "bulk_upload_completed", "bulk_upload_failed",
];
const ROLE_OPTIONS = ["operator", "staff", "admin", "system"];
const DEFAULT_MODULES = [
  "subscribers", "plans", "invoice", "invoices", "invoice_logo",
  "payments", "checkout", "staff", "announcements", "support_tickets",
  "settings", "notification",
];

const OperatorAuditLogs = () => {
  const { authAxios } = useAuth();
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedLog, setSelectedLog] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);

  // Filter state
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("all");
  const [role, setRole] = useState("all");
  const [module, setModule] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const buildQuery = useCallback((overrides = null) => {
    const f = overrides || { search, action, role, module, dateFrom, dateTo };
    const params = new URLSearchParams();
    params.set("limit", "500");
    if (f.search?.trim()) params.set("search", f.search.trim());
    if (f.action && f.action !== "all") params.set("action", f.action);
    if (f.role && f.role !== "all") params.set("role", f.role);
    if (f.module && f.module !== "all") params.set("module", f.module);
    if (f.dateFrom) params.set("date_from", f.dateFrom);
    if (f.dateTo) params.set("date_to", f.dateTo);
    return params.toString();
  }, [search, action, role, module, dateFrom, dateTo]);

  const fetchLogs = useCallback(async (overrides = null) => {
    setLoading(true);
    try {
      const qs = buildQuery(overrides);
      const res = await authAxios.get(`/operator/audit-logs?${qs}`);
      setLogs(Array.isArray(res.data) ? res.data : (res.data?.logs || []));
      setCurrentPage(1);
    } catch (error) {
      if (error.response?.status === 403) {
        toast.error("Audit Logs add-on is not enabled for your plan.");
      } else {
        toast.error("Failed to load audit logs");
      }
    } finally {
      setLoading(false);
    }
  }, [authAxios, buildQuery]);

  useEffect(() => {
    fetchLogs();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleApplyFilters = () => {
    fetchLogs();
  };

  const handleReset = () => {
    const cleared = { search: "", action: "all", role: "all", module: "all", dateFrom: "", dateTo: "" };
    setSearch("");
    setAction("all");
    setRole("all");
    setModule("all");
    setDateFrom("");
    setDateTo("");
    fetchLogs(cleared);
  };

  const actionOptions = useMemo(() => {
    const set = new Set(DEFAULT_ACTIONS);
    logs.forEach((l) => { if (l.action) set.add(l.action); });
    return Array.from(set);
  }, [logs]);

  const moduleOptions = useMemo(() => {
    const set = new Set(DEFAULT_MODULES);
    logs.forEach((l) => { if (l.module) set.add(l.module); });
    return Array.from(set);
  }, [logs]);

  const activeFilterCount = [
    search.trim(),
    action !== "all" && action,
    role !== "all" && role,
    module !== "all" && module,
    dateFrom,
    dateTo,
  ].filter(Boolean).length;

  const getActionBadge = (act) => {
    const colors = {
      create: "bg-emerald-100 text-emerald-700",
      update: "bg-blue-100 text-blue-700",
      status_change: "bg-indigo-100 text-indigo-700",
      delete: "bg-red-100 text-red-700",
      payment: "bg-purple-100 text-purple-700",
      reply: "bg-amber-100 text-amber-700",
      upload: "bg-cyan-100 text-cyan-700",
    };
    const cls = colors[act?.toLowerCase()] || "bg-slate-100 text-slate-700";
    return (
      <span className={`px-2 py-0.5 rounded-full text-xs font-medium capitalize ${cls}`}>
        {act?.replace(/_/g, " ")}
      </span>
    );
  };

  const { pagedItems, safePage } = paginateItems(logs, currentPage, DEFAULT_PAGE_SIZE);

  return (
    <OperatorLayout title="Audit Logs">
      <div className="space-y-4 animate-fade-in">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-slate-500 text-sm">Track all changes made in your operator account</p>
          <span className="text-xs text-slate-500 bg-slate-100 px-2.5 py-1 rounded-full">
            {logs.length} {logs.length === 1 ? "record" : "records"}
          </span>
        </div>

        {/* Auto-retention info */}
        <div className="flex items-center gap-2 rounded-lg border border-blue-200 bg-blue-50/70 px-4 py-2.5 text-xs text-blue-800">
          <Clock className="w-4 h-4 text-blue-600 shrink-0" />
          <span>
            Audit logs older than <strong>3 months</strong> are automatically deleted daily to keep the system fast and lightweight.
          </span>
        </div>

        {/* Filter Bar */}
        <Card>
          <CardContent className="p-4">
            <div className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div className="relative">
                  <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                  <Input
                    placeholder="Search user, action, module, IP…"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleApplyFilters()}
                    className="pl-9"
                    data-testid="audit-search-input"
                  />
                </div>

                <Select value={action} onValueChange={setAction}>
                  <SelectTrigger data-testid="audit-action-filter">
                    <SelectValue placeholder="All Actions" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Actions</SelectItem>
                    {actionOptions.map((a) => (
                      <SelectItem key={a} value={a} className="capitalize">
                        {a.replace(/_/g, " ")}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>

                <Select value={role} onValueChange={setRole}>
                  <SelectTrigger data-testid="audit-role-filter">
                    <SelectValue placeholder="All Roles" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Roles</SelectItem>
                    {ROLE_OPTIONS.map((r) => (
                      <SelectItem key={r} value={r} className="capitalize">
                        {r}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>

                <Select value={module} onValueChange={setModule}>
                  <SelectTrigger data-testid="audit-module-filter">
                    <SelectValue placeholder="All Modules" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Modules</SelectItem>
                    {moduleOptions.map((m) => (
                      <SelectItem key={m} value={m} className="capitalize">
                        {m.replace(/_/g, " ")}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <Label className="text-xs text-slate-500">From</Label>
                  <Input
                    type="date"
                    value={dateFrom}
                    onChange={(e) => setDateFrom(e.target.value)}
                    className="w-40 text-sm"
                    data-testid="audit-date-from"
                  />
                </div>
                <div className="space-y-1">
                  <Label className="text-xs text-slate-500">To</Label>
                  <Input
                    type="date"
                    value={dateTo}
                    onChange={(e) => setDateTo(e.target.value)}
                    className="w-40 text-sm"
                    data-testid="audit-date-to"
                  />
                </div>

                <div className="flex gap-2 ml-auto">
                  {activeFilterCount > 0 && (
                    <Button variant="outline" size="sm" onClick={handleReset} data-testid="clear-filters-btn">
                      <X className="w-3.5 h-3.5 mr-1" />
                      Clear
                      <span className="ml-1 bg-slate-200 text-slate-700 text-xs rounded-full px-1.5">
                        {activeFilterCount}
                      </span>
                    </Button>
                  )}
                  <Button size="sm" onClick={handleApplyFilters} data-testid="apply-filters-btn">
                    <Filter className="w-3.5 h-3.5 mr-1" />
                    Apply Filters
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => fetchLogs()} data-testid="refresh-logs-btn">
                    <RefreshCw className="w-3.5 h-3.5 mr-1" /> Refresh
                  </Button>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-0">
            {loading ? (
              <div className="flex items-center justify-center h-48">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-slate-900"></div>
              </div>
            ) : (
              <>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Time</TableHead>
                      <TableHead>User</TableHead>
                      <TableHead>Action</TableHead>
                      <TableHead>Module</TableHead>
                      <TableHead className="w-[80px]">Details</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {logs.length === 0 ? (
                      <TableRow>
                        <TableCell colSpan={5} className="text-center py-10 text-slate-500">
                          <ClipboardList className="w-8 h-8 mx-auto mb-2 text-slate-300" />
                          {activeFilterCount > 0 ? "No audit logs match your filters" : "No audit logs found"}
                        </TableCell>
                      </TableRow>
                    ) : (
                      pagedItems.map((log) => (
                        <TableRow key={log.id} data-testid={`audit-row-${log.id}`}>
                          <TableCell className="text-sm text-slate-500">{formatDateTime(log.created_at)}</TableCell>
                          <TableCell>
                            <div>
                              <span className="font-medium text-sm">{log.user_name}</span>
                              <span className="text-xs text-slate-400 block capitalize">{log.role}</span>
                            </div>
                          </TableCell>
                          <TableCell>{getActionBadge(log.action)}</TableCell>
                          <TableCell className="text-sm capitalize">{log.module?.replace(/_/g, " ")}</TableCell>
                          <TableCell>
                            {(log.old_value || log.new_value) && (
                              <Button
                                variant="ghost"
                                size="icon"
                                onClick={() => setSelectedLog(log)}
                                data-testid={`view-log-${log.id}`}
                              >
                                <Eye className="w-4 h-4 text-slate-500" />
                              </Button>
                            )}
                          </TableCell>
                        </TableRow>
                      ))
                    )}
                  </TableBody>
                </Table>
                <PaginationControls
                  currentPage={safePage}
                  totalItems={logs.length}
                  pageSize={DEFAULT_PAGE_SIZE}
                  onPageChange={setCurrentPage}
                  itemLabel="logs"
                />
              </>
            )}
          </CardContent>
        </Card>

        {/* Detail Dialog */}
        <Dialog open={!!selectedLog} onOpenChange={() => setSelectedLog(null)}>
          <DialogContent className="max-w-lg max-h-[80vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2">
                <ClipboardList className="w-5 h-5" />
                Audit Log Details
              </DialogTitle>
            </DialogHeader>
            {selectedLog && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div><span className="text-slate-500">Action:</span> <span className="font-medium capitalize">{selectedLog.action}</span></div>
                  <div><span className="text-slate-500">Module:</span> <span className="font-medium capitalize">{selectedLog.module?.replace(/_/g, " ")}</span></div>
                  <div><span className="text-slate-500">User:</span> <span className="font-medium">{selectedLog.user_name}</span></div>
                  <div><span className="text-slate-500">Time:</span> <span className="font-medium">{formatDateTime(selectedLog.created_at)}</span></div>
                </div>
                {selectedLog.old_value && (
                  <div>
                    <p className="text-xs font-semibold text-slate-500 mb-1">Before</p>
                    <pre className="bg-red-50 border border-red-100 rounded p-3 text-xs overflow-auto whitespace-pre-wrap break-all max-h-40">
                      {JSON.stringify(selectedLog.old_value, null, 2)}
                    </pre>
                  </div>
                )}
                {selectedLog.new_value && (
                  <div>
                    <p className="text-xs font-semibold text-slate-500 mb-1">After</p>
                    <pre className="bg-emerald-50 border border-emerald-100 rounded p-3 text-xs overflow-auto whitespace-pre-wrap break-all max-h-40">
                      {JSON.stringify(selectedLog.new_value, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    </OperatorLayout>
  );
};

export default OperatorAuditLogs;
