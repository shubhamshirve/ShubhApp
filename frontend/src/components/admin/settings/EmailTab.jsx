import { Card, CardContent, CardHeader, CardTitle } from "../../ui/card";
import { Button } from "../../ui/button";
import { Input } from "../../ui/input";
import { Label } from "../../ui/label";
import { Switch } from "../../ui/switch";
import { TabsContent } from "../../ui/tabs";
import {
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  RefreshCw,
  Settings,
} from "lucide-react";

export function EmailTab({
  emailConfig,
  setEmailConfig,
  emailSaving,
  showEmailKey,
  setShowEmailKey,
  handleSaveEmailConfig,
  testEmail,
  setTestEmail,
  emailTestSending,
  handleSendEmailTest
}) {
  return (
    <>
      <TabsContent value="email" className="mt-6">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Settings className="w-5 h-5" />
              Email Delivery Configuration
            </CardTitle>
          </CardHeader>
          <CardContent>
            {(emailConfig.is_configured || emailConfig.is_smtp_configured) && (
              <div className="mb-4 grid gap-3 md:grid-cols-2">
                <div className={`flex items-center gap-2 border px-4 py-2.5 rounded-lg text-sm ${
                  emailConfig.is_configured ? "bg-green-50 border-green-200 text-green-700" : "bg-slate-50 border-slate-200 text-slate-500"
                }`}>
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Resend {emailConfig.is_configured ? "configured" : "not configured"}</span>
                  {emailConfig.resend_api_key_preview && (
                    <span className="ml-1 font-mono text-xs">({emailConfig.resend_api_key_preview})</span>
                  )}
                </div>
                <div className={`flex items-center gap-2 border px-4 py-2.5 rounded-lg text-sm ${
                  emailConfig.is_smtp_configured ? "bg-blue-50 border-blue-200 text-blue-700" : "bg-slate-50 border-slate-200 text-slate-500"
                }`}>
                  <CheckCircle2 className="w-4 h-4" />
                  <span>SMTP fallback {emailConfig.is_smtp_configured ? "configured" : "not configured"}</span>
                </div>
              </div>
            )}
            <form onSubmit={handleSaveEmailConfig} className="space-y-4">
              <div className="rounded-lg border border-slate-200 p-4 space-y-4">
                <div>
                  <p className="font-medium text-slate-900">Primary Provider: Resend</p>
                  <p className="text-sm text-slate-500">Used first for transactional emails. If delivery fails, SMTP fallback is tried next.</p>
                </div>
                <div className="space-y-2">
                  <Label>Resend API Key</Label>
                  <div className="relative">
                    <Input
                      type={showEmailKey ? "text" : "password"}
                      value={emailConfig.resend_api_key}
                      onChange={(e) => setEmailConfig(prev => ({ ...prev, resend_api_key: e.target.value }))}
                      placeholder={emailConfig.is_configured ? "Enter new key to update" : "re_......"}
                      className="pr-10"
                      data-testid="email-api-key-input"
                    />
                    <button type="button" tabIndex={-1}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                      onClick={() => setShowEmailKey(v => !v)}>
                      {showEmailKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <p className="text-xs text-slate-400">Get your API key from <a href="https://resend.com/api-keys" target="_blank" rel="noopener noreferrer" className="underline text-blue-500">resend.com/api-keys <ExternalLink className="inline w-3 h-3" /></a></p>
                </div>
                <div className="space-y-2">
                  <Label>Resend From Email</Label>
                  <Input
                    type="email"
                    value={emailConfig.resend_from_email}
                    onChange={(e) => setEmailConfig(prev => ({ ...prev, resend_from_email: e.target.value }))}
                    placeholder="noreply@yourdomain.com"
                    data-testid="email-from-input"
                  />
                  <p className="text-xs text-slate-400">Required if you provide a Resend API key.</p>
                </div>
              </div>
              <div className="rounded-lg border border-blue-200 bg-blue-50/40 p-4 space-y-4">
                <div>
                  <p className="font-medium text-slate-900">Fallback Provider: SMTP</p>
                  <p className="text-sm text-slate-500">Used automatically if Resend fails. You can also keep only SMTP configured.</p>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <Label>SMTP Host</Label>
                    <Input
                      value={emailConfig.smtp_host}
                      onChange={(e) => setEmailConfig(prev => ({ ...prev, smtp_host: e.target.value }))}
                      placeholder="smtp.yourdomain.com"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>SMTP Port</Label>
                    <Input
                      type="number"
                      value={emailConfig.smtp_port}
                      onChange={(e) => setEmailConfig(prev => ({ ...prev, smtp_port: e.target.value }))}
                      placeholder="587"
                    />
                    <p className="text-xs text-slate-400">Use `587` for STARTTLS or `465` for SSL. Port `465` now uses SSL automatically during test/send.</p>
                  </div>
                  <div className="space-y-2">
                    <Label>SMTP Username</Label>
                    <Input
                      value={emailConfig.smtp_username}
                      onChange={(e) => setEmailConfig(prev => ({ ...prev, smtp_username: e.target.value }))}
                      placeholder="mailer@yourdomain.com"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>SMTP Password</Label>
                    <Input
                      type="password"
                      value={emailConfig.smtp_password}
                      onChange={(e) => setEmailConfig(prev => ({ ...prev, smtp_password: e.target.value }))}
                      placeholder={emailConfig.is_smtp_configured ? "Enter new password to update" : "SMTP password"}
                    />
                  </div>
                  <div className="space-y-2 md:col-span-2">
                    <Label>SMTP From Email</Label>
                    <Input
                      type="email"
                      value={emailConfig.smtp_from_email}
                      onChange={(e) => setEmailConfig(prev => ({ ...prev, smtp_from_email: e.target.value }))}
                      placeholder="smtp@yourdomain.com"
                    />
                    <p className="text-xs text-slate-400">If left blank, the Resend from email will be reused.</p>
                  </div>
                  <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3 md:col-span-2">
                    <div>
                      <p className="font-medium text-slate-900">Use TLS</p>
                      <p className="text-xs text-slate-500">Enable STARTTLS for secure SMTP delivery.</p>
                    </div>
                    <Switch
                      checked={!!emailConfig.smtp_use_tls}
                      onCheckedChange={(checked) => setEmailConfig(prev => ({ ...prev, smtp_use_tls: checked }))}
                    />
                  </div>
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 p-4 space-y-4">
                <div>
                  <p className="font-medium text-slate-900">Send Test Email</p>
                  <p className="text-sm text-slate-500">Verify Resend and SMTP separately with the currently saved settings.</p>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_auto] gap-3 items-end">
                  <div className="space-y-2">
                    <Label>Test Email Address</Label>
                    <Input
                      type="email"
                      value={testEmail}
                      onChange={(e) => setTestEmail(e.target.value)}
                      placeholder="admin@example.com"
                    />
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => handleSendEmailTest("resend")}
                    disabled={emailTestSending.resend}
                  >
                    {emailTestSending.resend ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Sending...</> : "Send Resend Test"}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => handleSendEmailTest("smtp")}
                    disabled={emailTestSending.smtp}
                  >
                    {emailTestSending.smtp ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Sending...</> : "Send SMTP Test"}
                  </Button>
                </div>
                <p className="text-xs text-slate-400">
                  If your SMTP server does not support AUTH, E-Bill will now skip SMTP login and still attempt delivery.
                </p>
              </div>
              <Button type="submit" disabled={emailSaving} className="bg-[#0a4d7a] hover:bg-[#0d65a0] active:bg-[#073554] text-white" data-testid="save-email-btn">
                {emailSaving ? <><RefreshCw className="w-4 h-4 mr-2 animate-spin" />Saving...</> : "Save Email Settings"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </TabsContent>
    </>
  );
}
