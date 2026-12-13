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
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  Info,
  MessageCircle,
  Settings,
} from "lucide-react";

export function WhatsappSettingsTab({
  navigate,
  waConfig,
  setWaConfig,
  waLoading,
  showToken,
  setShowToken,
  showVerifyToken,
  setShowVerifyToken,
  diagnostics,
  diagnosticsLoading,
  fetchDiagnostics,
  handleUpdateWhatsApp,
  templateSettings,
  setTemplateSettings,
  templateSettingsLoading,
  availableTemplates,
  handleSaveTemplateSettings,
  testPhone,
  setTestPhone,
  testSending,
  handleSendTestMessage
}) {
  return (
    <>
      <TabsContent value="whatsapp" className="mt-6 space-y-6">
        {/* API Configuration */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <MessageCircle className="w-5 h-5 text-green-600" />
              Platform WhatsApp API Configuration
            </CardTitle>
            <p className="text-sm text-slate-500">
              Configure the global WhatsApp Business API credentials used for all operators.
            </p>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpdateWhatsApp} className="space-y-4 max-w-lg">
              {waConfig.is_configured && (
                <div className="flex items-center gap-2 p-3 bg-emerald-50 border border-emerald-200 rounded-lg">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  <div>
                    <p className="text-sm font-medium text-emerald-800">WhatsApp is configured</p>
                    {waConfig.access_token_preview && (
                      <p className="text-xs text-emerald-600 font-mono mt-0.5">
                        Token: {waConfig.access_token_preview}
                      </p>
                    )}
                  </div>
                </div>
              )}
              <div className="space-y-2">
                <Label>Phone Number ID</Label>
                <Input
                  value={waConfig.phone_number_id}
                  onChange={(e) => setWaConfig(prev => ({ ...prev, phone_number_id: e.target.value }))}
                  placeholder="e.g., 123456789012345"
                  data-testid="wa-phone-number-id"
                />
                <p className="text-xs text-slate-400">Found in Meta Business Suite → WhatsApp → API Setup</p>
              </div>

              <div className="space-y-2">
                <Label>Business Account ID</Label>
                <Input
                  value={waConfig.business_account_id}
                  onChange={(e) => setWaConfig(prev => ({ ...prev, business_account_id: e.target.value }))}
                  placeholder="e.g., 987654321098765"
                  data-testid="wa-business-account-id"
                />
              </div>

              <div className="space-y-2">
                <Label>Access Token</Label>
                <div className="relative">
                  <Input
                    type={showToken ? "text" : "password"}
                    value={waConfig.access_token}
                    onChange={(e) => setWaConfig(prev => ({ ...prev, access_token: e.target.value }))}
                    placeholder={waConfig.is_configured ? "Leave blank to keep existing token" : "Paste your permanent system user access token"}
                    className="pr-10"
                    data-testid="wa-access-token"
                  />
                  <button
                    type="button"
                    onClick={() => setShowToken(v => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                  >
                    {showToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <p className="text-xs text-slate-400">
                  {waConfig.is_configured
                    ? "Leave blank to keep the existing token. Enter a new token only if you need to rotate it."
                    : "Required. Use a permanent (never-expiring) System User token from Meta Business Suite."}
                </p>
              </div>

              <div className="space-y-2">
                <Label>Webhook Verify Token</Label>
                <div className="relative">
                  <Input
                    type={showVerifyToken ? "text" : "password"}
                    value={waConfig.webhook_verify_token}
                    onChange={(e) => setWaConfig(prev => ({ ...prev, webhook_verify_token: e.target.value }))}
                    placeholder={waConfig.webhook_verify_token_preview ? `Current: ${waConfig.webhook_verify_token_preview} — leave blank to keep` : "Any secret string you choose — paste it into Meta's webhook setup too"}
                    className="pr-10"
                    data-testid="wa-webhook-verify-token"
                  />
                  <button
                    type="button"
                    onClick={() => setShowVerifyToken(v => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                  >
                    {showVerifyToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <div className="text-xs text-slate-400 space-y-1">
                  <p>
                    Leave blank to keep the existing token. Required to complete Meta's webhook verification.
                  </p>
                  <p>
                    Webhook URL to configure in Meta →{" "}
                    <code className="bg-slate-100 px-1 rounded select-all">{`${(typeof window !== 'undefined' && window.location?.origin) || ''}/api/webhooks/whatsapp`}</code>
                  </p>
                  <p>Subscribe to the <strong>messages</strong> field to receive delivery status updates.</p>
                </div>
              </div>

              <div className="pt-2 flex items-center gap-3">
                <Button type="submit" disabled={waLoading} data-testid="save-wa-config-btn">
                  {waLoading ? "Saving..." : "Save WhatsApp Config"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Account Diagnostics */}
        <Card className="border-amber-200">
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <span className="text-amber-600">🔍</span>
                Account Diagnostics
              </CardTitle>
              <Button
                variant="outline"
                size="sm"
                onClick={fetchDiagnostics}
                disabled={diagnosticsLoading || !waConfig.is_configured}
                className="border-amber-300 text-amber-700 hover:bg-amber-50 gap-1.5"
              >
                {diagnosticsLoading ? "Checking..." : "Run Diagnostics"}
              </Button>
            </div>
            <p className="text-sm text-slate-500">
              Check your WhatsApp Business account status — whether it's in <strong>Live</strong> or <strong>Development (test)</strong> mode. In development mode, messages are only delivered to test numbers.
            </p>
          </CardHeader>
          {diagnostics && (
            <CardContent>
              <div className="space-y-3">
                {/* Mode badge */}
                <div className={`flex items-center gap-3 p-3 rounded-lg border ${
                  diagnostics.mode === "LIVE"
                    ? "bg-green-50 border-green-200"
                    : diagnostics.mode === "DEVELOPMENT"
                    ? "bg-red-50 border-red-200"
                    : "bg-yellow-50 border-yellow-200"
                }`}>
                  <span className="text-2xl">
                    {diagnostics.mode === "LIVE" ? "✅" : diagnostics.mode === "DEVELOPMENT" ? "⚠️" : "❓"}
                  </span>
                  <div>
                    <p className={`font-bold text-sm ${
                      diagnostics.mode === "LIVE" ? "text-green-800" : diagnostics.mode === "DEVELOPMENT" ? "text-red-800" : "text-yellow-800"
                    }`}>
                      Account Mode: {diagnostics.mode}
                      {diagnostics.throughput_level && (
                        <span className="ml-2 text-xs font-normal opacity-75">(throughput: {diagnostics.throughput_level})</span>
                      )}
                    </p>
                    {diagnostics.mode === "DEVELOPMENT" && (
                      <p className="text-xs text-red-700 mt-0.5">
                        Messages only delivered to pre-approved test numbers in Meta. All others get 200 OK but are silently dropped.
                      </p>
                    )}
                    {diagnostics.mode === "LIVE" && (
                      <p className="text-xs text-green-700 mt-0.5">Messages can be sent to all WhatsApp numbers.</p>
                    )}
                  </div>
                </div>

                {/* Warning message */}
                {diagnostics.warning && (
                  <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-xs text-amber-800 space-y-2">
                    <p><strong>⚠ {diagnostics.is_test_number ? "Test Number Detected" : "Action Required"}:</strong> {diagnostics.warning}</p>
                    {diagnostics.fix_steps?.length > 0 && (
                      <div>
                        <p className="font-semibold mb-1">How to fix:</p>
                        <ul className="space-y-1.5">
                          {diagnostics.fix_steps.map((step, i) => (
                            <li key={`fix-step-${i}`} className="flex gap-1.5">
                              <span className="font-bold shrink-0">{i + 1}.</span>
                              <span>{step}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <p className="border-t border-amber-200 pt-2">
                      👉 <a href="https://developers.facebook.com/apps/" target="_blank" rel="noreferrer" className="underline font-medium">Open Meta for Developers Portal</a>
                    </p>
                  </div>
                )}

                {/* Phone number details */}
                {diagnostics.phone_number && !diagnostics.phone_number.error && (
                  <div className="bg-slate-50 rounded-lg p-3 text-xs space-y-1">
                    <p className="font-medium text-slate-700">Phone Number Details</p>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-slate-600">
                      {diagnostics.phone_number.verified_name && <><span className="text-slate-400">Name:</span><span>{diagnostics.phone_number.verified_name}</span></>}
                      {diagnostics.phone_number.display_phone_number && <><span className="text-slate-400">Number:</span><span>{diagnostics.phone_number.display_phone_number}</span></>}
                      {diagnostics.phone_number.quality_rating && <><span className="text-slate-400">Quality:</span><span className={diagnostics.phone_number.quality_rating === "GREEN" ? "text-green-600" : "text-amber-600"}>{diagnostics.phone_number.quality_rating}</span></>}
                      {diagnostics.phone_number.status && <><span className="text-slate-400">Status:</span><span>{diagnostics.phone_number.status}</span></>}
                    </div>
                  </div>
                )}
                {diagnostics.phone_number?.error && (
                  <p className="text-xs text-red-600 bg-red-50 rounded p-2">
                    Phone Number API error: {diagnostics.phone_number.error?.message || JSON.stringify(diagnostics.phone_number.error)}
                  </p>
                )}
              </div>
            </CardContent>
          )}
        </Card>

        {/* Template Assignment */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Settings className="w-5 h-5 text-blue-600" />
              Template Assignment
            </CardTitle>
            <p className="text-sm text-slate-500">
              Assign which WhatsApp template to use for each type of notification. Templates must be created in the <span className="font-medium">WA Templates</span> section first.
            </p>
          </CardHeader>
          <CardContent>
            <div className="space-y-5 max-w-lg">
              {[
                { key: "invoice_template", label: "Invoice Sending", desc: "Template used when sending new invoices to subscribers" },
                { key: "reminder_template", label: "Payment Reminders (Before / On Due Date)", desc: "Template used for reminders sent before or on the due date" },
                { key: "payment_due_reminder_template", label: "Payment Due Reminders (Overdue)", desc: "Template for overdue invoice reminders — sent after the due date has passed" },
                { key: "payment_confirmation_template", label: "Payment Confirmation", desc: "Template used when a full payment is confirmed" },
                { key: "partial_payment_template", label: "Partial Payment", desc: "Template used when a partial payment is recorded on an invoice" },
                { key: "announcement_template", label: "Announcements", desc: "Template used for sending announcements" },
              ].map(({ key, label, desc }) => (
                <div key={key} className="space-y-1.5">
                  <Label className="text-sm font-medium">{label}</Label>
                  <Select
                    value={templateSettings[key] || "_none_"}
                    onValueChange={(v) => setTemplateSettings(prev => ({ ...prev, [key]: v === "_none_" ? "" : v }))}
                  >
                    <SelectTrigger data-testid={`tpl-${key}`}>
                      <SelectValue placeholder="Select a template..." />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="_none_">— Not Assigned —</SelectItem>
                      {availableTemplates.map(t => (
                        <SelectItem key={t.id} value={t.template_name}>
                          {t.display_name} ({t.template_name})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-slate-400">{desc}</p>
                </div>
              ))}

              <div className="pt-2 border-t border-slate-200">
                <p className="text-sm font-semibold text-slate-700 mb-3">Operator Notifications (sent to operator's phone)</p>
                {[
                  { key: "operator_low_balance_template", label: "Operator Low Balance Alert", desc: "Sent to operator when wallet balance drops below ₹500" },
                  { key: "operator_account_expiry_template", label: "Operator Account Expiry", desc: "Sent to operator when subscription expires or trial ends" },
                  { key: "operator_renewal_template", label: "Operator Renewal Reminder", desc: "Sent to operator 7, 3, and 1 day(s) before subscription expires" },
                  { key: "operator_daily_report_template", label: "Operator Daily Report", desc: "Daily billing summary sent to operator at the configured report time" },
                ].map(({ key, label, desc }) => (
                  <div key={key} className="space-y-1.5 mb-4">
                    <Label className="text-sm font-medium">{label}</Label>
                    <Select
                      value={templateSettings[key] || "_none_"}
                      onValueChange={(v) => setTemplateSettings(prev => ({ ...prev, [key]: v === "_none_" ? "" : v }))}
                    >
                      <SelectTrigger data-testid={`tpl-${key}`}>
                        <SelectValue placeholder="Select a template..." />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="_none_">— Not Assigned —</SelectItem>
                        {availableTemplates.map(t => (
                          <SelectItem key={t.id} value={t.template_name}>
                            {t.display_name} ({t.template_name})
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <p className="text-xs text-slate-400">{desc}</p>
                  </div>
                ))}
              </div>

              <div className="pt-3 flex items-center gap-3">
                <Button onClick={handleSaveTemplateSettings} disabled={templateSettingsLoading} data-testid="save-template-settings-btn">
                  {templateSettingsLoading ? "Saving..." : "Save Template Settings"}
                </Button>
                <Button variant="outline" onClick={() => navigate("/admin/whatsapp-templates")} data-testid="manage-templates-btn">
                  <ExternalLink className="w-4 h-4 mr-2" />
                  Manage Templates
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Test Message */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <MessageCircle className="w-5 h-5 text-amber-600" />
              Send Test Message
            </CardTitle>
            <p className="text-sm text-slate-500">
              Send a test WhatsApp message using the pre-approved <code className="bg-slate-100 px-1.5 py-0.5 rounded text-xs font-mono">hello_world</code> template to verify your configuration.
            </p>
          </CardHeader>
          <CardContent>
            <div className="flex items-end gap-3 max-w-lg">
              <div className="flex-1 space-y-1.5">
                <Label>Phone Number</Label>
                <Input
                  value={testPhone}
                  onChange={(e) => setTestPhone(e.target.value)}
                  placeholder="e.g., 919876543210"
                  data-testid="wa-test-phone"
                />
                <p className="text-xs text-slate-400">Enter number with country code (e.g., 91 for India)</p>
              </div>
              <Button
                onClick={handleSendTestMessage}
                disabled={testSending || !waConfig.is_configured}
                variant="outline"
                className="border-green-300 text-green-700 hover:bg-green-50"
                data-testid="send-test-btn"
              >
                {testSending ? "Sending..." : "Send Test"}
              </Button>
            </div>
            {!waConfig.is_configured && (
              <p className="text-xs text-amber-600 mt-2">
                <Info className="w-3 h-3 inline mr-1" />
                Save your WhatsApp API config above before sending test messages.
              </p>
            )}
          </CardContent>
        </Card>
      </TabsContent>
    </>
  );
}
