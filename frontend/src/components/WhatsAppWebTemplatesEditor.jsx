import { useState, useEffect, useRef } from "react";
import { Button } from "./ui/button";
import { Label } from "./ui/label";
import { Textarea } from "./ui/textarea";
import { toast } from "sonner";
import { RotateCcw, Save, MessageSquare, Sparkles } from "lucide-react";
import {
  DEFAULT_WHATSAPP_WEB_TEMPLATES,
  WHATSAPP_WEB_VARIABLES,
  renderWhatsAppWebMessage,
} from "../lib/whatsappWeb";

const TEMPLATE_SECTIONS = [
  {
    key: "pending_template",
    title: "Pending / Partial Invoice Message",
    hint: "Used when clicking Send via WhatsApp Web for pending or partially paid invoices.",
    sampleStatus: "pending",
  },
  {
    key: "overdue_template",
    title: "Overdue Invoice Reminder Message",
    hint: "Used when sending an overdue invoice via WhatsApp Web.",
    sampleStatus: "overdue",
  },
  {
    key: "paid_template",
    title: "Paid Invoice Receipt Message",
    hint: "Used when sending a paid invoice via WhatsApp Web.",
    sampleStatus: "paid",
  },
];

export default function WhatsAppWebTemplatesEditor({
  authAxios,
  companyName = "Your Service Provider",
  isReadOnly = false,
  initialTemplates = null,
  onSaved,
}) {
  const [templates, setTemplates] = useState({
    pending_template: DEFAULT_WHATSAPP_WEB_TEMPLATES.pending_template,
    overdue_template: DEFAULT_WHATSAPP_WEB_TEMPLATES.overdue_template,
    paid_template: DEFAULT_WHATSAPP_WEB_TEMPLATES.paid_template,
  });
  const [loading, setLoading] = useState(!initialTemplates);
  const [saving, setSaving] = useState(false);
  const [activeKey, setActiveKey] = useState("pending_template");
  const textareaRefs = useRef({});

  const applyLoadedTemplates = (data) => {
    setTemplates({
      pending_template:
        (data?.pending_template || "").trim() || DEFAULT_WHATSAPP_WEB_TEMPLATES.pending_template,
      overdue_template:
        (data?.overdue_template || "").trim() || DEFAULT_WHATSAPP_WEB_TEMPLATES.overdue_template,
      paid_template:
        (data?.paid_template || "").trim() || DEFAULT_WHATSAPP_WEB_TEMPLATES.paid_template,
    });
  };

  useEffect(() => {
    if (initialTemplates) {
      applyLoadedTemplates(initialTemplates);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    authAxios
      .get("/operator/whatsapp-web-templates")
      .then((res) => {
        if (!cancelled) applyLoadedTemplates(res.data);
      })
      .catch(() => {
        if (!cancelled) applyLoadedTemplates({});
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [authAxios, initialTemplates]);

  const insertToken = (token) => {
    const key = activeKey || "pending_template";
    const el = textareaRefs.current[key];
    setTemplates((prev) => {
      const cur = prev[key] || "";
      if (el && typeof el.selectionStart === "number") {
        const start = el.selectionStart;
        const end = el.selectionEnd ?? start;
        return {
          ...prev,
          [key]: `${cur.slice(0, start)}${token}${cur.slice(end)}`,
        };
      }
      return { ...prev, [key]: `${cur}${cur.endsWith(" ") || cur.endsWith("\n") ? "" : " "}${token}` };
    });
    toast.success(`Inserted ${token} into ${key.replace("_template", "")} template`);
  };

  const resetOne = (key) => {
    setTemplates((prev) => ({
      ...prev,
      [key]: DEFAULT_WHATSAPP_WEB_TEMPLATES[key],
    }));
  };

  const handleSave = async (e) => {
    if (e) e.preventDefault();
    setSaving(true);
    try {
      const res = await authAxios.put("/operator/whatsapp-web-templates", templates);
      toast.success("WhatsApp Web templates saved!");
      onSaved?.(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to save templates");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="py-8 text-center text-sm text-slate-500">
        Loading WhatsApp Web templates...
      </div>
    );
  }

  const activeSection = TEMPLATE_SECTIONS.find((s) => s.key === activeKey) || TEMPLATE_SECTIONS[0];
  const samplePreview = renderWhatsAppWebMessage({
    templates,
    invoice: {
      invoice_number: "INV-0042",
      final_amount: 999,
      amount_paid: activeSection.sampleStatus === "paid" ? 999 : 0,
      status: activeSection.sampleStatus,
      payment_link: activeSection.sampleStatus === "paid" ? "" : "https://pay.example.com/inv-42",
    },
    subscriber: { name: "Rajesh Kumar" },
    companyName: companyName || "Your Service Provider",
    publicInvoiceUrl: `${typeof window !== "undefined" ? window.location.origin : "https://ebill.app"}/invoice/INV-0042`,
    formattedDueDate: "15/12/2026",
  });

  return (
    <form onSubmit={handleSave} className="space-y-5">
      <div className="rounded-lg border border-[#0a4d7a]/20 bg-[#e6f0f7] p-3 space-y-2">
        <div className="flex items-center gap-1.5 text-xs font-medium text-[#0a4d7a]">
          <Sparkles className="w-3.5 h-3.5 text-[#0a4d7a]" />
          Click any placeholder below to insert it into the active template editor:
        </div>
        <div className="flex flex-wrap gap-1.5">
          {WHATSAPP_WEB_VARIABLES.map((v) => (
            <button
              key={v.token}
              type="button"
              onClick={() => insertToken(v.token)}
              disabled={isReadOnly}
              title={v.desc}
              className="px-2 py-1 rounded text-xs font-mono bg-white border border-[#e2e8f0] text-[#0a4d7a] hover:bg-[#e6f0f7] transition-colors"
            >
              {v.token}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-4">
        {TEMPLATE_SECTIONS.map((sec) => (
          <div
            key={sec.key}
            className={`rounded-lg border p-3.5 space-y-2 transition-colors ${
              activeKey === sec.key ? "border-emerald-400 bg-emerald-50/20" : "border-slate-200"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <div>
                <Label className="text-sm font-semibold text-slate-800">{sec.title}</Label>
                <p className="text-xs text-slate-500">{sec.hint}</p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => resetOne(sec.key)}
                disabled={isReadOnly}
                className="text-xs text-slate-500 hover:text-slate-800 shrink-0"
              >
                <RotateCcw className="w-3.5 h-3.5 mr-1" />
                Reset Default
              </Button>
            </div>
            <Textarea
              ref={(el) => {
                textareaRefs.current[sec.key] = el;
              }}
              rows={6}
              value={templates[sec.key]}
              onFocus={() => setActiveKey(sec.key)}
              onChange={(e) =>
                setTemplates((prev) => ({
                  ...prev,
                  [sec.key]: e.target.value,
                }))
              }
              disabled={isReadOnly}
              className="font-sans text-sm"
              data-testid={`wa-web-template-${sec.key}`}
            />
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-1.5">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <MessageSquare className="w-3.5 h-3.5 text-emerald-600" />
          Live Preview ({activeSection.title})
        </div>
        <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 bg-white border border-slate-200 rounded p-3 max-h-48 overflow-y-auto">
          {samplePreview}
        </pre>
      </div>

      <div className="flex justify-end pt-2 border-t">
        <Button type="submit" disabled={isReadOnly || saving} data-testid="save-wa-web-templates-btn">
          <Save className="w-4 h-4 mr-2" />
          {saving ? "Saving..." : "Save WhatsApp Web Templates"}
        </Button>
      </div>
    </form>
  );
}
