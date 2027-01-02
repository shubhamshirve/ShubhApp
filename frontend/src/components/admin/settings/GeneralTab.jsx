import { Card, CardContent, CardHeader, CardTitle } from "../../ui/card";
import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import { Switch } from "../../ui/switch";
import { Textarea } from "../../ui/textarea";
import { TabsContent } from "../../ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../ui/select";
import { Settings } from "lucide-react";

export function GeneralTab({
  settings,
  setSettings,
  CRON_FIELDS,
  cronStatus,
  cronRunning,
  fetchCronStatus,
  handleRunCronNow,
  handleUpdateSettings
}) {
  return (
    <>
      <TabsContent value="general" className="mt-6">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Settings className="w-5 h-5" />
              Platform Configuration
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2 md:col-span-2 p-3.5 rounded-lg border border-slate-200 bg-slate-50/70">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <Label>Enabled Platform Payment Gateways</Label>
                    <p className="text-xs text-slate-500">
                      Enable one or multiple gateways simultaneously. Operators using platform gateways can choose among enabled gateways.
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    data-testid="enable-all-gateways-btn"
                    onClick={() =>
                      setSettings((s) => ({
                        ...s,
                        enabled_payment_gateways: ["razorpay", "cashfree", "phonepe"],
                        active_payment_gateway: s?.active_payment_gateway || "razorpay",
                      }))
                    }
                  >
                    Enable All Gateways
                  </Button>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  {[
                    { id: "razorpay", label: "Razorpay" },
                    { id: "cashfree", label: "Cashfree" },
                    { id: "phonepe", label: "PhonePe" },
                  ].map((gw) => {
                    const currentEnabled = Array.isArray(settings?.enabled_payment_gateways) && settings.enabled_payment_gateways.length > 0
                      ? settings.enabled_payment_gateways
                      : [settings?.active_payment_gateway || "razorpay"];
                    const isChecked = currentEnabled.includes(gw.id);
                    const toggleGw = () => {
                      let next = isChecked
                        ? currentEnabled.filter((x) => x !== gw.id)
                        : [...currentEnabled, gw.id];
                      if (next.length === 0) next = [gw.id];
                      const nextActive = next.includes(settings?.active_payment_gateway)
                        ? settings.active_payment_gateway
                        : next[0];
                      setSettings((s) => ({
                        ...s,
                        enabled_payment_gateways: next,
                        active_payment_gateway: nextActive,
                      }));
                    };
                    return (
                      <button
                        key={gw.id}
                        type="button"
                        data-testid={`toggle-gateway-${gw.id}`}
                        onClick={toggleGw}
                        className={`px-3 py-1.5 rounded-md text-xs font-medium border transition-colors ${
                          isChecked
                            ? "bg-[#0a4d7a] text-white border-[#0a4d7a]"
                            : "bg-white text-slate-600 border-slate-200 hover:border-slate-300"
                        }`}
                      >
                        {isChecked ? "✓ " : ""}{gw.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="space-y-2">
                <Label>Default Fallback Payment Gateway</Label>
                <Select
                  value={settings?.active_payment_gateway || "razorpay"}
                  onValueChange={(v) => setSettings((s) => {
                    const currentEnabled = Array.isArray(s?.enabled_payment_gateways) ? s.enabled_payment_gateways : [];
                    const nextEnabled = currentEnabled.includes(v) ? currentEnabled : [...currentEnabled, v];
                    return { ...s, active_payment_gateway: v, enabled_payment_gateways: nextEnabled };
                  })}
                >
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="razorpay">Razorpay</SelectItem>
                    <SelectItem value="cashfree">Cashfree</SelectItem>
                    <SelectItem value="phonepe">PhonePe</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label>Auto Invoice Days Before</Label>
                <Input
                  type="number"
                  value={settings?.auto_invoice_days_before || 3}
                  onChange={(e) => setSettings(s => ({ ...s, auto_invoice_days_before: parseInt(e.target.value) }))}
                />
              </div>
              <div className="space-y-2">
                <Label>GST Rate (%)</Label>
                <Input
                  type="number"
                  value={settings?.gst_rate || 18}
                  onChange={(e) => setSettings(s => ({ ...s, gst_rate: parseFloat(e.target.value) }))}
                />
              </div>

              <div className="space-y-4 border-t pt-4 mt-4">
                <div className="flex items-center justify-between">
                  <div>
                    <Label>Apply GST on SAAS Plans</Label>
                    <p className="text-sm text-slate-500 mt-1">
                      Enable GST charges when operators purchase or renew SAAS subscription plans
                    </p>
                  </div>
                  <Switch
                    checked={settings?.gst_enabled_on_saas_plans ?? true}
                    onCheckedChange={(checked) => setSettings(s => ({ ...s, gst_enabled_on_saas_plans: checked }))}
                  />
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <Label>Apply GST on Wallet Topups</Label>
                    <p className="text-sm text-slate-500 mt-1">
                      Enable GST charges when operators add funds to their wallet
                    </p>
                  </div>
                  <Switch
                    checked={settings?.gst_enabled_on_wallet_topup ?? true}
                    onCheckedChange={(checked) => setSettings(s => ({ ...s, gst_enabled_on_wallet_topup: checked }))}
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label>Late Fee Percentage (%)</Label>
                <Input
                  type="number"
                  value={settings?.late_fee_percentage || 0}
                  onChange={(e) => setSettings(s => ({ ...s, late_fee_percentage: parseFloat(e.target.value) }))}
                />
              </div>
              <div className="space-y-2">
                <Label>Session/Idle Timeout (Hours)</Label>
                <Input
                  type="number"
                  step="0.1"
                  min="0.1"
                  value={settings?.session_timeout_hours || 24}
                  onChange={(e) => setSettings(s => ({ ...s, session_timeout_hours: parseFloat(e.target.value) || 24 }))}
                />
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-4">
              <div>
                <p className="font-medium text-slate-900">Cron Schedule Times</p>
                <p className="text-sm text-slate-600">
                  All scheduled jobs use Asia/Kolkata time and update immediately after saving.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {CRON_FIELDS.map((field) => (
                  <div key={field.key} className="space-y-2">
                    <Label>{field.label}</Label>
                    <Input
                      type="time"
                      value={settings?.[field.key] || ""}
                      onChange={(e) => setSettings((s) => ({ ...s, [field.key]: e.target.value }))}
                    />
                    <p className="text-xs text-slate-500">{field.help}</p>
                  </div>
                ))}
              </div>

              {/* Cron job next-run times + manual trigger */}
              <div className="pt-3 border-t border-slate-200">
                <div className="flex items-center justify-between mb-3">
                  <p className="text-sm font-semibold text-slate-700">Job Status & Manual Trigger</p>
                  <Button variant="outline" size="sm" onClick={fetchCronStatus} className="h-7 text-xs">
                    Refresh Status
                  </Button>
                </div>
                {[
                  { id: "report",   endpoint: "send-operator-report",       label: "Operator Report",    desc: "Send daily WA billing summary to all operators now" },
                  { id: "wallet",   endpoint: "check-wallet",               label: "Wallet Check",       desc: "Run wallet balance check & send low-balance alerts" },
                  { id: "expiry",   endpoint: "check-expiry",               label: "Expiry Check",       desc: "Run subscription expiry check & send notifications" },
                  { id: "invoices", endpoint: "generate-invoices",          label: "Invoice Generation", desc: "Generate upcoming invoices now" },
                  { id: "remind",   endpoint: "process-scheduled-reminders",label: "Reminders",          desc: "Process and send all scheduled payment reminders" },
                ].map((job) => {
                  const statusJob = (cronStatus || []).find(j => j.id.includes(job.id.replace("report","operator_report").replace("wallet","wallet_check").replace("remind","reminder").replace("invoices","invoices")));
                  return (
                    <div key={job.id} className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0">
                      <div>
                        <p className="text-sm font-medium text-slate-700">{job.label}</p>
                        <p className="text-xs text-slate-400">{job.desc}</p>
                        {statusJob && (
                          <p className="text-xs text-[#0a4d7a] mt-0.5 tabular-nums">Next: {statusJob.next_run_ist}</p>
                        )}
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        className="h-7 text-xs ml-4 shrink-0"
                        disabled={cronRunning[job.id]}
                        onClick={() => handleRunCronNow(job)}
                      >
                        {cronRunning[job.id] ? "Running…" : "Run Now"}
                      </Button>
                    </div>
                  );
                })}
              </div>
            </div>
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4 space-y-4">
              <div>
                <p className="font-medium text-slate-900">Referral Benefits</p>
                <p className="text-sm text-slate-600">
                  Control the referral discount for new operators and the wallet reward given to referrers.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label>Referral Discount (%)</Label>
                  <Input
                    type="number"
                    min="0"
                    value={settings?.referral_discount_percent ?? 10}
                    onChange={(e) => setSettings(s => ({ ...s, referral_discount_percent: parseFloat(e.target.value) || 0 }))}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Referral Discount Max (INR)</Label>
                  <Input
                    type="number"
                    min="0"
                    value={settings?.referral_discount_max_amount ?? 500}
                    onChange={(e) => setSettings(s => ({ ...s, referral_discount_max_amount: parseFloat(e.target.value) || 0 }))}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Referral Reward (%)</Label>
                  <Input
                    type="number"
                    min="0"
                    value={settings?.referral_reward_percent ?? 5}
                    onChange={(e) => setSettings(s => ({ ...s, referral_reward_percent: parseFloat(e.target.value) || 0 }))}
                  />
                </div>
                <div className="space-y-2">
                  <Label>Referral Reward Validity (Days)</Label>
                  <Input
                    type="number"
                    min="1"
                    value={settings?.referral_reward_valid_days ?? 90}
                    onChange={(e) => setSettings(s => ({ ...s, referral_reward_valid_days: parseInt(e.target.value) || 90 }))}
                  />
                </div>
              </div>
            </div>
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 space-y-4">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="font-medium text-amber-900">Maintenance Mode</p>
                  <p className="text-sm text-amber-700">
                    When enabled, automation stops and operator/staff users are forced into read-only mode.
                  </p>
                </div>
                <Switch
                  checked={!!settings?.maintenance_mode}
                  onCheckedChange={(checked) => setSettings(s => ({ ...s, maintenance_mode: checked }))}
                />
              </div>
              <div className="space-y-2">
                <Label>Maintenance Message</Label>
                <Textarea
                  value={settings?.maintenance_message || ""}
                  onChange={(e) => setSettings(s => ({ ...s, maintenance_message: e.target.value }))}
                  placeholder="The app is under maintenance. Updates and automation are temporarily paused."
                  rows={3}
                />
              </div>
            </div>
            <div className="rounded-lg border border-[#0a4d7a]/20 bg-[#e6f0f7] p-4 space-y-4">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="font-medium text-[#0f172a]">Welcome Modal</p>
                  <p className="text-sm text-[#475569]">
                    Show an announcement popup to users when they log in for the first time (or when version changes).
                  </p>
                </div>
                <Switch
                  checked={!!settings?.welcome_modal_enabled}
                  onCheckedChange={(checked) => setSettings(s => ({ ...s, welcome_modal_enabled: checked }))}
                />
              </div>
              {settings?.welcome_modal_enabled && (
                <div className="space-y-3">
                  <div className="space-y-2">
                    <Label>Modal Title</Label>
                    <Input
                      value={settings?.welcome_modal_title || ""}
                      onChange={(e) => setSettings(s => ({ ...s, welcome_modal_title: e.target.value }))}
                      placeholder="Welcome to E-Bill"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>Modal Content</Label>
                    <Textarea
                      value={settings?.welcome_modal_content || ""}
                      onChange={(e) => setSettings(s => ({ ...s, welcome_modal_content: e.target.value }))}
                      placeholder="Write your announcement or welcome message here. Supports plain text."
                      rows={4}
                    />
                    <p className="text-xs text-slate-500">Tip: Increment Version below to force all users to see the modal again.</p>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="space-y-2">
                      <Label>Show For</Label>
                      <Select
                        value={settings?.welcome_modal_show_for || "all"}
                        onValueChange={(v) => setSettings(s => ({ ...s, welcome_modal_show_for: v }))}
                      >
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">All Users</SelectItem>
                          <SelectItem value="operators">Operators &amp; Staff Only</SelectItem>
                          <SelectItem value="admins">Admins Only</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Label>Version (increment to re-show to all users)</Label>
                      <Input
                        type="number"
                        min="1"
                        value={settings?.welcome_modal_version || 1}
                        onChange={(e) => setSettings(s => ({ ...s, welcome_modal_version: parseInt(e.target.value) || 1 }))}
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>
            <Button onClick={handleUpdateSettings}>Save Settings</Button>
          </CardContent>
        </Card>
      </TabsContent>
    </>
  );
}
