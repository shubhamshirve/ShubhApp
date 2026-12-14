import { Card, CardContent, CardHeader, CardTitle } from "../../ui/card";
import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import { TabsContent } from "../../ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../ui/table";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../../ui/dialog";
import { CreditCard, Info, Plus, Trash2 } from "lucide-react";
import { DEFAULT_PAGE_SIZE, PaginationControls, paginateItems } from "../../ListControls";

export function GatewaysTab({
  gateways,
  gatewayPage,
  setGatewayPage,
  operators,
  showGatewayDialog,
  setShowGatewayDialog,
  gatewayForm,
  setGatewayForm,
  handleAddGateway,
  handleDeleteGateway,
  handleToggleGateway,
}) {
  return (
    <>
      <TabsContent value="gateways" className="mt-6 space-y-4">
        <div className="flex items-start gap-3 p-3 bg-blue-50 rounded-lg border border-blue-100">
          <Info className="w-4 h-4 text-blue-600 mt-0.5 shrink-0" />
          <p className="text-sm text-blue-800">
            These credentials process <strong>Operator SaaS subscription & add-on payments</strong>.
          </p>
        </div>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <CreditCard className="w-5 h-5" />
              SaaS Payment Gateway
            </CardTitle>
            <Button size="sm" onClick={() => setShowGatewayDialog(true)}>
              <Plus className="w-4 h-4 mr-1" /> Add Gateway
            </Button>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Type</TableHead>
                  <TableHead>API Key</TableHead>
                  <TableHead>Assigned To</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="w-[50px]"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {gateways.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5} className="text-center py-8 text-slate-500">
                      No payment gateways configured.
                    </TableCell>
                  </TableRow>
                ) : paginateItems(gateways, gatewayPage, DEFAULT_PAGE_SIZE).pagedItems.map((gw) => (
                  <TableRow key={gw.id}>
                    <TableCell className="font-medium capitalize">{gw.gateway_type}</TableCell>
                    <TableCell className="font-mono text-sm text-slate-700">
                      {gw.api_key
                        ? <span className="bg-slate-100 px-2 py-0.5 rounded text-xs">{gw.api_key}</span>
                        : <span className="text-slate-400">••••••••</span>}
                    </TableCell>
                    <TableCell>
                      <span className="text-xs bg-slate-100 px-2 py-1 rounded">
                        {gw.is_platform_gateway ? "Platform / SaaS Payments" : gw.operator_name || "Assigned Operator"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <button
                        type="button"
                        onClick={() => handleToggleGateway(gw.id)}
                        title="Click to enable or disable this gateway"
                        className="cursor-pointer"
                      >
                        {gw.is_active
                          ? <span className="badge-active">Active</span>
                          : <span className="text-xs bg-red-50 text-red-700 px-2 py-1 rounded">Inactive</span>}
                      </button>
                    </TableCell>
                    <TableCell>
                      <Button variant="ghost" size="icon" onClick={() => handleDeleteGateway(gw.id)}>
                        <Trash2 className="w-4 h-4 text-red-500" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <PaginationControls
              currentPage={paginateItems(gateways, gatewayPage, DEFAULT_PAGE_SIZE).safePage}
              totalItems={gateways.length}
              pageSize={DEFAULT_PAGE_SIZE}
              onPageChange={setGatewayPage}
              itemLabel="gateways"
            />
          </CardContent>
        </Card>
      </TabsContent>

    <Dialog open={showGatewayDialog} onOpenChange={setShowGatewayDialog}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add Payment Gateway</DialogTitle>
          <DialogDescription>Configure platform keys or assign gateway credentials directly to an operator.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleAddGateway} className="space-y-4">
          <div className="space-y-2">
            <Label>Assign To</Label>
            <Select value={gatewayForm.for_operator_id} onValueChange={(v) => setGatewayForm(f => ({ ...f, for_operator_id: v }))}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="platform">Platform / SaaS Payments</SelectItem>
                {operators.map((operator) => (
                  <SelectItem key={operator.id} value={operator.id}>
                    {operator.company_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-xs text-slate-500">
              Choose platform keys for SaaS collections or assign operator-specific keys for subscriber payment links.
            </p>
          </div>
          <div className="space-y-2">
            <Label>Gateway Type</Label>
            <Select value={gatewayForm.gateway_type} onValueChange={(v) => setGatewayForm(f => ({ ...f, gateway_type: v }))}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="razorpay">Razorpay</SelectItem>
                <SelectItem value="cashfree">Cashfree</SelectItem>
                <SelectItem value="phonepe">PhonePe</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label>{gatewayForm.gateway_type === "cashfree" ? "App ID / Client ID (API Key)" : "API Key"}</Label>
            <Input value={gatewayForm.api_key} onChange={(e) => setGatewayForm(f => ({ ...f, api_key: e.target.value }))} required />
          </div>
          <div className="space-y-2">
            <Label>{gatewayForm.gateway_type === "cashfree" ? "Secret Key (API Secret)" : "API Secret"}</Label>
            <Input type="password" value={gatewayForm.api_secret} onChange={(e) => setGatewayForm(f => ({ ...f, api_secret: e.target.value }))} required />
            {gatewayForm.gateway_type === "cashfree" && (
              <p className="text-xs text-slate-500">
                Test secrets (`cfsk_ma_test_...`) automatically use Cashfree Sandbox; live secrets use Production.
              </p>
            )}
          </div>
          <div className="space-y-2">
            <Label>Webhook Secret (optional)</Label>
            <Input value={gatewayForm.webhook_secret} onChange={(e) => setGatewayForm(f => ({ ...f, webhook_secret: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" type="button" onClick={() => {
              setShowGatewayDialog(false);
              setGatewayForm({ gateway_type: "razorpay", api_key: "", api_secret: "", webhook_secret: "", is_active: true, for_operator_id: "platform" });
            }}>Cancel</Button>
            <Button type="submit">Save Gateway</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
    </>
  );
}
