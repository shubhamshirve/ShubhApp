import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../../ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../ui/select";
import { toast } from "sonner";
import { format } from "date-fns";
import { Link2, QrCode, XCircle } from "lucide-react";

export function InvoiceActionDialogs({
  showPaymentConfirmDialog,
  setShowPaymentConfirmDialog,
  paymentTargetInvoice,
  setPaymentTargetInvoice,
  paymentForm,
  setPaymentForm,
  PAYMENT_MODE_OPTIONS,
  invoiceSettings,
  submitPaymentConfirmation,
  showPaymentLinkDialog,
  setShowPaymentLinkDialog,
  paymentLinkData,
  gatewayOptions = [],
  linkGatewayInvoiceId,
  setLinkGatewayInvoiceId,
  selectedLinkGateway,
  setSelectedLinkGateway,
  generatingLink,
  handleGeneratePaymentLink,
  cancelTargetInvoice,
  setCancelTargetInvoice,
  cancellingInvoice,
  confirmCancelInvoice,
  planSyncConfirmState,
  setPlanSyncConfirmState,
  savingInvoice,
  submitInvoicePayload,
}) {
  return (
    <>
    <Dialog
      open={showPaymentConfirmDialog}
      onOpenChange={(open) => {
        setShowPaymentConfirmDialog(open);
        if (!open) setPaymentTargetInvoice(null);
      }}
    >
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Confirm Payment</DialogTitle>
          <DialogDescription>
            Record how this invoice was paid before marking it as paid.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-2">
          {/* Amount field */}
          <div className="space-y-2">
            <Label>Amount Received (₹) *</Label>
            <Input
              type="number"
              min="0.01"
              step="0.01"
              max={paymentTargetInvoice ? (paymentTargetInvoice.final_amount - (paymentTargetInvoice.amount_paid || 0)) : undefined}
              value={paymentForm.amount_paid}
              onChange={(e) => {
                if (invoiceSettings?.allow_partial_payments === false) return; // locked
                setPaymentForm(prev => ({ ...prev, amount_paid: e.target.value }));
              }}
              readOnly={invoiceSettings?.allow_partial_payments === false}
              placeholder="Enter amount received"
            />
            {invoiceSettings?.allow_partial_payments === false && (
              <p className="text-xs text-slate-500">Partial payments are disabled. Full amount required.</p>
            )}
            {invoiceSettings?.allow_partial_payments !== false && paymentTargetInvoice && (() => {
              const remaining = paymentTargetInvoice.final_amount - (paymentTargetInvoice.amount_paid || 0);
              const entered = parseFloat(paymentForm.amount_paid);
              if (!isNaN(entered) && entered > 0 && entered < remaining - 0.001) {
                return (
                  <p className="text-xs text-orange-600">
                    Partial payment — Balance remaining: ₹{(remaining - entered).toFixed(2)}. Invoice will be marked as Partially Paid.
                  </p>
                );
              }
              return null;
            })()}
          </div>

          <div className="space-y-2">
            <Label>Payment Mode *</Label>
            <Select
              value={paymentForm.payment_mode}
              onValueChange={(value) => setPaymentForm(prev => ({ ...prev, payment_mode: value }))}
            >
              <SelectTrigger>
                <SelectValue placeholder="Select payment mode" />
              </SelectTrigger>
              <SelectContent>
                {PAYMENT_MODE_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label>Payment Date *</Label>
            <Input
              type="date"
              value={paymentForm.payment_date ? format(paymentForm.payment_date, "yyyy-MM-dd") : ""}
              onChange={(e) => setPaymentForm(prev => ({ ...prev, payment_date: e.target.value ? new Date(e.target.value) : null }))}
              required
            />
          </div>

          {paymentTargetInvoice?.status === "overdue" && (() => {
            const remaining = paymentTargetInvoice.final_amount - (paymentTargetInvoice.amount_paid || 0);
            const entered = parseFloat(paymentForm.amount_paid);
            const partialAllowed = invoiceSettings?.allow_partial_payments !== false;
            const willMarkPaid = !partialAllowed || isNaN(entered) || entered >= remaining - 0.001;
            if (!willMarkPaid) return null;
            const payDateLabel = paymentForm.payment_date ? format(paymentForm.payment_date, "dd/MM/yyyy") : "today";
            return (
              <div className="p-3.5 rounded-lg bg-amber-50 border border-amber-200 space-y-2.5" data-testid="overdue-plan-dates-prompt">
                <div>
                  <p className="text-sm font-semibold text-amber-900">Update Plan Start &amp; End Dates?</p>
                  <p className="text-xs text-amber-800 mt-0.5">
                    This overdue invoice is being marked paid. Do you want to restart its plan dates from the payment date ({payDateLabel})?
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <button
                    type="button"
                    data-testid="keep-plan-dates-btn"
                    onClick={() => setPaymentForm(prev => ({ ...prev, update_plan_dates: false }))}
                    className={`px-3 py-2 rounded-md text-xs font-medium border text-left transition-colors ${
                      !paymentForm.update_plan_dates
                        ? "bg-white border-amber-600 text-amber-950 ring-1 ring-amber-600"
                        : "bg-white/60 border-amber-200 text-amber-800 hover:bg-white"
                    }`}
                  >
                    Keep Existing Dates
                  </button>
                  <button
                    type="button"
                    data-testid="update-plan-dates-btn"
                    onClick={() => setPaymentForm(prev => ({ ...prev, update_plan_dates: true }))}
                    className={`px-3 py-2 rounded-md text-xs font-medium border text-left transition-colors ${
                      paymentForm.update_plan_dates
                        ? "bg-amber-900 text-white border-amber-900"
                        : "bg-white/60 border-amber-200 text-amber-900 hover:bg-white"
                    }`}
                  >
                    Update from {payDateLabel}
                  </button>
                </div>
              </div>
            );
          })()}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowPaymentConfirmDialog(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              onClick={submitPaymentConfirmation}
              disabled={!paymentForm.amount_paid || parseFloat(paymentForm.amount_paid) <= 0}
            >
              {(() => {
                if (!paymentTargetInvoice) return "Confirm Payment";
                const remaining = paymentTargetInvoice.final_amount - (paymentTargetInvoice.amount_paid || 0);
                const entered = parseFloat(paymentForm.amount_paid);
                return (!isNaN(entered) && entered < remaining - 0.001) ? "Record Partial Payment" : "Confirm Full Payment";
              })()}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>

    <Dialog open={showPaymentLinkDialog} onOpenChange={setShowPaymentLinkDialog}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <QrCode className="w-5 h-5 text-[#0a4d7a]" />
            Payment Link Generated
          </DialogTitle>
          <DialogDescription>Share this link with your customer to collect payment</DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-4">
          {paymentLinkData?.qr_code && (
            <div className="flex justify-center">
              <div className="p-4 bg-white border rounded-lg shadow-sm">
                <img 
                  src={`data:image/png;base64,${paymentLinkData.qr_code}`} 
                  alt="Payment QR Code"
                  className="w-48 h-48"
                />
              </div>
            </div>
          )}
          
          <div className="space-y-2">
            <Label>Payment Link</Label>
            <div className="flex gap-2">
              <Input 
                value={paymentLinkData?.payment_link || ""} 
                readOnly 
                className="font-mono text-sm"
              />
              <Button
                variant="outline"
                size="icon"
                onClick={() => {
                  navigator.clipboard.writeText(paymentLinkData?.payment_link || "");
                  toast.success("Link copied!");
                }}
              >
                <Link2 className="w-4 h-4" />
              </Button>
            </div>
          </div>
          
          {paymentLinkData?.amount && (
            <div className="p-4 bg-emerald-50 rounded-lg text-center">
              <p className="text-sm text-emerald-700">Amount to collect</p>
              <p className="text-2xl font-bold text-emerald-800">
                ₹{paymentLinkData.amount.toLocaleString('en-IN')}
              </p>
            </div>
          )}
          
          <div className="flex gap-2 pt-4">
            <Button
              className="flex-1"
              onClick={() => {
                window.open(paymentLinkData?.payment_link, '_blank');
              }}
            >
              Open Link
            </Button>
            <Button
              variant="outline"
              className="flex-1"
              onClick={() => setShowPaymentLinkDialog(false)}
            >
              Close
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>

    <Dialog
      open={Boolean(linkGatewayInvoiceId)}
      onOpenChange={(open) => {
        if (!open && !generatingLink) setLinkGatewayInvoiceId(null);
      }}
    >
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle>Select Payment Gateway</DialogTitle>
          <DialogDescription>
            Choose which enabled payment gateway to generate this invoice payment link with.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label>Payment Gateway</Label>
            <Select value={selectedLinkGateway} onValueChange={setSelectedLinkGateway}>
              <SelectTrigger data-testid="select-link-gateway">
                <SelectValue placeholder="Choose gateway" />
              </SelectTrigger>
              <SelectContent>
                {gatewayOptions.map((gw) => (
                  <SelectItem key={gw.gateway_type} value={gw.gateway_type}>
                    {gw.gateway_type.charAt(0).toUpperCase() + gw.gateway_type.slice(1)}
                    {gw.source === "operator" ? " (Your Keys)" : " (Platform)"}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={generatingLink}
              onClick={() => setLinkGatewayInvoiceId(null)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              disabled={generatingLink || !selectedLinkGateway}
              data-testid="confirm-link-gateway-btn"
              onClick={() => handleGeneratePaymentLink(linkGatewayInvoiceId, selectedLinkGateway)}
            >
              {generatingLink ? "Generating..." : "Generate Link"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>

    <Dialog
      open={Boolean(cancelTargetInvoice)}
      onOpenChange={(open) => {
        if (!open && !cancellingInvoice) setCancelTargetInvoice(null);
      }}
    >
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-red-600">
            <XCircle className="w-5 h-5" />
            {cancelTargetInvoice?.status === "paid" ? "Cancel Paid Invoice?" : "Cancel Invoice?"}
          </DialogTitle>
          <DialogDescription>
            {cancelTargetInvoice ? (
              <>
                Invoice <span className="font-mono font-semibold">{cancelTargetInvoice.invoice_number}</span> for{" "}
                <span className="font-medium">{cancelTargetInvoice.subscriber_name}</span> (₹
                {Number(cancelTargetInvoice.final_amount || 0).toLocaleString("en-IN")}).
              </>
            ) : null}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3 py-2 text-sm text-slate-600">
          {cancelTargetInvoice?.status === "paid" || cancelTargetInvoice?.status === "partial" ? (
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900">
              Cancelling this {cancelTargetInvoice.status === "paid" ? "paid" : "partially paid"} invoice will:
              <ul className="list-disc pl-5 mt-1.5 space-y-1 text-xs">
                <li>Revert recorded payment details (₹{Number(cancelTargetInvoice.amount_paid || cancelTargetInvoice.final_amount || 0).toLocaleString("en-IN")}) from collections &amp; ledger.</li>
                <li>Revert subscriber plan expiry/start dates or newly added plans applied by this invoice.</li>
                <li>Restore any older consolidated invoices back to pending/overdue.</li>
              </ul>
            </div>
          ) : (
            <p>
              Cancelling this invoice will mark it as cancelled, revert any subscriber plan expiry/start updates made by it, and restore any consolidated previous invoices.
            </p>
          )}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            disabled={cancellingInvoice}
            onClick={() => setCancelTargetInvoice(null)}
          >
            Keep Invoice
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={cancellingInvoice}
            data-testid="confirm-cancel-invoice-btn"
            onClick={confirmCancelInvoice}
          >
            {cancellingInvoice ? "Cancelling..." : "Confirm Cancel & Revert"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>

    <Dialog
      open={Boolean(planSyncConfirmState)}
      onOpenChange={(open) => {
        if (!open && !savingInvoice) setPlanSyncConfirmState(null);
      }}
    >
      <DialogContent className="max-w-md" data-testid="confirm-sync-subscriber-plan-dialog">
        <DialogHeader>
          <DialogTitle>Update Subscriber Base Plan?</DialogTitle>
          <DialogDescription>
            The plan in this invoice differs from{" "}
            <span className="font-medium text-slate-800">{planSyncConfirmState?.subscriberName}</span>
            &apos;s current base plan. Do you also want to change the subscriber&apos;s base plan?
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3 py-2 text-xs">
          {planSyncConfirmState?.currentBasePlans?.length > 0 && (
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <p className="font-semibold text-slate-600 mb-1">Current Subscriber Base Plan(s)</p>
              <ul className="list-disc pl-4 space-y-0.5 text-slate-700">
                {planSyncConfirmState.currentBasePlans.map((p, idx) => (
                  <li key={idx}>
                    {p.plan_name || "Plan"} ({p.selected_validity || "monthly"})
                  </li>
                ))}
              </ul>
            </div>
          )}
          {planSyncConfirmState?.newInvoicePlans?.length > 0 && (
            <div className="p-3 rounded-lg bg-[#e6f0f7] border border-[#0a4d7a]/20">
              <p className="font-semibold text-[#0a4d7a] mb-1">Invoice Plan(s)</p>
              <ul className="list-disc pl-4 space-y-0.5 text-[#0f172a]">
                {planSyncConfirmState.newInvoicePlans.map((p, idx) => (
                  <li key={idx}>
                    {p.plan_name || "Plan"} ({p.selected_validity || "monthly"})
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
        <div className="flex flex-wrap justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            disabled={savingInvoice}
            data-testid="sync-plan-no-btn"
            onClick={() => submitInvoicePayload({ ...planSyncConfirmState.payload, sync_subscriber_plan: false })}
          >
            No, Invoice Only
          </Button>
          <Button
            type="button"
            disabled={savingInvoice}
            data-testid="sync-plan-yes-btn"
            onClick={() => submitInvoicePayload({ ...planSyncConfirmState.payload, sync_subscriber_plan: true })}
          >
            {savingInvoice ? "Saving..." : "Yes, Update Subscriber Plan"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
    </>
  );
}
