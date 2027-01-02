import { Button } from "../../ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../../ui/dialog";
import { AlertCircle, Bell, Loader2, Wallet } from "lucide-react";

export function RemindAllDialog({
  showRemindAllDialog,
  setShowRemindAllDialog,
  remindAllPreview,
  setRemindAllPreview,
  remindAllPreviewLoading,
  remindAllSending,
  remindAllStatuses,
  setRemindAllStatuses,
  selectedRemindAllStatuses,
  remindAllSummary,
  handleConfirmRemindAll,
}) {
  return (
    <Dialog
      open={showRemindAllDialog}
      onOpenChange={(open) => {
        if (!remindAllSending) {
          setShowRemindAllDialog(open);
          if (!open) setRemindAllPreview(null);
        }
      }}
    >
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-amber-600" />
            Remind All Pending & Overdue Invoices
          </DialogTitle>
          <DialogDescription>
            Send WhatsApp payment reminders in the background to all pending, partially paid, and overdue invoices.
          </DialogDescription>
        </DialogHeader>

        {remindAllPreviewLoading ? (
          <div className="flex flex-col items-center justify-center py-8 gap-2 text-sm text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin text-amber-600" />
            <span>Calculating eligible invoices and wallet cost...</span>
          </div>
        ) : remindAllPreview && remindAllSummary ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-2.5 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-slate-600 font-medium">Select Invoice Statuses</span>
                <span className="font-semibold text-slate-900">
                  {remindAllSummary.selectedCount} selected
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2 pt-0.5">
                {[
                  { key: "pending", label: "Pending", activeCls: "border-amber-400 bg-amber-50 text-amber-900" },
                  { key: "partial", label: "Partial", activeCls: "border-[#0a4d7a] bg-[#e6f0f7] text-[#0a4d7a]" },
                  { key: "overdue", label: "Overdue", activeCls: "border-red-400 bg-red-50 text-red-900" },
                ].map((opt) => {
                  const checked = !!remindAllStatuses[opt.key];
                  const count = Number(remindAllPreview.status_counts?.[opt.key] ?? 0);
                  return (
                    <label
                      key={opt.key}
                      className={`flex flex-col gap-0.5 rounded-md border px-2.5 py-2 cursor-pointer transition-colors text-xs select-none ${
                        checked
                          ? opt.activeCls
                          : "border-slate-200 bg-white text-slate-400"
                      }`}
                    >
                      <span className="flex items-center gap-1.5 font-medium">
                        <input
                          type="checkbox"
                          className="rounded border-slate-300 accent-amber-600"
                          checked={checked}
                          onChange={(e) =>
                            setRemindAllStatuses((prev) => ({
                              ...prev,
                              [opt.key]: e.target.checked,
                            }))
                          }
                          disabled={remindAllSending}
                        />
                        {opt.label}
                      </span>
                      <span className="pl-5 text-[11px] opacity-80">{count} invoice{count === 1 ? "" : "s"}</span>
                    </label>
                  );
                })}
              </div>
              {remindAllSummary.selectedSkipped > 0 && (
                <p className="text-xs text-amber-700 pt-1">
                  {remindAllSummary.selectedSkipped} invoice(s) in selected status(es) skipped because subscriber has no WhatsApp number.
                </p>
              )}
            </div>

            <div className="rounded-lg border border-[#0a4d7a]/20 bg-[#e6f0f7] p-3.5 space-y-2 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-[#475569]">Fee per WhatsApp message</span>
                <span className="font-medium text-[#0f172a]">
                  ₹{remindAllSummary.perMsg.toFixed(2)}
                </span>
              </div>
              <div className="flex items-center justify-between border-t border-[#0a4d7a]/15 pt-2">
                <span className="font-medium text-[#0f172a]">Amount deducted from Wallet</span>
                <span className="font-bold text-[#0a4d7a]">
                  ₹{remindAllSummary.totalCost.toFixed(2)}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span className="flex items-center gap-1">
                  <Wallet className="w-3.5 h-3.5" />
                  Current Wallet Balance
                </span>
                <span className="font-medium text-slate-800">
                  ₹{remindAllSummary.walletBal.toFixed(2)}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span>Balance After Deduction</span>
                <span
                  className={`font-semibold ${
                    remindAllSummary.sufficientBalance ? "text-emerald-700" : "text-red-600"
                  }`}
                >
                  ₹{remindAllSummary.balanceAfter.toFixed(2)}
                </span>
              </div>
            </div>

            {!remindAllPreview.has_whatsapp_addon && (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>WhatsApp Notifications add-on is not enabled for your plan.</span>
              </div>
            )}
            {remindAllPreview.has_whatsapp_addon && !remindAllPreview.whatsapp_configured && (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>WhatsApp is not configured. Please contact admin.</span>
              </div>
            )}
            {selectedRemindAllStatuses.length === 0 && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>Please select at least one status (Pending, Partial, or Overdue).</span>
              </div>
            )}
            {selectedRemindAllStatuses.length > 0 && remindAllSummary.selectedCount === 0 && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>No matching invoices with subscriber WhatsApp numbers found for selected status(es).</span>
              </div>
            )}
            {remindAllSummary.selectedCount > 0 && !remindAllSummary.sufficientBalance && (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>
                  Insufficient wallet balance. Please recharge your wallet with at least{" "}
                  <strong>
                    ₹{(remindAllSummary.totalCost - remindAllSummary.walletBal).toFixed(2)}
                  </strong>{" "}
                  more to send selected reminders.
                </span>
              </div>
            )}

            <div className="flex gap-2 pt-1">
              <Button
                variant="outline"
                className="flex-1"
                onClick={() => {
                  setShowRemindAllDialog(false);
                  setRemindAllPreview(null);
                }}
                disabled={remindAllSending}
              >
                Cancel
              </Button>
              <Button
                className="flex-1 bg-amber-600 hover:bg-amber-700 text-white"
                onClick={handleConfirmRemindAll}
                disabled={
                  remindAllSending ||
                  !remindAllPreview.has_whatsapp_addon ||
                  !remindAllPreview.whatsapp_configured ||
                  selectedRemindAllStatuses.length === 0 ||
                  remindAllSummary.selectedCount === 0 ||
                  !remindAllSummary.sufficientBalance
                }
                data-testid="confirm-remind-all-btn"
              >
                {remindAllSending
                  ? "Starting..."
                  : `Send Reminders (₹${remindAllSummary.totalCost.toFixed(2)})`}
              </Button>
            </div>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
