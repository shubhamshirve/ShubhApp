import { Card, CardContent } from "../../ui/card";
import { Button } from "../../ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../ui/table";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "../../ui/dropdown-menu";
import { SortableAmountHead, toggleSortConfig } from "../../ListControls";
import {
  AlertTriangle,
  Bell,
  CheckCircle,
  Clock,
  Download,
  ExternalLink,
  FileText,
  Link2,
  MessageSquare,
  MoreVertical,
  Pencil,
  QrCode,
  Send,
  XCircle,
} from "lucide-react";

export function InvoiceTable({
  filteredInvoices,
  currentPage,
  setCurrentPage,
  PAGE_SIZE,
  sortConfig,
  setSortConfig,
  isReadOnly,
  canManageInvoices = true,
  features,
  gatewayConfigured,
  invoiceSettings,
  formatDate,
  getValidityLabel,
  handleEditInvoice,
  handleStatusUpdate,
  openPaymentConfirmDialog,
  handleGeneratePaymentLink,
  handleDownloadPDF,
  handleSendNotification,
  handleSendWhatsAppWeb,
  setPaymentLinkData,
  setShowPaymentLinkDialog,
  setCancelTargetInvoice,
}) {
const renderInvoiceRow = (invoice, { hideSubscriber = false } = {}) => (
  <TableRow key={invoice.id} data-testid={`invoice-row-${invoice.id}`}>
    <TableCell>
      <span className="font-mono text-sm font-medium">{invoice.invoice_number}</span>
    </TableCell>
    {!hideSubscriber && (
      <TableCell>
        <span className="font-medium block">{invoice.subscriber_name}</span>
      </TableCell>
    )}
    <TableCell>
      <div className="space-y-1">
        {invoice.line_items?.map((item, idx) => {
          const validity = getValidityLabel(item);
          return (
            <span
              key={idx}
              className={`text-xs px-1.5 py-0.5 rounded block w-fit ${
                item.is_custom ? "bg-amber-100 text-amber-700" : "bg-slate-100 text-slate-700"
              }`}
            >
              {item.is_custom ? (item.description || item.plan_name) : item.plan_name}
              {item.is_custom && <span className="ml-1 opacity-60">(custom)</span>}
              {!item.is_custom && validity && (
                <span className="ml-2 opacity-70 border-l border-slate-300 pl-2">{validity}</span>
              )}
            </span>
          );
        })}
        {(!invoice.line_items || invoice.line_items.length === 0) && (
          <span className="text-xs text-slate-400">{invoice.plan_name}</span>
        )}
      </div>
    </TableCell>
    <TableCell>
      <div>
        <span className="font-medium">₹{invoice.final_amount.toLocaleString("en-IN")}</span>
        {invoice.tax_amount > 0 && (
          <span className="text-xs text-slate-500 block">Tax: ₹{invoice.tax_amount}</span>
        )}
        {invoice.status === "partial" && invoice.amount_paid > 0 && (
          <>
            <span className="text-xs text-orange-600 block">
              Paid: ₹{invoice.amount_paid.toLocaleString("en-IN")} · Balance: ₹{(invoice.final_amount - invoice.amount_paid).toLocaleString("en-IN")}
            </span>
            {(invoice.payments_received || []).map((rec, ri) => {
              const modeLabels = { cash: "Cash", own_upi: "UPI", bank_transfer: "Bank Transfer", cheque: "Cheque" };
              return (
                <span key={ri} className="text-xs text-slate-400 block">
                  #{ri + 1} ₹{Number(rec.amount).toLocaleString("en-IN")} · {modeLabels[rec.mode] || rec.mode} · {rec.date ? formatDate(rec.date) : "—"}
                </span>
              );
            })}
          </>
        )}
      </div>
    </TableCell>
    <TableCell className="text-sm text-slate-500">
      {invoice.invoice_date
        ? formatDate(invoice.invoice_date)
        : formatDate(invoice.created_at)}
    </TableCell>
    <TableCell className="text-sm">
      {formatDate(invoice.due_date)}
    </TableCell>
    <TableCell>{getStatusBadge(invoice.status)}</TableCell>
    <TableCell>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" disabled={isReadOnly}>
            <MoreVertical className="w-4 h-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          {canManageInvoices && (invoice.status === "pending" || invoice.status === "overdue") && !invoice.payment_link && features?.payment_gateway && gatewayConfigured && invoiceSettings?.accept_payment_gateway && (
            <DropdownMenuItem onClick={() => handleGeneratePaymentLink(invoice.id)}>
              <Link2 className="w-4 h-4 mr-2 text-[#0a4d7a]" />
              Generate Payment Link
            </DropdownMenuItem>
          )}
          {invoice.payment_link && (
            <DropdownMenuItem onClick={() => {
              setPaymentLinkData({ payment_link: invoice.payment_link });
              setShowPaymentLinkDialog(true);
            }}>
              <QrCode className="w-4 h-4 mr-2 text-[#0a4d7a]" />
              View Payment Link/QR
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onClick={() => handleDownloadPDF(invoice.id, invoice.invoice_number)}>
            <Download className="w-4 h-4 mr-2 text-slate-600" />
            Download PDF
          </DropdownMenuItem>
          {canManageInvoices && (invoice.status === "pending" || invoice.status === "overdue") && (
            <DropdownMenuItem onClick={() => handleEditInvoice(invoice)}>
              <Pencil className="w-4 h-4 mr-2 text-[#0a4d7a]" />
              Edit Invoice
            </DropdownMenuItem>
          )}
          <DropdownMenuItem
            onClick={() => window.open(`/invoice/${invoice.invoice_number || invoice.id}`, "_blank")}
          >
            <ExternalLink className="w-4 h-4 mr-2 text-[#0a4d7a]" />
            View Public Invoice
          </DropdownMenuItem>
          {canManageInvoices && features?.whatsapp_notifications && (
            <DropdownMenuItem onClick={() => handleSendNotification(invoice.id, "invoice")}>
              <Send className="w-4 h-4 mr-2 text-emerald-600" />
              Send via WhatsApp API (Rs 0.5)
            </DropdownMenuItem>
          )}
          {canManageInvoices && (
            <DropdownMenuItem onClick={() => handleSendWhatsAppWeb(invoice)}>
              <MessageSquare className="w-4 h-4 mr-2 text-green-600" />
              Send via WhatsApp Web
            </DropdownMenuItem>
          )}
          {canManageInvoices && invoice.status === "overdue" && features?.whatsapp_notifications && (
            <DropdownMenuItem onClick={() => handleSendNotification(invoice.id, "reminder")}>
              <Bell className="w-4 h-4 mr-2 text-amber-600" />
              Send Reminder
            </DropdownMenuItem>
          )}
          {canManageInvoices && (invoice.status === "pending" || invoice.status === "partial" || invoice.status === "overdue") && (
            <DropdownMenuItem onClick={() => openPaymentConfirmDialog(invoice)}>
              <CheckCircle className="w-4 h-4 mr-2 text-emerald-600" />
              {invoice.status === "partial" ? "Record More Payment" : "Mark as Paid"}
            </DropdownMenuItem>
          )}
          {canManageInvoices && invoice.status !== "overdue" && invoice.status !== "paid" && invoice.status !== "consolidated" && (
            <DropdownMenuItem onClick={() => handleStatusUpdate(invoice.id, "overdue")}>
              <AlertTriangle className="w-4 h-4 mr-2 text-red-600" />
              Mark as Overdue
            </DropdownMenuItem>
          )}
          {canManageInvoices && invoice.status !== "cancelled" && invoice.status !== "consolidated" && (
            <DropdownMenuItem
              className="text-red-600 focus:text-red-600"
              data-testid={`cancel-invoice-${invoice.id}`}
              onClick={() => setCancelTargetInvoice(invoice)}
            >
              <XCircle className="w-4 h-4 mr-2 text-red-600" />
              {invoice.status === "paid" ? "Cancel Paid Invoice" : "Cancel Invoice"}
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
    </TableCell>
  </TableRow>
);

const getStatusBadge = (status) => {
  const config = {
    pending: { class: "badge-pending", icon: Clock },
    paid: { class: "badge-paid", icon: CheckCircle },
    overdue: { class: "badge-overdue", icon: AlertTriangle },
    cancelled: { class: "badge-suspended", icon: null },
    partial: { class: "badge-warning", icon: Clock },
    consolidated: { class: "badge-suspended", icon: null },
  };
  const { class: badgeClass, icon: Icon } = config[status] || config.pending;
  return (
    <span className={`${badgeClass} flex items-center gap-1`}>
      {Icon && <Icon className="w-3 h-3" />}
      {status === "partial" ? "Partially Paid" : status === "consolidated" ? "Consolidated" : status}
    </span>
  );
};

const totalItems = filteredInvoices.length;
const totalPages = Math.max(1, Math.ceil(totalItems / PAGE_SIZE));
const safePage = Math.min(currentPage, totalPages);
const startIdx = (safePage - 1) * PAGE_SIZE;
const endIdx = startIdx + PAGE_SIZE;
const pagedFlat = filteredInvoices.slice(startIdx, endIdx);

const PaginationBar = () => {
  if (totalItems <= PAGE_SIZE) return null;
  const goTo = (p) => setCurrentPage(Math.min(Math.max(1, p), totalPages));
  const rangeStart = startIdx + 1;
  const rangeEnd = Math.min(endIdx, totalItems);
  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2" data-testid="invoices-pagination">
      <p className="text-xs text-slate-500">
        Showing <span className="font-medium text-slate-700">{rangeStart}–{rangeEnd}</span> of{" "}
        <span className="font-medium text-slate-700">{totalItems}</span> invoices
      </p>
      <div className="flex items-center gap-1">
        <Button
          variant="outline"
          size="sm"
          onClick={() => goTo(safePage - 1)}
          disabled={safePage <= 1}
          data-testid="pagination-prev"
        >
          Previous
        </Button>
        <span className="text-xs px-3 text-slate-600" data-testid="pagination-info">
          Page {safePage} of {totalPages}
        </span>
        <Button
          variant="outline"
          size="sm"
          onClick={() => goTo(safePage + 1)}
          disabled={safePage >= totalPages}
          data-testid="pagination-next"
        >
          Next
        </Button>
      </div>
    </div>
  );
};

return (
  <div className="space-y-3">
    <Card>
      <CardContent className="p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Invoice #</TableHead>
              <TableHead>Subscriber</TableHead>
              <TableHead>Items</TableHead>
              <SortableAmountHead
                label="Amount"
                field="final_amount"
                sortConfig={sortConfig}
                onSort={(f) => { setSortConfig((p) => toggleSortConfig(p, f)); setCurrentPage(1); }}
              />
              <TableHead>Invoice Date</TableHead>
              <TableHead>Due Date</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="w-[50px]"></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {pagedFlat.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-8 text-slate-500">
                  <FileText className="w-8 h-8 mx-auto mb-2 text-slate-300" />
                  No invoices found
                </TableCell>
              </TableRow>
            ) : (
              pagedFlat.map((invoice) => renderInvoiceRow(invoice))
            )}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
    <PaginationBar />
  </div>
);
}
