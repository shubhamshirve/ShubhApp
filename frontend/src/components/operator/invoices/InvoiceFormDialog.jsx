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
import { PlanCombobox } from "../../PlanCombobox";
import { SearchableSubscriberSelect } from "./SearchableSubscriberSelect";
import { format } from "date-fns";
import { Plus, Trash2 } from "lucide-react";

export function InvoiceFormDialog({
  showDialog,
  setShowDialog,
  editingInvoice,
  savingInvoice,
  formData,
  setFormData,
  subscribers,
  plans,
  authAxios,
  VALIDITY_OPTIONS_INV,
  priceForTenureInv,
  toLocalDate,
  addLineItem,
  removeLineItem,
  updateLineItem,
  resetForm,
  handleSubmit,
}) {
  return (
    <Dialog
      open={showDialog}
      onOpenChange={(open) => {
        setShowDialog(open);
        if (!open) {
          resetForm();
        }
      }}
    >
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{editingInvoice ? "Edit Invoice" : "Create Invoice"}</DialogTitle>
          <DialogDescription>
            {editingInvoice ? "Update the invoice details before payment is collected" : "Generate a new invoice with multiple line items"}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 border-b pb-4">
            <div className="space-y-2">
              <Label>Subscriber *</Label>
              <SearchableSubscriberSelect
                value={formData.subscriber_id}
                onSelect={(id) => setFormData(prev => ({ ...prev, subscriber_id: id }))}
                authAxios={authAxios}
                subscribers={subscribers}
                fallbackName={editingInvoice?.subscriber_name || ""}
              />
            </div>

            <div className="space-y-2">
              <Label>Invoice Date *</Label>
              <Input
                type="date"
                value={formData.invoice_date ? format(formData.invoice_date, "yyyy-MM-dd") : ""}
                onChange={(e) => setFormData(prev => ({ ...prev, invoice_date: e.target.value ? toLocalDate(e.target.value) : null }))}
                required
              />
            </div>

            <div className="space-y-2">
              <Label>Due Date *</Label>
              <Input
                type="date"
                value={formData.due_date ? format(formData.due_date, "yyyy-MM-dd") : ""}
                onChange={(e) => setFormData(prev => ({ ...prev, due_date: e.target.value ? toLocalDate(e.target.value) : null }))}
                required
              />
            </div>
          </div>

          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-slate-900">Line Items</h4>
              <Button type="button" variant="outline" size="sm" onClick={addLineItem}>
                <Plus className="w-3 h-3 mr-1" /> Add Item
              </Button>
            </div>

            <div className="space-y-4">
              {formData.line_items.map((item, index) => (
                <div key={`line-item-${index}`} className="p-4 bg-slate-50 rounded-lg relative border border-slate-100 space-y-4">
                  {formData.line_items.length > 1 && (
                    <Button 
                      type="button" 
                      variant="ghost" 
                      size="icon" 
                      className="absolute -top-2 -right-2 h-6 w-6 rounded-full bg-white border shadow-sm text-red-500"
                      onClick={() => removeLineItem(index)}
                    >
                      <Trash2 className="w-3 h-3" />
                    </Button>
                  )}

                  {/* Item type toggle */}
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant={item.item_type !== "custom" ? "default" : "outline"}
                      className="h-7 text-xs"
                      onClick={() => updateLineItem(index, "item_type", "plan")}
                    >
                      Plan
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={item.item_type === "custom" ? "default" : "outline"}
                      className="h-7 text-xs"
                      onClick={() => updateLineItem(index, "item_type", "custom")}
                    >
                      Custom Item
                    </Button>
                    {item.item_type === "custom" && (
                      <span className="text-xs text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full border border-amber-200">
                        Ad-hoc charge (not linked to a plan)
                      </span>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <div className="space-y-2">
                      {item.item_type === "custom" ? (
                        <>
                          <Label>Item Description *</Label>
                          <Input
                            type="text"
                            placeholder="e.g. Installation charge, Router rental..."
                            value={item.description || ""}
                            onChange={(e) => updateLineItem(index, "description", e.target.value)}
                            required
                          />
                        </>
                      ) : (
                        <>
                          <Label>Plan *</Label>
                          <PlanCombobox
                            plans={plans}
                            value={item.plan_id || ""}
                            onSelect={(id) => updateLineItem(index, "plan_id", id)}
                            displayFn={(p) => `${p.name} — ₹${p.price}/${p.validity}`}
                            placeholder="Select plan"
                            fallbackLabel={item.plan_name || ""}
                          />
                        </>
                      )}
                    </div>

                    {/* Tenure dropdown — only for plan items */}
                    {item.item_type !== "custom" && (
                      <div className="space-y-2">
                        <Label>Tenure</Label>
                        {(() => {
                          const plan = plans.find(p => p.id === item.plan_id);
                          const avail = plan?.available_validities?.length
                            ? plan.available_validities
                            : plan ? [plan.validity] : [];
                          return (
                            <Select
                              value={item.selected_validity || plan?.validity || ""}
                              onValueChange={(v) => updateLineItem(index, "selected_validity", v)}
                              disabled={!plan || avail.length <= 1}
                            >
                              <SelectTrigger>
                                <SelectValue placeholder="Select tenure" />
                              </SelectTrigger>
                              <SelectContent>
                                {avail.map(v => {
                                  const price = plan ? priceForTenureInv(plan.price, plan.validity, v) : 0;
                                  return (
                                    <SelectItem key={v} value={v}>
                                      {VALIDITY_OPTIONS_INV.find(o => o.value === v)?.label || v} — ₹{price.toLocaleString('en-IN')}
                                    </SelectItem>
                                  );
                                })}
                              </SelectContent>
                            </Select>
                          );
                        })()}
                      </div>
                    )}

                    <div className="space-y-2">
                      <Label>Base Amount (₹) *</Label>
                      <Input
                        type="number"
                        value={item.base_amount}
                        onChange={(e) => updateLineItem(index, "base_amount", parseFloat(e.target.value) || 0)}
                        min="0"
                        required
                      />
                    </div>

                    <div className="space-y-2">
                      <Label>Discount (₹)</Label>
                      <Input
                        type="number"
                        value={item.discount}
                        onChange={(e) => updateLineItem(index, "discount", parseFloat(e.target.value) || 0)}
                        min="0"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="space-y-2">
                      <Label>Service Period Start *</Label>
                      <Input
                        type="date"
                        value={item.service_start_date ? format(item.service_start_date, "yyyy-MM-dd") : ""}
                        onChange={(e) => updateLineItem(index, "service_start_date", e.target.value ? toLocalDate(e.target.value) : null)}
                        required
                      />
                    </div>

                    <div className="space-y-2">
                      <Label>Service Period End *</Label>
                      <Input
                        type="date"
                        value={item.service_end_date ? format(item.service_end_date, "yyyy-MM-dd") : ""}
                        onChange={(e) => updateLineItem(index, "service_end_date", e.target.value ? toLocalDate(e.target.value) : null)}
                        required
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-4 border-t">
            <Button type="button" variant="outline" onClick={() => setShowDialog(false)}>
              Cancel
            </Button>
            <Button type="submit" data-testid="save-invoice-btn" disabled={savingInvoice}>
              {savingInvoice ? "Saving..." : (editingInvoice ? "Update Invoice" : "Create Invoice")}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
