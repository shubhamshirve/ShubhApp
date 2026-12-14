import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../App";
import { AdminLayout } from "../../components/Layout";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Switch } from "../../components/ui/switch";
import { Textarea } from "../../components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "../../components/ui/dialog";
import { toast } from "sonner";
import {
  Settings, CreditCard, Trash2, Plus, Info,
  Database, RefreshCw, RotateCcw, HardDrive, Clock, AlertTriangle, Shield, MessageCircle, Eye, EyeOff, Download, Lock, CheckCircle2, ExternalLink
} from "lucide-react";
import { GeneralTab } from "../../components/admin/settings/GeneralTab";
import { RemindersTab } from "../../components/admin/settings/RemindersTab";
import { GatewaysTab } from "../../components/admin/settings/GatewaysTab";
import { WhatsappSettingsTab } from "../../components/admin/settings/WhatsappSettingsTab";
import { BackupTab } from "../../components/admin/settings/BackupTab";
import { SecurityTab } from "../../components/admin/settings/SecurityTab";
import { EmailTab } from "../../components/admin/settings/EmailTab";
import { DangerZoneTab } from "../../components/admin/settings/DangerZoneTab";

const DEFAULT_SETTINGS = {
  active_payment_gateway: "razorpay",
  enabled_payment_gateways: ["razorpay", "cashfree", "phonepe"],
  auto_invoice_days_before: 3,
  gst_rate: 18,
  gst_enabled_on_saas_plans: true,
  gst_enabled_on_wallet_topup: true,
  late_fee_percentage: 0,
  referral_discount_percent: 10,
  referral_discount_max_amount: 500,
  referral_reward_percent: 5,
  referral_reward_valid_days: 90,
  maintenance_mode: false,
  maintenance_message: "The app is under maintenance. Updates and automation are temporarily paused.",
  session_timeout_hours: 24,
  cron_backup_time: "03:00",
  cron_expiry_time: "00:05",
  cron_invoice_time: "08:00",
  cron_wallet_time: "09:00",
  cron_reminder_time: "10:00",
  cron_daily_report_time: "09:30",
  welcome_modal_enabled: false,
  welcome_modal_title: "Welcome to E-Bill",
  welcome_modal_content: "",
  welcome_modal_show_for: "all",
  welcome_modal_version: 1,
};

const DEFAULT_EMAIL_CONFIG = {
  resend_api_key: "",
  resend_from_email: "",
  resend_api_key_preview: "",
  is_configured: false,
  smtp_host: "",
  smtp_port: 587,
  smtp_username: "",
  smtp_password: "",
  smtp_from_email: "",
  smtp_use_tls: true,
  is_smtp_configured: false,
};

const CRON_FIELDS = [
  { key: "cron_backup_time", label: "Auto Backup Time", help: "Creates the daily system backup." },
  { key: "cron_expiry_time", label: "Expiry Check Time", help: "Checks expired and read-only operators." },
  { key: "cron_invoice_time", label: "Invoice Generation Time", help: "Creates upcoming invoices automatically." },
  { key: "cron_wallet_time", label: "Wallet Check Time", help: "Checks operator balances and applies suspension rules." },
  { key: "cron_reminder_time", label: "Reminder Processing Time", help: "Sends scheduled WhatsApp payment reminders." },
  { key: "cron_daily_report_time", label: "Daily Operator Report Time", help: "Sends daily billing summary WhatsApp to each operator." },
];

const AdminSettings = () => {
  const { authAxios, user, refreshCurrentUser, clearBrowserCache } = useAuth();
  const navigate = useNavigate();
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [gateways, setGateways] = useState([]);
  const [gatewayPage, setGatewayPage] = useState(1);
  const [operators, setOperators] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showGatewayDialog, setShowGatewayDialog] = useState(false);
  const [gatewayForm, setGatewayForm] = useState({
    gateway_type: "razorpay", api_key: "", api_secret: "", webhook_secret: "", is_active: true, for_operator_id: "platform"
  });

  // Backup state
  const [backups, setBackups] = useState([]);
  const [backupPage, setBackupPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [restoreTarget, setRestoreTarget] = useState(null);
  const [restorePassword, setRestorePassword] = useState("");
  const [restoring, setRestoring] = useState(false);

  // ── Danger Zone (System Reset) ──
  const [resetOtpSent, setResetOtpSent] = useState(false);
  const [resetOtpInput, setResetOtpInput] = useState("");
  const [resetOtpLoading, setResetOtpLoading] = useState(false);
  const [resetExecuteLoading, setResetExecuteLoading] = useState(false);
  const [showResetConfirm, setShowResetConfirm] = useState(false);
  const [resetResult, setResetResult] = useState(null);

  // Change-password state
  const [adminProfileForm, setAdminProfileForm] = useState({ name: "" });
  const [profileSaving, setProfileSaving] = useState(false);
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "", confirm_password: "" });
  const [pwLoading, setPwLoading] = useState(false);
  const [showPw, setShowPw] = useState({ current: false, new: false, confirm: false });
  const [cacheClearing, setCacheClearing] = useState(false);

  // WhatsApp config state
  const [waConfig, setWaConfig] = useState({
    phone_number_id: "",
    access_token: "",
    business_account_id: "",
    webhook_verify_token: "",
    access_token_preview: "",
    webhook_verify_token_preview: "",
    is_configured: false,
  });
  const [waLoading, setWaLoading] = useState(false);
  const [showToken, setShowToken] = useState(false);
  const [showVerifyToken, setShowVerifyToken] = useState(false);

  // WhatsApp template settings state
  const [templateSettings, setTemplateSettings] = useState({
    invoice_template: "",
    reminder_template: "",
    payment_confirmation_template: "",
    partial_payment_template: "",
    announcement_template: "",
    payment_due_reminder_template: "",
    operator_low_balance_template: "",
    operator_account_expiry_template: "",
    operator_renewal_template: "",
    operator_daily_report_template: "",
  });
  const [templateSettingsLoading, setTemplateSettingsLoading] = useState(false);
  const [availableTemplates, setAvailableTemplates] = useState([]);

  // Cron run-now state
  const [cronRunning, setCronRunning] = useState({});
  const [cronStatus, setCronStatus] = useState(null);

  // WhatsApp test message state
  const [testPhone, setTestPhone] = useState("");
  const [testSending, setTestSending] = useState(false);

  // WhatsApp diagnostics state
  const [diagnostics, setDiagnostics] = useState(null);
  const [diagnosticsLoading, setDiagnosticsLoading] = useState(false);

  // Global Reminder settings state
  const [reminderSettings, setReminderSettings] = useState({
    enabled: true,
    remind_before_due: [7, 5, 3, 2, 1],
    remind_on_due: true,
    remind_after_due: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    max_reminders_per_invoice: 20,
  });
  const [reminderSaving, setReminderSaving] = useState(false);

  // Email config state
  const [emailConfig, setEmailConfig] = useState(DEFAULT_EMAIL_CONFIG);
  const [emailSaving, setEmailSaving] = useState(false);
  const [showEmailKey, setShowEmailKey] = useState(false);
  const [testEmail, setTestEmail] = useState("");
  const [emailTestSending, setEmailTestSending] = useState({ resend: false, smtp: false });

  // Security settings state
  const [securitySettings, setSecuritySettings] = useState({
    jwt_secret: "",
    backup_password: "",
    jwt_secret_preview: "",
    backup_password_preview: "",
    is_configured: false,
  });
  const [securitySaving, setSecuritySaving] = useState(false);
  const [showSecurityKeys, setShowSecurityKeys] = useState({ jwt: false, backup: false });

  useEffect(() => {
    setAdminProfileForm({ name: user?.name || "" });
    setTestEmail((prev) => prev || user?.email || "");
  }, [user]);

  useEffect(() => {
    Promise.all([
      fetchSettings(), fetchGateways(), fetchOperators(), fetchBackups(),
      fetchWaConfig(), fetchTemplateSettings(), fetchTemplates(),
      fetchReminderSettings(), fetchEmailConfig(), fetchSecuritySettings(),
      fetchCronStatus()
    ]).finally(() => setLoading(false));
  }, []);

  const fetchSettings = async () => {
    try {
      const res = await authAxios.get("/admin/settings");
      setSettings({ ...DEFAULT_SETTINGS, ...res.data });
    } catch { /* ignore */ }
  };

  const fetchReminderSettings = async () => {
    try {
      const res = await authAxios.get("/admin/reminder-settings");
      setReminderSettings({
        enabled: res.data.enabled ?? true,
        remind_before_due: res.data.remind_before_due || [7, 5, 3, 2, 1],
        remind_on_due: res.data.remind_on_due ?? true,
        remind_after_due: res.data.remind_after_due || [1,2,3,4,5,6,7,8,9,10],
        max_reminders_per_invoice: res.data.max_reminders_per_invoice || 20,
      });
    } catch { /* ignore */ }
  };

  const fetchEmailConfig = async () => {
    try {
      const res = await authAxios.get("/admin/email-settings");
      setEmailConfig({ ...DEFAULT_EMAIL_CONFIG, ...res.data });
    } catch { /* ignore */ }
  };

  const fetchSecuritySettings = async () => {
    try {
      const res = await authAxios.get("/admin/security-settings");
      setSecuritySettings(prev => ({ ...prev, ...res.data }));
    } catch { /* ignore */ }
  };

  const handleSaveSecuritySettings = async (e) => {
    e.preventDefault();
    setSecuritySaving(true);
    try {
      const payload = {};
      ["jwt_secret", "backup_password"].forEach(k => {
        if (securitySettings[k]) payload[k] = securitySettings[k];
      });

      if (Object.keys(payload).length === 0) {
        toast.info("No changes to save");
        setSecuritySaving(false);
        return;
      }

      await authAxios.put("/admin/security-settings", payload);
      toast.success("Security settings updated successfully");
      const cleared = {};
      ["jwt_secret", "backup_password"].forEach(k => cleared[k] = "");
      setSecuritySettings(prev => ({ ...prev, ...cleared }));
      await fetchSecuritySettings();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to save security settings");
    } finally {
      setSecuritySaving(false);
    }
  };

  const handleSaveEmailConfig = async (e) => {
    e.preventDefault();
    const hasResend = Boolean(emailConfig.resend_api_key || emailConfig.is_configured || emailConfig.resend_api_key_preview);
    const hasSmtp = Boolean(emailConfig.smtp_host?.trim());

    if (!hasResend && !hasSmtp) {
      toast.error("Configure either Resend or SMTP to save email settings");
      return;
    }
    if (emailConfig.resend_api_key && !emailConfig.resend_from_email?.trim()) {
      toast.error("Resend from email is required when using Resend");
      return;
    }
    if (emailConfig.smtp_host?.trim() && !((emailConfig.smtp_from_email || emailConfig.resend_from_email || "").trim())) {
      toast.error("SMTP from email is required when SMTP is configured");
      return;
    }
    setEmailSaving(true);
    try {
      await authAxios.put("/admin/email-settings", {
        resend_api_key: emailConfig.resend_api_key,
        resend_from_email: emailConfig.resend_from_email,
        smtp_host: emailConfig.smtp_host,
        smtp_port: Number(emailConfig.smtp_port) || 587,
        smtp_username: emailConfig.smtp_username,
        smtp_password: emailConfig.smtp_password,
        smtp_from_email: emailConfig.smtp_from_email,
        smtp_use_tls: emailConfig.smtp_use_tls,
      });
      await fetchEmailConfig();
      toast.success("Email settings updated successfully");
      setEmailConfig(prev => ({ ...prev, resend_api_key: "", smtp_password: "" }));
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to save email settings");
    } finally {
      setEmailSaving(false);
    }
  };

  const fetchGateways = async () => {
    try {
      const res = await authAxios.get("/admin/payment-gateways");
      setGateways(res.data);
    } catch { /* ignore */ }
  };

  const fetchOperators = async () => {
    try {
      const res = await authAxios.get("/admin/operators");
      setOperators(res.data || []);
    } catch { /* ignore */ }
  };

  const fetchBackups = async () => {
    try {
      const res = await authAxios.get("/admin/backup/list", { params: { per_page: 100 } });
      // Support both paginated response and legacy flat array
      setBackups(Array.isArray(res.data) ? res.data : (res.data.backups || []));
    } catch { /* ignore */ }
  };

  const fetchWaConfig = async () => {
    try {
      const res = await authAxios.get("/admin/whatsapp-config");
      setWaConfig(prev => ({
        ...prev,
        phone_number_id: res.data.phone_number_id || "",
        business_account_id: res.data.business_account_id || "",
        access_token_preview: res.data.access_token_preview || "",
        webhook_verify_token_preview: res.data.webhook_verify_token_preview || "",
        is_configured: res.data.is_configured || false,
      }));
    } catch { /* ignore */ }
  };

  const fetchTemplateSettings = async () => {
    try {
      const res = await authAxios.get("/admin/whatsapp-template-settings");
      setTemplateSettings({
        invoice_template: res.data.invoice_template || "",
        reminder_template: res.data.reminder_template || "",
        payment_confirmation_template: res.data.payment_confirmation_template || "",
        partial_payment_template: res.data.partial_payment_template || "",
        announcement_template: res.data.announcement_template || "",
        payment_due_reminder_template: res.data.payment_due_reminder_template || "",
        operator_low_balance_template: res.data.operator_low_balance_template || "",
        operator_account_expiry_template: res.data.operator_account_expiry_template || "",
        operator_renewal_template: res.data.operator_renewal_template || "",
        operator_daily_report_template: res.data.operator_daily_report_template || "",
      });
    } catch { /* ignore */ }
  };

  const fetchTemplates = async () => {
    try {
      const res = await authAxios.get("/admin/whatsapp-templates");
      setAvailableTemplates(res.data.filter(t => t.is_active));
    } catch { /* ignore */ }
  };

  const handleUpdateWhatsApp = async (e) => {
    e.preventDefault();
    // access_token is only required for the first-time setup.
    // When already configured, leaving it blank keeps the existing token.
    if (!waConfig.phone_number_id) {
      toast.error("Phone Number ID is required");
      return;
    }
    if (!waConfig.is_configured && !waConfig.access_token) {
      toast.error("Access Token is required for initial setup");
      return;
    }
    setWaLoading(true);
    try {
      await authAxios.put("/admin/whatsapp-config", waConfig);
      toast.success("WhatsApp configuration updated");
      setWaConfig(prev => ({ ...prev, access_token: "", webhook_verify_token: "" })); // clear for security
      fetchWaConfig();
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to update WhatsApp config");
    } finally {
      setWaLoading(false);
    }
  };

  const fetchDiagnostics = async () => {
    setDiagnosticsLoading(true);
    setDiagnostics(null);
    try {
      const res = await authAxios.get("/admin/whatsapp-diagnostics");
      setDiagnostics(res.data);
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to fetch diagnostics");
    } finally {
      setDiagnosticsLoading(false);
    }
  };

  const handleSaveTemplateSettings = async () => {
    setTemplateSettingsLoading(true);
    try {
      await authAxios.put("/admin/whatsapp-template-settings", templateSettings);
      toast.success("Template settings saved successfully");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to save template settings");
    } finally {
      setTemplateSettingsLoading(false);
    }
  };

  const handleSendTestMessage = async () => {
    if (!testPhone.trim()) {
      toast.error("Please enter a phone number");
      return;
    }
    setTestSending(true);
    try {
      const res = await authAxios.post("/admin/whatsapp-test", { phone_number: testPhone.trim() });
      toast.success(res.data.message || "Test message sent!");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to send test message");
    } finally {
      setTestSending(false);
    }
  };

  const handleUpdateSettings = async () => {
    try {
      await authAxios.put("/admin/settings", settings);
      await fetchSettings();
      toast.success("Settings updated");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to update settings");
    }
  };

  const handleRunCronNow = async (job) => {
    setCronRunning(prev => ({ ...prev, [job.id]: true }));
    try {
      const res = await authAxios.post(`/admin/cron/${job.endpoint}`);
      const result = res.data;
      if (result?.status === "already_running") {
        toast.info(result.message || `${job.label} is already running in the background.`);
      } else if (result?.queued || result?.status === "started") {
        toast.success(result.message || `${job.label} started in background.`);
      } else {
        const summary = typeof result === "object"
          ? Object.entries(result)
              .filter(([k]) => !["errors"].includes(k))
              .map(([k, v]) => `${k}: ${v}`)
              .join(", ")
          : JSON.stringify(result);
        toast.success(`${job.label} completed — ${summary}`);
      }
    } catch (err) {
      toast.error(err.response?.data?.detail || `Failed to run ${job.label}`);
    } finally {
      setCronRunning(prev => ({ ...prev, [job.id]: false }));
      // Refresh cron status
      try {
        const statusRes = await authAxios.get("/admin/cron/status");
        setCronStatus(statusRes.data?.jobs || []);
      } catch {}
    }
  };

  const fetchCronStatus = async () => {
    try {
      const res = await authAxios.get("/admin/cron/status");
      setCronStatus(res.data?.jobs || []);
    } catch {}
  };

  const VALID_BEFORE = [1, 2, 3, 5, 7];
  const VALID_AFTER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

  const toggleReminderBeforeDay = (day) =>
    setReminderSettings(prev => ({
      ...prev,
      remind_before_due: prev.remind_before_due.includes(day)
        ? prev.remind_before_due.filter(d => d !== day)
        : [...prev.remind_before_due, day],
    }));

  const toggleReminderAfterDay = (day) =>
    setReminderSettings(prev => ({
      ...prev,
      remind_after_due: prev.remind_after_due.includes(day)
        ? prev.remind_after_due.filter(d => d !== day)
        : [...prev.remind_after_due, day],
    }));

  const handleSaveReminderSettings = async () => {
    setReminderSaving(true);
    try {
      await authAxios.put("/admin/reminder-settings", reminderSettings);
      toast.success("Global reminder settings saved");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to save reminder settings");
    } finally {
      setReminderSaving(false);
    }
  };

  const handleAddGateway = async (e) => {
    e.preventDefault();
    if (!gatewayForm.api_key?.trim() || !gatewayForm.api_secret?.trim()) {
      toast.error("API Key and API Secret are required"); return;
    }
    if (gatewayForm.api_key.trim().length < 10) {
      toast.error("Please enter a valid API Key"); return;
    }
    try {
      await authAxios.post("/admin/payment-gateways", {
        ...gatewayForm,
        for_operator_id: gatewayForm.for_operator_id === "platform" ? null : gatewayForm.for_operator_id,
      });
      toast.success("Gateway configured");
      setShowGatewayDialog(false);
      setGatewayForm({ gateway_type: "razorpay", api_key: "", api_secret: "", webhook_secret: "", is_active: true, for_operator_id: "platform" });
      fetchGateways();
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to add gateway");
    }
  };

  const handleDeleteGateway = async (id) => {
    try {
      await authAxios.delete(`/admin/payment-gateways/${id}`);
      toast.success("Gateway removed");
      fetchGateways();
    } catch {
      toast.error("Failed to remove gateway");
    }
  };

  const handleToggleGateway = async (id) => {
    try {
      await authAxios.patch(`/admin/payment-gateways/${id}/toggle`);
      toast.success("Gateway status updated");
      fetchGateways();
    } catch {
      toast.error("Failed to toggle gateway");
    }
  };

  // Backup handlers
  const handleCreateBackup = async () => {
    setCreating(true);
    try {
      const res = await authAxios.post("/admin/backup/create");
      if (res.data?.status === "already_running") {
        toast.info(res.data.message || "Backup is already running in the background.");
      } else if (res.data?.queued || res.data?.status === "started") {
        toast.success(res.data.message || "Backup started in the background.");
        setTimeout(() => fetchBackups(), 2500);
      } else {
        toast.success(`Backup created: ${res.data.backup.filename}`);
        fetchBackups();
      }
    } catch (e) {
      toast.error(e.response?.data?.detail || "Backup failed");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteBackup = async (id) => {
    if (!confirm("Delete this backup permanently?")) return;
    try {
      await authAxios.delete(`/admin/backup/${id}`);
      toast.success("Backup deleted");
      fetchBackups();
    } catch {
      toast.error("Failed to delete backup");
    }
  };

  const handleRestore = async () => {
    if (!restoreTarget || !restorePassword) return;
    setRestoring(true);
    try {
      const res = await authAxios.post(`/admin/backup/restore/${restoreTarget.id}`, { password: restorePassword });
      if (res.data?.status === "already_running") {
        toast.info(res.data.message || "Restore is already running in the background.");
      } else if (res.data?.queued || res.data?.status === "started") {
        toast.success(res.data.message || "Backup restore started in the background.");
      } else {
        toast.success(`Restored — ${res.data.records_restored} records across ${res.data.collections_restored.length} collections`);
      }
      setRestoreTarget(null);
      setRestorePassword("");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Restore failed");
    } finally {
      setRestoring(false);
    }
  };

  const formatSize = (kb) => kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB` : `${kb} KB`;
  const formatDate = (iso) => new Date(iso).toLocaleString();

  const handleDownload = async (backup) => {
    try {
      const res = await authAxios.get(`/admin/backup/download/${backup.id}`, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: "application/gzip" }));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", backup.filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      toast.error("Download failed");
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (pwForm.new_password !== pwForm.confirm_password) {
      toast.error("New passwords do not match");
      return;
    }
    if (pwForm.new_password.length < 6) {
      toast.error("New password must be at least 6 characters");
      return;
    }
    setPwLoading(true);
    try {
      await authAxios.put("/auth/change-password", {
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
      });
      toast.success("Password changed successfully");
      setPwForm({ current_password: "", new_password: "", confirm_password: "" });
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to change password");
    } finally {
      setPwLoading(false);
    }
  };

  const handleUpdateAdminProfile = async (e) => {
    e.preventDefault();
    if (!adminProfileForm.name.trim() || adminProfileForm.name.trim().length < 2) {
      toast.error("Admin name must be at least 2 characters");
      return;
    }
    setProfileSaving(true);
    try {
      await authAxios.put("/auth/profile", {
        name: adminProfileForm.name.trim(),
      });
      await refreshCurrentUser();
      toast.success("Admin name updated successfully");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to update admin name");
    } finally {
      setProfileSaving(false);
    }
  };

  const handleClearBrowserCache = async () => {
    setCacheClearing(true);
    try {
      await clearBrowserCache();
      toast.success("Browser cache cleared. Reloading fresh data...");
      window.setTimeout(() => window.location.reload(), 200);
    } catch (error) {
      toast.error("Failed to clear browser cache");
    } finally {
      setCacheClearing(false);
    }
  };

  const handleSendEmailTest = async (provider) => {
    const normalizedEmail = testEmail.trim();
    if (!normalizedEmail) {
      toast.error("Enter a test email address first");
      return;
    }

    setEmailTestSending((prev) => ({ ...prev, [provider]: true }));
    try {
      const endpoint = provider === "resend" ? "/admin/email-settings/test-resend" : "/admin/email-settings/test-smtp";
      const res = await authAxios.post(endpoint, { email: normalizedEmail });
      toast.success(res.data.message || "Test email sent successfully");
    } catch (error) {
      toast.error(error.response?.data?.detail || "Failed to send test email");
    } finally {
      setEmailTestSending((prev) => ({ ...prev, [provider]: false }));
    }
  };

  // ── Danger Zone handlers ────────────────────────────────────────────────
  const handleRequestResetOTP = async () => {
    setResetOtpLoading(true);
    try {
      const res = await authAxios.post("/admin/reset/request-otp");
      toast.success(res.data.message);
      setResetOtpSent(true);
      setResetOtpInput("");
      setResetResult(null);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to send OTP");
    } finally {
      setResetOtpLoading(false);
    }
  };

  const handleExecuteReset = async () => {
    if (!resetOtpInput.trim()) { toast.error("Enter the OTP first"); return; }
    setResetExecuteLoading(true);
    try {
      const res = await authAxios.post("/admin/reset/execute", { otp: resetOtpInput.trim() });
      setResetResult({ success: true, message: res.data.message, summary: res.data.summary });
      toast.success("System reset complete");
      setShowResetConfirm(false);
      setResetOtpSent(false);
      setResetOtpInput("");
    } catch (err) {
      setResetResult({ success: false, message: err.response?.data?.detail || "Reset failed" });
      toast.error(err.response?.data?.detail || "Reset failed");
    } finally {
      setResetExecuteLoading(false);
    }
  };

  if (loading) {
    return (
      <AdminLayout title="Settings">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
        </div>
      </AdminLayout>
    );
  }

  return (
    <AdminLayout title="Platform Settings">
      <div className="space-y-6 animate-fade-in">
        <Tabs defaultValue="general">
          <TabsList>
            <TabsTrigger value="general">General</TabsTrigger>
            <TabsTrigger value="reminders">Reminders</TabsTrigger>
            <TabsTrigger value="gateways">Payment Gateways</TabsTrigger>
            <TabsTrigger value="whatsapp" data-testid="tab-whatsapp">WhatsApp</TabsTrigger>
            <TabsTrigger value="backup">Backup & Restore</TabsTrigger>
            <TabsTrigger value="security">Security</TabsTrigger>
            <TabsTrigger value="email">Email API</TabsTrigger>
            <TabsTrigger value="danger" className="text-red-600 data-[state=active]:text-red-700">Danger Zone</TabsTrigger>
          </TabsList>


          <GeneralTab
            settings={settings}
            setSettings={setSettings}
            CRON_FIELDS={CRON_FIELDS}
            cronStatus={cronStatus}
            cronRunning={cronRunning}
            fetchCronStatus={fetchCronStatus}
            handleRunCronNow={handleRunCronNow}
            handleUpdateSettings={handleUpdateSettings}
          />

          <RemindersTab
            reminderSettings={reminderSettings}
            setReminderSettings={setReminderSettings}
            reminderSaving={reminderSaving}
            toggleReminderBeforeDay={toggleReminderBeforeDay}
            toggleReminderAfterDay={toggleReminderAfterDay}
            handleSaveReminderSettings={handleSaveReminderSettings}
          />

          <GatewaysTab
            gateways={gateways}
            gatewayPage={gatewayPage}
            setGatewayPage={setGatewayPage}
            operators={operators}
            showGatewayDialog={showGatewayDialog}
            setShowGatewayDialog={setShowGatewayDialog}
            gatewayForm={gatewayForm}
            setGatewayForm={setGatewayForm}
            handleAddGateway={handleAddGateway}
            handleDeleteGateway={handleDeleteGateway}
            handleToggleGateway={handleToggleGateway}
          />

          <WhatsappSettingsTab
            navigate={navigate}
            waConfig={waConfig}
            setWaConfig={setWaConfig}
            waLoading={waLoading}
            showToken={showToken}
            setShowToken={setShowToken}
            showVerifyToken={showVerifyToken}
            setShowVerifyToken={setShowVerifyToken}
            diagnostics={diagnostics}
            diagnosticsLoading={diagnosticsLoading}
            fetchDiagnostics={fetchDiagnostics}
            handleUpdateWhatsApp={handleUpdateWhatsApp}
            templateSettings={templateSettings}
            setTemplateSettings={setTemplateSettings}
            templateSettingsLoading={templateSettingsLoading}
            availableTemplates={availableTemplates}
            handleSaveTemplateSettings={handleSaveTemplateSettings}
            testPhone={testPhone}
            setTestPhone={setTestPhone}
            testSending={testSending}
            handleSendTestMessage={handleSendTestMessage}
          />

          <BackupTab
            backups={backups}
            backupPage={backupPage}
            setBackupPage={setBackupPage}
            creating={creating}
            settings={settings}
            DEFAULT_SETTINGS={DEFAULT_SETTINGS}
            fetchBackups={fetchBackups}
            handleCreateBackup={handleCreateBackup}
            handleDownload={handleDownload}
            handleDeleteBackup={handleDeleteBackup}
            restoreTarget={restoreTarget}
            setRestoreTarget={setRestoreTarget}
            restorePassword={restorePassword}
            setRestorePassword={setRestorePassword}
            restoring={restoring}
            handleRestore={handleRestore}
            formatDate={formatDate}
            formatSize={formatSize}
          />

          <SecurityTab
            adminProfileForm={adminProfileForm}
            setAdminProfileForm={setAdminProfileForm}
            profileSaving={profileSaving}
            handleUpdateAdminProfile={handleUpdateAdminProfile}
            pwForm={pwForm}
            setPwForm={setPwForm}
            pwLoading={pwLoading}
            showPw={showPw}
            setShowPw={setShowPw}
            handleChangePassword={handleChangePassword}
            securitySettings={securitySettings}
            setSecuritySettings={setSecuritySettings}
            securitySaving={securitySaving}
            showSecurityKeys={showSecurityKeys}
            setShowSecurityKeys={setShowSecurityKeys}
            handleSaveSecuritySettings={handleSaveSecuritySettings}
            cacheClearing={cacheClearing}
            handleClearBrowserCache={handleClearBrowserCache}
          />

          <EmailTab
            emailConfig={emailConfig}
            setEmailConfig={setEmailConfig}
            emailSaving={emailSaving}
            showEmailKey={showEmailKey}
            setShowEmailKey={setShowEmailKey}
            handleSaveEmailConfig={handleSaveEmailConfig}
            testEmail={testEmail}
            setTestEmail={setTestEmail}
            emailTestSending={emailTestSending}
            handleSendEmailTest={handleSendEmailTest}
          />

          <DangerZoneTab
            resetResult={resetResult}
            showResetConfirm={showResetConfirm}
            setShowResetConfirm={setShowResetConfirm}
            resetOtpSent={resetOtpSent}
            setResetOtpSent={setResetOtpSent}
            resetOtpInput={resetOtpInput}
            setResetOtpInput={setResetOtpInput}
            resetOtpLoading={resetOtpLoading}
            resetExecuteLoading={resetExecuteLoading}
            handleRequestResetOTP={handleRequestResetOTP}
            handleExecuteReset={handleExecuteReset}
          />
        </Tabs>
      </div>
    </AdminLayout>
  );
};

export default AdminSettings;
