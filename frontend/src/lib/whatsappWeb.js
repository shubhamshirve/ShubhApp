export const DEFAULT_WHATSAPP_WEB_TEMPLATES = {
  pending_template:
    `Hello {subscriber_name}! 👋\n\n` +
    `Here is your invoice from *{company_name}*.\n\n` +
    `🧾 *Invoice #{invoice_number}*\n` +
    `💰 Amount: *{amount}*\n` +
    `📅 Due Date: {due_date}\n` +
    `📊 Status: {status}\n\n` +
    `📄 View your invoice online:\n{invoice_url}\n` +
    `{payment_link_section}\n` +
    `For any queries, feel free to reach out.\n\nThank you! 🙏`,

  overdue_template:
    `Hello {subscriber_name}! 👋\n\n` +
    `Gentle reminder that your invoice from *{company_name}* is overdue.\n\n` +
    `🧾 *Invoice #{invoice_number}*\n` +
    `💰 Amount Due: *{balance_due}*\n` +
    `📅 Due Date: {due_date}\n` +
    `📊 Status: {status}\n\n` +
    `📄 View & pay your invoice online:\n{invoice_url}\n` +
    `{payment_link_section}\n` +
    `Please clear the payment at the earliest to avoid service interruption.\n\nThank you! 🙏`,

  paid_template:
    `Hello {subscriber_name}! 👋\n\n` +
    `Thank you for your payment to *{company_name}*!\n\n` +
    `🧾 *Invoice #{invoice_number}*\n` +
    `💰 Amount Paid: *{amount}*\n` +
    `📅 Due Date: {due_date}\n` +
    `📊 Status: {status}\n\n` +
    `📄 Download receipt / invoice online:\n{invoice_url}\n\n` +
    `Thank you for staying connected with us! 🙏`,
};

export const WHATSAPP_WEB_VARIABLES = [
  { token: "{subscriber_name}", desc: "Subscriber name" },
  { token: "{company_name}", desc: "Your business name" },
  { token: "{invoice_number}", desc: "Invoice number" },
  { token: "{amount}", desc: "Invoice total amount" },
  { token: "{amount_paid}", desc: "Amount paid so far" },
  { token: "{balance_due}", desc: "Remaining due amount" },
  { token: "{due_date}", desc: "Invoice due date" },
  { token: "{status}", desc: "Invoice status label" },
  { token: "{invoice_url}", desc: "Public invoice URL" },
  { token: "{payment_link}", desc: "Gateway payment link (if any)" },
  { token: "{payment_link_section}", desc: "Pay online block (auto-hidden if no link)" },
];

/**
 * Strip unpaired UTF-16 surrogates (which break encodeURIComponent or turn into U+FFFD),
 * normalize CRLF line endings, and NFC-normalize valid emojis/Unicode text.
 */
export function normalizeWhatsAppText(text) {
  const raw = String(text ?? "").replace(/\r\n?/g, "\n");
  // Remove any lone high/low surrogates while keeping valid surrogate pairs (all emojis intact)
  let sanitized = "";
  for (let i = 0; i < raw.length; i += 1) {
    const code = raw.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      const next = raw.charCodeAt(i + 1);
      if (next >= 0xdc00 && next <= 0xdfff) {
        sanitized += raw[i] + raw[i + 1];
        i += 1;
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      // Skip unpaired low surrogate
    } else if (code !== 0xfffd) {
      sanitized += raw[i];
    }
  }
  return sanitized.normalize("NFC");
}

export function renderWhatsAppWebMessage({
  templates = {},
  invoice = {},
  subscriber = {},
  companyName = "Your Service Provider",
  publicInvoiceUrl = "",
  formattedDueDate = "N/A",
}) {
  const status = String(invoice.status || "pending").toLowerCase();
  const templateKey =
    status === "paid"
      ? "paid_template"
      : status === "overdue"
      ? "overdue_template"
      : "pending_template";

  const template =
    (templates?.[templateKey] && templates[templateKey].trim()) ||
    DEFAULT_WHATSAPP_WEB_TEMPLATES[templateKey];

  const finalAmt = Number(invoice.final_amount || 0);
  const paidAmt = Number(invoice.amount_paid || (status === "paid" ? finalAmt : 0));
  const balanceAmt = Math.max(0, finalAmt - paidAmt);

  const fmtInr = (val) =>
    `₹${Number(val || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

  const statusLabel =
    status === "paid"
      ? "✅ Paid"
      : status === "overdue"
      ? "⚠️ Overdue"
      : status === "partial"
      ? "⏳ Partially Paid"
      : "🕐 Pending";

  const paymentLink = invoice.payment_link || "";
  const paymentLinkSection = paymentLink ? `\n💳 Pay online:\n${paymentLink}\n` : "";

  const replacements = {
    "{subscriber_name}": subscriber?.name || "Customer",
    "{company_name}": companyName || "Your Service Provider",
    "{invoice_number}": invoice?.invoice_number || "",
    "{amount}": fmtInr(finalAmt),
    "{amount_paid}": fmtInr(paidAmt),
    "{balance_due}": fmtInr(balanceAmt),
    "{due_date}": formattedDueDate || "N/A",
    "{status}": statusLabel,
    "{invoice_url}": publicInvoiceUrl || "",
    "{payment_link}": paymentLink,
    "{payment_link_section}": paymentLinkSection,
  };

  let rendered = template;
  for (const [token, value] of Object.entries(replacements)) {
    rendered = rendered.split(token).join(value);
  }
  // Collapse 3+ consecutive newlines caused by optional blocks into cleanly spaced double newlines
  rendered = rendered.replace(/\n{3,}/g, "\n\n").trim();
  return normalizeWhatsAppText(rendered);
}

/**
 * Build a WhatsApp Web / app URL that preserves UTF-8 emojis without passing through
 * the wa.me shortener redirect (which corrupts 4-byte emojis into U+FFFD on desktop WhatsApp Web).
 */
export function buildWhatsAppWebUrl(rawPhone, message) {
  let phone = String(rawPhone || "").replace(/[^0-9]/g, "");
  if (phone.length === 10) phone = `91${phone}`;
  const cleanMessage = normalizeWhatsAppText(message);
  const encodedText = encodeURIComponent(cleanMessage);
  const isMobile =
    typeof navigator !== "undefined" &&
    /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(
      navigator.userAgent || ""
    );

  if (isMobile) {
    return `https://api.whatsapp.com/send?phone=${phone}&text=${encodedText}`;
  }
  return `https://web.whatsapp.com/send?phone=${phone}&text=${encodedText}`;
}
