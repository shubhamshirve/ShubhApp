"""All Pydantic models for the application."""
import re

from pydantic import Field, EmailStr, ConfigDict, field_validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from sanitization import SanitizedModel


def _empty_to_none(v):
    """Convert empty strings to None for optional fields."""
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


GST_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]$")
IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
PAN_PATTERN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")

# Valid business types
BUSINESS_TYPES = [
    "Sole Proprietorship",
    "Partnership",
    "LLP",
    "Private Limited",
    "Public Limited",
    "Others"
]


def _normalize_phone(value: Optional[str], *, required: bool = False) -> Optional[str]:
    if value is None:
        if required:
            raise ValueError("Phone number is required")
        return None

    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) == 10:
        return digits
    if len(digits) == 12 and digits.startswith("91"):
        return digits
    raise ValueError("Phone number must be a valid 10-digit Indian mobile or 12-digit number with country code")


def _normalize_gst(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    gst = value.upper()
    if not GST_PATTERN.fullmatch(gst):
        raise ValueError("GST number must be a valid 15-character GSTIN")
    return gst


def _normalize_ifsc(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    ifsc = value.upper()
    if not IFSC_PATTERN.fullmatch(ifsc):
        raise ValueError("IFSC code must be a valid 11-character IFSC")
    return ifsc


def _normalize_pan(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    pan = value.upper()
    if not PAN_PATTERN.fullmatch(pan):
        raise ValueError("PAN must be a valid 10-character PAN (e.g., ABCDE1234F)")
    return pan


def _validate_business_type(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if value not in BUSINESS_TYPES:
        raise ValueError(f"Business type must be one of: {', '.join(BUSINESS_TYPES)}")
    return value


# ============== USER MODELS ==============

class UserBase(SanitizedModel):
    email: EmailStr
    name: str
    phone: Optional[str] = None

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        return _normalize_phone(value)


class UserCreate(UserBase):
    password: str
    role: str = "operator"


class UserLogin(SanitizedModel):
    _unsanitized_fields = {"password"}
    email: EmailStr
    password: str


class UserResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: str
    name: str
    phone: Optional[str] = None
    role: str
    operator_id: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)
    is_demo: bool = False
    status: str = "active"
    impersonated_by: Optional[str] = None
    created_at: datetime


class TokenResponse(SanitizedModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ============== OPERATOR MODELS ==============

class OperatorCreate(SanitizedModel):
    _unsanitized_fields = {"password"}
    company_name: str
    owner_name: str
    email: EmailStr
    phone: str
    password: str
    business_type: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    address: Optional[str] = None
    charge_gst: bool = False
    bank_account_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc: Optional[str] = None
    bank_name: Optional[str] = None
    upi_id: Optional[str] = None
    referral_code: Optional[str] = None  # code used during registration

    @field_validator("gst_number", "pan_number", "address", "bank_account_name", "bank_account_number", "bank_ifsc", "bank_name", "business_type", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        return _empty_to_none(v)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        return _normalize_phone(value, required=True)

    @field_validator("gst_number")
    @classmethod
    def normalize_gst(cls, value):
        return _normalize_gst(value)

    @field_validator("pan_number")
    @classmethod
    def normalize_pan(cls, value):
        return _normalize_pan(value)

    @field_validator("bank_ifsc")
    @classmethod
    def normalize_ifsc(cls, value):
        return _normalize_ifsc(value)

    @field_validator("business_type")
    @classmethod
    def validate_business_type(cls, value):
        return _validate_business_type(value)


class OperatorUpdate(SanitizedModel):
    company_name: Optional[str] = None
    owner_name: Optional[str] = None
    phone: Optional[str] = None
    business_type: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    address: Optional[str] = None
    charge_gst: Optional[bool] = None
    bank_account_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc: Optional[str] = None
    bank_name: Optional[str] = None
    upi_id: Optional[str] = None
    status: Optional[str] = None

    @field_validator("gst_number", "pan_number", "address", "bank_account_name", "bank_account_number", "bank_ifsc", "bank_name", "business_type", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        return _empty_to_none(v)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        return _normalize_phone(value)

    @field_validator("gst_number")
    @classmethod
    def normalize_gst(cls, value):
        return _normalize_gst(value)

    @field_validator("pan_number")
    @classmethod
    def normalize_pan(cls, value):
        return _normalize_pan(value)

    @field_validator("bank_ifsc")
    @classmethod
    def normalize_ifsc(cls, value):
        return _normalize_ifsc(value)

    @field_validator("business_type")
    @classmethod
    def validate_business_type(cls, value):
        return _validate_business_type(value)


class OperatorResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    company_name: str
    owner_name: Optional[str] = ""
    email: str
    phone: str
    business_type: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    address: Optional[str] = None
    charge_gst: bool = False
    bank_account_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc: Optional[str] = None
    bank_name: Optional[str] = None
    status: Optional[str] = "active"
    saas_plan_id: Optional[str] = None
    saas_plan_name: Optional[str] = None
    trial_ends_at: Optional[datetime] = None
    subscription_ends_at: Optional[datetime] = None
    is_read_only: bool = False
    max_staff: Optional[int] = None
    subscriber_count: Optional[int] = 0
    active_addons: Optional[List[str]] = None
    addon_expiry: Optional[Dict[str, str]] = None
    referral_code: Optional[str] = None
    referred_by_code: Optional[str] = None
    upi_id: Optional[str] = None
    wallet_suspended: bool = False
    created_at: datetime


class AdminOperatorCreate(SanitizedModel):
    _unsanitized_fields = {"password"}
    company_name: str
    owner_name: str
    email: EmailStr
    phone: str
    password: str
    business_type: Optional[str] = None
    gst_number: Optional[str] = None
    pan_number: Optional[str] = None
    address: Optional[str] = None
    charge_gst: bool = False
    bank_account_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc: Optional[str] = None
    bank_name: Optional[str] = None
    upi_id: Optional[str] = None
    saas_plan_id: str
    status: str = "active"  # active, trial, suspended
    subscription_months: int = 1

    @field_validator("gst_number", "pan_number", "address", "bank_account_name", "bank_account_number", "bank_ifsc", "bank_name", "business_type", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        return _empty_to_none(v)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        return _normalize_phone(value, required=True)

    @field_validator("gst_number")
    @classmethod
    def normalize_gst(cls, value):
        return _normalize_gst(value)

    @field_validator("pan_number")
    @classmethod
    def normalize_pan(cls, value):
        return _normalize_pan(value)

    @field_validator("bank_ifsc")
    @classmethod
    def normalize_ifsc(cls, value):
        return _normalize_ifsc(value)

    @field_validator("business_type")
    @classmethod
    def validate_business_type(cls, value):
        return _validate_business_type(value)


class ExtendSubscriptionRequest(SanitizedModel):
    months: Optional[int] = None
    custom_date: Optional[str] = None


# ============== SAAS PLAN MODELS ==============


class SaaSPlanCreate(SanitizedModel):
    name: str
    monthly_price: float  # GST inclusive monthly fixed price
    per_invoice_price: float = 10.0  # Amount deducted from wallet per invoice generated
    included_addons: List[str] = []
    max_subscribers: int = 99999
    max_staff: int = 999


class SaaSPlanResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    monthly_price: float
    per_invoice_price: float = 10.0
    max_subscribers: int
    max_staff: int
    included_addons: List[str] = []
    status: str
    created_at: datetime


# ============== SUBSCRIBER MODELS ==============

class SubscriberPlan(SanitizedModel):
    plan_id: str
    plan_name: Optional[str] = None
    # ── Tenure chosen at assignment time ──────────────────────────────────────
    selected_validity: Optional[str] = None  # monthly/quarterly/half_yearly/yearly — overrides plan.validity
    # ── Expiry-date billing (new) ──────────────────────────────────────────────
    plan_start_date: Optional[str] = None   # YYYY-MM-DD — when this plan period began
    plan_expiry_date: Optional[str] = None  # YYYY-MM-DD — when this plan period ends (auto-calculated)
    # ── Legacy field (backward compat only, no longer drives billing) ──────────
    billing_date: Optional[int] = None      # Day of month 1-28, kept for existing records
    discount: float = 0
    discount_validity: Optional[str] = None  # Tenure for which `discount` was configured
    status: str = "active"  # active, inactive


class SubscriberCreate(SanitizedModel):
    name: str
    whatsapp_number: str
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    cable_hardware_id: Optional[str] = None
    internet_hardware_id: Optional[str] = None
    plans: List[SubscriberPlan]
    generate_first_invoice: bool = False  # If True, create the first invoice on subscriber creation

    @field_validator("email", "address", "cable_hardware_id", "internet_hardware_id", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        return _empty_to_none(v)

    @field_validator("whatsapp_number")
    @classmethod
    def normalize_whatsapp(cls, value):
        return _normalize_phone(value, required=True)


class SubscriberResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    whatsapp_number: str
    email: Optional[str] = None
    address: Optional[str] = None
    cable_hardware_id: Optional[str] = None
    internet_hardware_id: Optional[str] = None
    plans: List[SubscriberPlan] = Field(default_factory=list)
    status: str
    operator_id: str
    created_at: datetime


# ============== OPERATOR PLAN MODELS ==============

class OperatorPlanCreate(SanitizedModel):
    name: str
    price: float
    buying_cost: Optional[float] = Field(default=None, ge=0)
    validity: str  # base validity — determines what the price refers to
    available_validities: List[str] = Field(default_factory=list)  # tenures the plan can be assigned with
    tax_percentage: float = 0
    tax_type: str = "none"  # inclusive, exclusive, none
    description: Optional[str] = None

    @field_validator("buying_cost", mode="before")
    @classmethod
    def _coerce_buying_cost(cls, v):
        if v is None or v == "":
            return None
        return float(v)


class OperatorPlanResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    price: float
    buying_cost: Optional[float] = None
    validity: str
    available_validities: List[str] = Field(default_factory=list)
    tax_percentage: float = 0
    tax_type: str = "none"
    description: Optional[str] = None
    status: str
    operator_id: str
    created_at: datetime


# ============== INVOICE MODELS ==============

class InvoiceLineItem(SanitizedModel):
    plan_id: Optional[str] = None
    plan_name: Optional[str] = None
    plan_description: Optional[str] = None  # Plan description from operator_plans
    selected_validity: Optional[str] = None  # tenure used for this line item
    description: Optional[str] = None  # Used for custom items when plan_id is None
    is_custom: bool = False  # True for custom/ad-hoc line items not linked to a plan
    base_amount: float
    buying_cost: Optional[float] = Field(default=None, ge=0)
    discount: float = 0
    tax_amount: float = 0
    final_amount: Optional[float] = None
    service_start_date: datetime
    service_end_date: datetime


class InvoiceCreate(SanitizedModel):
    subscriber_id: str
    line_items: List[InvoiceLineItem]
    due_date: datetime
    invoice_date: Optional[datetime] = None
    sync_subscriber_plan: bool = True


class InvoiceUpdate(SanitizedModel):
    subscriber_id: str
    line_items: List[InvoiceLineItem]
    due_date: datetime
    invoice_date: Optional[datetime] = None
    sync_subscriber_plan: bool = True


class InvoiceStatusUpdate(SanitizedModel):
    status: str
    payment_mode: Optional[str] = None
    payment_date: Optional[datetime] = None
    amount_paid: Optional[float] = None  # For partial payments
    update_plan_dates: bool = False  # Restart plan start/end dates from payment_date (overdue -> paid)


class InvoiceResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    invoice_number: str
    subscriber_id: str
    subscriber_name: Optional[str] = None
    line_items: List[InvoiceLineItem] = Field(default_factory=list)
    base_amount: float
    discount: float
    tax_amount: float
    final_amount: float
    due_date: datetime
    invoice_date: Optional[datetime] = None
    status: str  # pending, partial, paid, overdue, cancelled, consolidated
    payment_id: Optional[str] = None
    payment_mode: Optional[str] = None
    paid_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancelled_by_role: Optional[str] = None
    operator_id: str
    created_at: datetime
    amount_paid: float = 0.0
    payments_received: List[dict] = Field(default_factory=list)
    consolidated_into: Optional[str] = None  # invoice_id of newer invoice this was rolled into


class PaymentLinkCreate(SanitizedModel):
    invoice_id: str


class PaymentLinkResponse(SanitizedModel):
    payment_link: str
    payment_link_id: str
    qr_code: str
    amount: float


# ============== STAFF MODELS ==============

class StaffCreate(SanitizedModel):
    _unsanitized_fields = {"password"}
    name: str
    email: EmailStr
    password: str
    phone: Optional[str] = None
    salary: float = Field(default=0.0, ge=0)
    permissions: List[str] = []

    @field_validator("salary", mode="before")
    @classmethod
    def _coerce_staff_salary_create(cls, v):
        if v is None or v == "":
            return 0.0
        return float(v)

    @field_validator("phone", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        return _empty_to_none(v)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        return _normalize_phone(value)


class StaffResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    email: str
    phone: Optional[str] = None
    salary: float = 0.0
    role: str = "staff"
    permissions: List[str]
    operator_id: str
    status: str
    created_at: datetime




class StaffUpdate(SanitizedModel):
    _unsanitized_fields = {"password"}
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    phone: Optional[str] = None
    salary: Optional[float] = Field(default=None, ge=0)
    permissions: Optional[List[str]] = None
    status: Optional[str] = None

    @field_validator("salary", mode="before")
    @classmethod
    def _coerce_staff_salary_update(cls, v):
        if v is None or v == "":
            return None
        return float(v)

    @field_validator("phone", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        return _empty_to_none(v)

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        return _normalize_phone(value)


# ============== EXPENSE MODELS ==============

class ExpenseCreate(SanitizedModel):
    category: str  # daily_expense, material_cost, salary
    title: str
    amount: float = Field(gt=0)
    expense_date: str  # YYYY-MM-DD
    payment_mode: str = "cash"
    notes: Optional[str] = None
    staff_id: Optional[str] = None
    salary_month: Optional[str] = None  # YYYY-MM

    @field_validator("notes", "staff_id", "salary_month", mode="before")
    @classmethod
    def _empty_optional_to_none(cls, v):
        return _empty_to_none(v)


class ExpenseUpdate(SanitizedModel):
    category: Optional[str] = None
    title: Optional[str] = None
    amount: Optional[float] = Field(default=None, gt=0)
    expense_date: Optional[str] = None
    payment_mode: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("notes", mode="before")
    @classmethod
    def _empty_notes_to_none(cls, v):
        return _empty_to_none(v)


class ExpenseResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    operator_id: str
    category: str
    title: str
    amount: float
    expense_date: str
    payment_mode: str = "cash"
    notes: Optional[str] = None
    staff_id: Optional[str] = None
    salary_month: Optional[str] = None
    is_auto_salary: bool = False
    is_manual_override: bool = False
    created_by_id: Optional[str] = None
    created_by_name: Optional[str] = None
    created_by_role: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

# ============== AUDIT LOG MODELS ==============

class AuditLogResponse(SanitizedModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    user_id: str
    user_name: str
    role: str
    action: str
    module: str
    old_value: Optional[Dict] = None
    new_value: Optional[Dict] = None
    ip_address: Optional[str] = None
    operator_id: Optional[str] = None
    created_at: datetime


# ============== ADMIN / SETTINGS MODELS ==============

class GlobalSettingsUpdate(SanitizedModel):
    active_payment_gateway: Optional[str] = None  # Default fallback: razorpay, cashfree, phonepe
    enabled_payment_gateways: Optional[List[str]] = None  # Multiple gateways enabled together
    notification_enabled: bool = True
    auto_invoice_days_before: int = 3
    late_fee_percentage: float = 0
    gst_rate: float = 18
    gst_enabled_on_saas_plans: bool = True    # Apply GST on SaaS plan purchases/renewals
    gst_enabled_on_wallet_topup: bool = True  # Apply GST on operator wallet top-ups
    referral_discount_percent: float = 10
    referral_discount_max_amount: float = 500
    referral_reward_percent: float = 5
    referral_reward_valid_days: int = 90
    maintenance_mode: bool = False
    maintenance_message: Optional[str] = "The app is under maintenance. Updates and automation are temporarily paused."
    session_timeout_hours: float = 24.0
    cron_backup_time: str = "03:00"
    cron_expiry_time: str = "00:05"
    cron_invoice_time: str = "08:00"
    cron_wallet_time: str = "09:00"
    cron_reminder_time: str = "10:00"
    cron_daily_report_time: str = "09:30"
    # Welcome Modal settings
    welcome_modal_enabled: bool = False
    welcome_modal_title: Optional[str] = "Welcome to E-Bill"
    welcome_modal_content: Optional[str] = None
    welcome_modal_show_for: str = "all"  # all | operators | admins
    welcome_modal_version: int = 1

    @field_validator(
        "cron_backup_time", "cron_expiry_time", "cron_invoice_time",
        "cron_wallet_time", "cron_reminder_time", "cron_daily_report_time"
    )
    @classmethod
    def validate_cron_time(cls, value):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value or ""):
            raise ValueError("Cron time must be in HH:MM 24-hour format")
        return value


class EmailSettingsUpdate(SanitizedModel):
    _unsanitized_fields = {"resend_api_key", "smtp_password"}
    resend_api_key: Optional[str] = None
    resend_from_email: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_from_email: Optional[str] = None
    smtp_use_tls: bool = True


class EmailTestRequest(SanitizedModel):
    email: EmailStr


class AdminPaymentGatewayConfig(SanitizedModel):
    _unsanitized_fields = {"api_secret", "webhook_secret"}
    gateway_type: str  # razorpay, cashfree, phonepe
    api_key: str
    api_secret: str
    webhook_secret: Optional[str] = None
    is_active: bool = True
    for_operator_id: Optional[str] = None


class SecuritySettingsUpdate(SanitizedModel):
    _unsanitized_fields = {"jwt_secret", "backup_password"}
    jwt_secret: Optional[str] = None
    backup_password: Optional[str] = None


class SecuritySettingsResponse(SanitizedModel):
    jwt_secret_preview: str = ""
    backup_password_preview: str = ""
    is_configured: bool = False


class EnvSettingsUpdate(SanitizedModel):
    _unsanitized_fields = {
        "jwt_secret", "backup_password",
        "razorpay_key_id", "razorpay_key_secret",
        "resend_api_key", "resend_from_email",
        "whatsapp_phone_number_id", "whatsapp_access_token", "whatsapp_business_account_id"
    }
    jwt_secret: Optional[str] = None
    backup_password: Optional[str] = None
    razorpay_key_id: Optional[str] = None
    razorpay_key_secret: Optional[str] = None
    resend_api_key: Optional[str] = None
    resend_from_email: Optional[str] = None
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    whatsapp_business_account_id: Optional[str] = None


class AdminEnvSettingsResponse(SanitizedModel):
    jwt_secret_preview: str = ""
    backup_password_preview: str = ""
    razorpay_key_id_preview: str = ""
    razorpay_key_secret_preview: str = ""
    resend_api_key_preview: str = ""
    resend_from_email: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token_preview: str = ""
    whatsapp_business_account_id: str = ""
    is_configured: bool = False


# ============== INVOICE CUSTOMIZATION MODELS ==============

class InvoiceCustomization(SanitizedModel):
    company_name: str
    company_address: Optional[str] = None
    company_phone: Optional[str] = None
    company_email: Optional[str] = None
    logo_url: Optional[str] = None
    invoice_prefix: str = "INV"
    invoice_footer: Optional[str] = None
    show_gst: bool = True
    accept_payment_gateway: bool = True
    preferred_payment_gateway: Optional[str] = None  # razorpay, cashfree, phonepe (or None for auto)
    accept_upi: bool = False
    allow_partial_payments: bool = True
    terms_conditions: Optional[str] = None
    invoice_template: str = "classic"  # "classic" or "modern"
    visible_fields: Dict[str, bool] = Field(default_factory=lambda: {
        "show_logo": True,
        "show_company_address": True,
        "show_company_phone": True,
        "show_company_email": True,
        "show_bank_details": True,
        "show_subscriber_phone": True,
        "show_subscriber_email": True,
        "show_subscriber_address": True,
        "show_gst_number": True,
    })

    @field_validator("company_phone")
    @classmethod
    def normalize_company_phone(cls, value):
        return _normalize_phone(value)

    @field_validator("invoice_prefix")
    @classmethod
    def normalize_invoice_prefix(cls, value):
        prefix = value.upper()
        if not re.fullmatch(r"[A-Z0-9_-]{2,10}", prefix):
            raise ValueError("Invoice prefix must be 2-10 characters using letters, numbers, underscore, or hyphen")
        return prefix


class WhatsAppWebTemplateConfig(SanitizedModel):
    pending_template: Optional[str] = None
    overdue_template: Optional[str] = None
    paid_template: Optional[str] = None

    @field_validator("pending_template", "overdue_template", "paid_template", mode="before")
    @classmethod
    def empty_tpl_to_none(cls, value):
        return _empty_to_none(value)


# ============== ANNOUNCEMENT MODELS ==============

class AnnouncementCreate(SanitizedModel):
    title: str
    message: str
    send_whatsapp: bool = True
    send_email: bool = False
    send_to_all: bool = True
    subscriber_ids: Optional[List[str]] = None


# ============== PAYMENT GATEWAY MODELS ==============

class PaymentGatewayConfig(SanitizedModel):
    _unsanitized_fields = {"api_secret", "webhook_secret"}
    gateway_type: str  # razorpay, cashfree, phonepe
    api_key: str
    api_secret: str
    webhook_secret: Optional[str] = None


# ============== WHATSAPP MODELS ==============

class WhatsAppConfig(SanitizedModel):
    _unsanitized_fields = {"access_token", "webhook_verify_token"}
    phone_number_id: str
    # access_token is optional in the model so that the admin can update other fields
    # (e.g. webhook_verify_token, business_account_id) without re-entering the token.
    # The backend preserves the existing DB token when this is empty.
    access_token: Optional[str] = None
    business_account_id: Optional[str] = None
    webhook_verify_token: Optional[str] = None

    @field_validator("phone_number_id")
    @classmethod
    def validate_phone_number_id(cls, value):
        if not value.isdigit():
            raise ValueError("Phone number ID must contain only digits")
        return value


class WhatsAppTemplateSettings(SanitizedModel):
    # ── Subscriber-facing templates ───────────────────────────────────────────
    invoice_template: Optional[str] = None
    reminder_template: Optional[str] = None
    payment_confirmation_template: Optional[str] = None
    partial_payment_template: Optional[str] = None
    announcement_template: Optional[str] = None
    payment_due_reminder_template: Optional[str] = None  # Template for overdue invoice payment due reminders

    # ── Operator-facing templates (sent to operator's phone via cron) ─────────
    operator_low_balance_template: Optional[str] = None       # Sent by daily_wallet_check when balance < threshold
    operator_account_expiry_template: Optional[str] = None    # Sent by daily_expiry when subscription/trial expires
    operator_renewal_template: Optional[str] = None           # Sent by daily_expiry 7/3/1 days before expiry
    operator_daily_report_template: Optional[str] = None      # Sent by daily_operator_report every morning


class WhatsAppTestMessage(SanitizedModel):
    phone_number: str

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value):
        return _normalize_phone(value, required=True)


class WhatsAppTemplateTestRequest(SanitizedModel):
    template_id: str
    phone_number: str
    test_variables: Optional[List[str]] = None
    header_image_url: Optional[str] = None
    button_url: Optional[str] = None

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value):
        return _normalize_phone(value, required=True)


class SystemResetOTPRequest(SanitizedModel):
    otp: str


class SendNotificationRequest(SanitizedModel):
    invoice_id: str
    notification_type: str = "invoice"  # invoice, reminder


class BulkNotificationRequest(SanitizedModel):
    subscriber_ids: List[str]
    message_template: str = "invoice"


# ============== REMINDER SETTINGS MODELS ==============

class ReminderSettingsUpdate(SanitizedModel):
    enabled: bool = False
    remind_before_due: List[int] = []      # e.g. [3, 1] = 3 days and 1 day before
    remind_on_due: bool = False
    remind_after_due: List[int] = []       # e.g. [1, 3, 7] = 1, 3, 7 days after
    max_reminders_per_invoice: int = 5


# ============== ADDON MODELS ==============

class AddonCreate(SanitizedModel):
    description: Optional[str] = None
    name: str
    code: str
    price: float


# ============== DISCOUNT CODE MODELS ==============

class DiscountCodeCreate(SanitizedModel):
    code: str
    description: Optional[str] = None
    discount_type: str  # "percentage" or "flat"
    discount_value: float  # e.g. 20 for 20% or 100 for ₹100 flat
    expiry_date: Optional[str] = None  # ISO date string YYYY-MM-DD
    max_redemptions: int = 0  # 0 = unlimited
    is_active: bool = True


class DiscountCodeResponse(SanitizedModel):
    id: str
    code: str
    description: Optional[str] = None
    discount_type: str
    discount_value: float
    expiry_date: Optional[str] = None
    max_redemptions: int = 0
    used_count: int = 0
    is_active: bool = True
    created_at: datetime
    description: Optional[str] = None


# ============== WHATSAPP TEMPLATE MODELS ==============

class WhatsAppTemplateCreate(SanitizedModel):
    template_name: str          # API name used in send_template_message calls
    display_name: str           # Human readable name shown in UI
    template_type: str          # invoice_notification, payment_reminder, payment_confirmation, announcement, custom
    language_code: str = "en"
    description: Optional[str] = None
    body_variables: Optional[List[str]] = []  # list of variable descriptions e.g. ["customer_name", "invoice_no"]
    header_type: str = "none"   # none, text, image
    # For image headers: use header_image_url for a fixed/static image URL (reused every message)
    # OR use header_variable to resolve a per-invoice image URL dynamically.
    # header_image_url takes precedence over header_variable when both are set.
    header_image_url: Optional[str] = None    # Fixed image URL sent with every message (e.g. your logo hosted publicly)
    header_variable: Optional[str] = None     # Per-invoice variable that resolves to an image URL (e.g. "company_logo")
    # DEPRECATED: kept for backward compat, no longer used in send logic
    header_image_static: bool = False
    has_payment_button: bool = False
    # Variable to use for button URL: "invoice_public_url" (default) passes the full public invoice view URL
    # Set to "invoice_number" to pass just the invoice number as the dynamic URL suffix
    button_url_variable: str = "invoice_public_url"
    is_active: bool = True


class WhatsAppTemplateUpdate(SanitizedModel):
    display_name: Optional[str] = None
    template_name: Optional[str] = None
    language_code: Optional[str] = None
    description: Optional[str] = None
    body_variables: Optional[List[str]] = None
    header_type: Optional[str] = None
    header_image_url: Optional[str] = None
    header_variable: Optional[str] = None
    header_image_static: Optional[bool] = None
    has_payment_button: Optional[bool] = None
    button_url_variable: Optional[str] = None
    is_active: Optional[bool] = None


# ============== ADMIN WALLET MODELS ==============

class WalletAdjustmentRequest(SanitizedModel):
    """Used for admin manual credit/debit of an operator wallet."""
    amount: float = Field(..., gt=0, le=50000, description="Amount to credit or debit (positive value)")
    reason: str = Field(..., min_length=5, max_length=500, description="Reason for this adjustment")


class WalletSuspendRequest(SanitizedModel):
    """Used for admin wallet suspension toggle."""
    suspend: bool = Field(..., description="True = suspend, False = unsuspend")
    reason: str = Field(..., min_length=5, max_length=500, description="Reason for this action")


# ============== BACKGROUND JOB MODELS ==============

class BackgroundJobResponse(SanitizedModel):
    """Response model for background job status."""
    id: str
    type: str
    status: str  # pending, processing, completed, failed
    operator_id: str
    created_by: str
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# ============== SUPPORT TICKET MODELS ==============

class SupportTicketCreate(SanitizedModel):
    """Sanitized payload for creating a support ticket."""
    title: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    priority: Optional[str] = "medium"


class SupportTicketReplyCreate(SanitizedModel):
    """Sanitized payload for replying to a support ticket."""
    message: Optional[str] = Field(default=None, max_length=5000)


class SupportTicketStatusUpdate(SanitizedModel):
    """Sanitized payload for updating a support ticket status."""
    status: Optional[str] = None
