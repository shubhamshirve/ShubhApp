#!/usr/bin/env python3
"""
Create or refresh the read-only Demo Account (demo@demo.in / Demo1234) with realistic
sample data across subscribers, plans, invoices, payments, expenses, monthly estimates,
staff, wallet, announcements, audit logs, WhatsApp stats/logs, and support tickets.

This script ONLY inserts simulated records directly into MongoDB — it NEVER performs
any external WhatsApp or Payment Gateway API calls.

Usage (from backend directory):
  python scripts/create_demo_account.py
"""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dateutil.relativedelta import relativedelta

# Ensure backend root is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils import hash_password
from services.expense_service import ensure_operator_monthly_salaries, ist_today
from services.invoice_helpers import _price_for_tenure
from services.monthly_estimates_service import compute_monthly_estimates_for_operator
from services.whatsapp_service import refresh_whatsapp_stats_cache

DEMO_EMAIL = "demo@demo.in"
DEMO_PASSWORD = "Demo1234"
DEMO_OPERATOR_ID = "demo-operator-001"
DEMO_USER_ID = "demo-user-001"
DEMO_SAAS_PLAN_ID = "demo-saas-pro-plan"

ALL_DEMO_ADDONS = [
    "audit_log",
    "payment_gateway",
    "announcement",
    "whatsapp_notifications",
    "staff_management",
]

COLLECTIONS_BY_OPERATOR = [
    "users",
    "operator_plans",
    "subscribers",
    "deleted_subscribers",
    "invoices",
    "operator_expenses",
    "operator_monthly_estimates_cache",
    "operator_wallets",
    "wallet_transactions",
    "announcements",
    "audit_logs",
    "whatsapp_message_logs",
    "whatsapp_stats_cache",
    "invoice_settings",
    "whatsapp_web_templates",
    "operator_theme",
    "support_tickets",
    "saas_payments",
    "payment_gateways",
]


async def _cleanup_existing_demo(target_db) -> None:
    """Remove any previously seeded demo@demo.in operator and linked records."""
    operator_ids = {DEMO_OPERATOR_ID}
    existing_user = await target_db.users.find_one({"email": DEMO_EMAIL}, {"_id": 0, "operator_id": 1})
    if existing_user and existing_user.get("operator_id"):
        operator_ids.add(existing_user["operator_id"])
    existing_op = await target_db.operators.find_one({"email": DEMO_EMAIL}, {"_id": 0, "id": 1})
    if existing_op and existing_op.get("id"):
        operator_ids.add(existing_op["id"])

    op_id_list = list(operator_ids)
    for coll_name in COLLECTIONS_BY_OPERATOR:
        if hasattr(target_db, coll_name):
            await getattr(target_db, coll_name).delete_many({"operator_id": {"$in": op_id_list}})

    if hasattr(target_db, "global_settings"):
        await target_db.global_settings.delete_many(
            {"type": "whatsapp_stats_cache", "operator_id": {"$in": op_id_list}}
        )
    await target_db.users.delete_many({"email": DEMO_EMAIL})
    await target_db.operators.delete_many({"id": {"$in": op_id_list}})


async def seed_demo_account(target_db=None) -> dict:
    """Create/refresh the demo operator account and full sample dataset."""
    if target_db is None:
        from database import db as default_db
        target_db = default_db

    await _cleanup_existing_demo(target_db)

    now = datetime.now(timezone.utc)
    today_d = ist_today(now)
    now_iso = now.isoformat()
    created_past_iso = (now - timedelta(days=95)).isoformat()

    # 1. SaaS Plan (non-destructive: reuse or insert dedicated demo plan)
    saas_plan = await target_db.saas_plans.find_one(
        {"id": DEMO_SAAS_PLAN_ID, "deleted_at": None}, {"_id": 0}
    )
    if not saas_plan:
        saas_plan = {
            "id": DEMO_SAAS_PLAN_ID,
            "name": "Pro Enterprise (Demo)",
            "monthly_price": 999.0,
            "per_invoice_price": 2.0,
            "max_subscribers": 5000,
            "max_staff": 25,
            "included_addons": list(ALL_DEMO_ADDONS),
            "status": "active",
            "is_demo_plan": True,
            "created_at": created_past_iso,
            "updated_at": now_iso,
            "deleted_at": None,
        }
        await target_db.saas_plans.insert_one(dict(saas_plan))

    # 2. Operator & Primary User
    operator_doc = {
        "id": DEMO_OPERATOR_ID,
        "company_name": "Skyline Fiber & Cable Networks",
        "owner_name": "Aarav Sharma",
        "email": DEMO_EMAIL,
        "phone": "9876501234",
        "business_type": "isp_cable",
        "gst_number": "27AAACS1234F1Z5",
        "pan_number": "AAACS1234F",
        "address": "402 Tech Park Road, Andheri East, Mumbai 400069",
        "charge_gst": True,
        "bank_account_name": "Skyline Fiber & Cable Networks",
        "bank_account_number": "50200048192011",
        "bank_ifsc": "HDFC0000142",
        "bank_name": "HDFC Bank",
        "upi_id": "skylinefiber@hdfcbank",
        "status": "active",
        "saas_plan_id": saas_plan["id"],
        "saas_plan_name": saas_plan["name"],
        "trial_ends_at": None,
        "subscription_ends_at": (now + timedelta(days=270)).isoformat(),
        "is_read_only": False,
        "max_staff": 25,
        "active_addons": list(ALL_DEMO_ADDONS),
        "addon_expiry": {
            code: (now + timedelta(days=270)).isoformat() for code in ALL_DEMO_ADDONS
        },
        "referral_code": "SKYDEMO",
        "wallet_suspended": False,
        "is_demo": True,
        "created_at": created_past_iso,
        "updated_at": now_iso,
        "deleted_at": None,
    }
    await target_db.operators.insert_one(dict(operator_doc))

    operator_user = {
        "id": DEMO_USER_ID,
        "email": DEMO_EMAIL,
        "password": hash_password(DEMO_PASSWORD),
        "name": "Aarav Sharma (Demo)",
        "phone": "9876501234",
        "role": "operator",
        "operator_id": DEMO_OPERATOR_ID,
        "permissions": [],
        "status": "active",
        "is_demo": True,
        "created_at": created_past_iso,
        "updated_at": now_iso,
        "deleted_at": None,
    }
    await target_db.users.insert_one(dict(operator_user))

    # 3. Sample Staff (marked is_demo=True too; salary expenses synced for this month)
    staff_specs = [
        {
            "id": "demo-staff-001",
            "name": "Rohan Verma",
            "email": "rohan.staff@demo.in",
            "phone": "9876502001",
            "salary": 18000.0,
            "permissions": [
                "view_subscribers", "manage_subscribers",
                "view_invoices", "manage_invoices",
                "view_plans", "manage_expenses", "view_reports",
            ],
        },
        {
            "id": "demo-staff-002",
            "name": "Neha Patil",
            "email": "neha.staff@demo.in",
            "phone": "9876502002",
            "salary": 15000.0,
            "permissions": ["view_subscribers", "view_invoices", "manage_invoices"],
        },
        {
            "id": "demo-staff-003",
            "name": "Vikram Joshi",
            "email": "vikram.staff@demo.in",
            "phone": "9876502003",
            "salary": 22000.0,
            "permissions": ["view_subscribers", "view_invoices", "view_plans", "view_reports"],
        },
    ]
    for st in staff_specs:
        staff_doc = {
            **st,
            "password": hash_password(DEMO_PASSWORD),
            "role": "staff",
            "operator_id": DEMO_OPERATOR_ID,
            "status": "active",
            "is_demo": True,
            "created_at": created_past_iso,
            "updated_at": now_iso,
            "deleted_at": None,
        }
        await target_db.users.insert_one(staff_doc)

    # 4. Sample Plans (with buying_cost for Profit & Loss reports)
    plan_specs = [
        {
            "id": "demo-plan-fiber-100",
            "name": "Fiber 100 Mbps Unlimited",
            "price": 599.0,
            "buying_cost": 260.0,
            "validity": "monthly",
            "available_validities": ["monthly", "quarterly", "half_yearly", "yearly"],
            "tax_percentage": 18.0,
            "tax_type": "exclusive",
            "description": "High-speed 100 Mbps symmetrical FTTH broadband",
        },
        {
            "id": "demo-plan-fiber-200",
            "name": "Fiber 200 Mbps Pro",
            "price": 899.0,
            "buying_cost": 380.0,
            "validity": "monthly",
            "available_validities": ["monthly", "quarterly", "half_yearly", "yearly"],
            "tax_percentage": 18.0,
            "tax_type": "exclusive",
            "description": "200 Mbps ultra-low-latency broadband + dual-band support",
        },
        {
            "id": "demo-plan-fiber-50",
            "name": "Fiber 50 Mbps Starter",
            "price": 450.0,
            "buying_cost": 195.0,
            "validity": "monthly",
            "available_validities": ["monthly", "quarterly", "yearly"],
            "tax_percentage": 18.0,
            "tax_type": "inclusive",
            "description": "Everyday home broadband 50 Mbps (GST inclusive)",
        },
        {
            "id": "demo-plan-cable-hd",
            "name": "HD Family Cable Pack",
            "price": 320.0,
            "buying_cost": 165.0,
            "validity": "monthly",
            "available_validities": ["monthly", "quarterly", "half_yearly", "yearly"],
            "tax_percentage": 18.0,
            "tax_type": "exclusive",
            "description": "320+ SD & 75+ HD regional/entertainment channels",
        },
        {
            "id": "demo-plan-annual-gig",
            "name": "Fiber 300 Mbps Annual",
            "price": 9999.0,
            "buying_cost": 4200.0,
            "validity": "yearly",
            "available_validities": ["yearly"],
            "tax_percentage": 18.0,
            "tax_type": "exclusive",
            "description": "Annual 300 Mbps business & WFH package",
        },
        {
            "id": "demo-plan-basic-tv",
            "name": "Basic FTA Cable",
            "price": 180.0,
            "buying_cost": 90.0,
            "validity": "monthly",
            "available_validities": ["monthly", "quarterly"],
            "tax_percentage": 0.0,
            "tax_type": "none",
            "description": "Standard FTA channel bouquet",
        },
    ]
    plans_by_id = {}
    for ps in plan_specs:
        pdoc = {
            **ps,
            "status": "active",
            "operator_id": DEMO_OPERATOR_ID,
            "created_at": created_past_iso,
            "updated_at": now_iso,
            "deleted_at": None,
        }
        await target_db.operator_plans.insert_one(dict(pdoc))
        plans_by_id[ps["id"]] = pdoc

    # 5. Sample Subscribers (spread across next 1-3 months expiry for Monthly Estimates + multi-plan + suspended)
    sub_names = [
        ("Rajesh Kulkarni", "9820110001", "rajesh.k@example.com", "Flat 101, Sai Krupa Apts, Andheri E"),
        ("Priya Nair", "9820110002", "priya.nair@example.com", "B-204, Green Valley CHS, Powai"),
        ("Suresh Deshmukh", "9820110003", "suresh.d@example.com", "14, Shastri Nagar, Thane W"),
        ("Ananya Iyer", "9820110004", "ananya.iyer@example.com", "702, Orchid Towers, Goregaon"),
        ("Mohammed Shaikh", "9820110005", "m.shaikh@example.com", "Shop 4, Station Road, Kurla"),
        ("Kavita Mehta", "9820110006", "kavita.m@example.com", "C-12, Gokuldham Society, Malad"),
        ("Deepak Bansal", "9820110007", "deepak.b@example.com", "901, Lotus Heights, Kandivali"),
        ("Sneha Kapoor", "9820110008", "sneha.k@example.com", "205, Palm Grove, Bandra W"),
        ("Harish Gowda", "9820110009", "harish.g@example.com", "18, Lakeview Lane, Powai"),
        ("Pooja Chavan", "9820110010", "pooja.c@example.com", "403, Rose Manor, Dadar E"),
        ("Nikhil Agarwal", "9820110011", "nikhil.a@example.com", "601, Pinnacle Arcade, Vikhroli"),
        ("Ritu Sharma", "9820110012", "ritu.s@example.com", "11, Shivaji Park, Matunga"),
        ("Amitabh Chatterjee", "9820110013", "amit.c@example.com", "304, Silver Oak, Chembur"),
        ("Farhan Qureshi", "9820110014", "farhan.q@example.com", "22, Hill Road, Bandra W"),
        ("Meera Krishnan", "9820110015", "meera.k@example.com", "805, Horizon View, Borivali"),
        ("Sanjay Tiwari", "9820110016", "sanjay.t@example.com", "3B, Sunrise Park, Mulund W"),
        ("Divya Menon", "9820110017", "divya.m@example.com", "502, Sapphire Crest, Ghatkopar"),
        ("Karan Malhotra", "9820110018", "karan.m@example.com", "1004, Imperial Heights, Oshiwara"),
        ("Vinod Shetty", "9820110019", "vinod.s@example.com", "72, Marol Pipe Line, Andheri E"),
        ("Rekha Sawant", "9820110020", "rekha.s@example.com", "9, Kokan Nagar, Bhandup"),
    ]

    first_next_month = today_d.replace(day=1) + relativedelta(months=1)
    subscribers = []
    for idx, (name, phone, email, address) in enumerate(sub_names):
        sub_id = f"EBDEMO{idx + 1:04d}"
        is_suspended = idx >= 18
        if idx % 5 == 0:
            # Dual-plan Fiber + Cable subscriber
            p1 = plans_by_id["demo-plan-fiber-200"]
            p2 = plans_by_id["demo-plan-cable-hd"]
            start1 = first_next_month - relativedelta(months=1) + timedelta(days=(idx % 12))
            exp1 = start1 + relativedelta(months=1) - timedelta(days=1)
            start2 = first_next_month - relativedelta(months=1) + timedelta(days=(idx % 10) + 5)
            exp2 = start2 + relativedelta(months=1) - timedelta(days=1)
            sub_plans = [
                {
                    "plan_id": p1["id"],
                    "plan_name": p1["name"],
                    "selected_validity": "monthly",
                    "plan_start_date": start1.isoformat(),
                    "plan_expiry_date": exp1.isoformat(),
                    "discount": 50.0,
                    "discount_validity": "monthly",
                    "status": "inactive" if is_suspended else "active",
                },
                {
                    "plan_id": p2["id"],
                    "plan_name": p2["name"],
                    "selected_validity": "monthly",
                    "plan_start_date": start2.isoformat(),
                    "plan_expiry_date": exp2.isoformat(),
                    "discount": 0.0,
                    "discount_validity": None,
                    "status": "inactive" if is_suspended else "active",
                },
            ]
        elif idx % 4 == 1:
            p1 = plans_by_id["demo-plan-fiber-100"]
            # Quarterly tenure ending in month+1 or month+2
            offset_m = 1 if idx < 10 else 2
            exp1 = (first_next_month + relativedelta(months=offset_m - 1)) + timedelta(days=(idx % 18) + 2)
            start1 = exp1 - relativedelta(months=3) + timedelta(days=1)
            sub_plans = [{
                "plan_id": p1["id"],
                "plan_name": p1["name"],
                "selected_validity": "quarterly",
                "plan_start_date": start1.isoformat(),
                "plan_expiry_date": exp1.isoformat(),
                "discount": 100.0,
                "discount_validity": "quarterly",
                "status": "inactive" if is_suspended else "active",
            }]
        elif idx % 4 == 2:
            p1 = plans_by_id["demo-plan-fiber-50"]
            # Monthly expiring soon so monthly estimate spans all 3 months
            start1 = today_d - timedelta(days=(idx % 14) + 5)
            exp1 = start1 + relativedelta(months=1) - timedelta(days=1)
            sub_plans = [{
                "plan_id": p1["id"],
                "plan_name": p1["name"],
                "selected_validity": "monthly",
                "plan_start_date": start1.isoformat(),
                "plan_expiry_date": exp1.isoformat(),
                "discount": 0.0,
                "discount_validity": None,
                "status": "inactive" if is_suspended else "active",
            }]
        else:
            p1 = plans_by_id["demo-plan-fiber-100"] if idx != 15 else plans_by_id["demo-plan-annual-gig"]
            val = "yearly" if idx == 15 else "half_yearly" if idx % 3 == 0 else "monthly"
            months_n = 12 if val == "yearly" else 6 if val == "half_yearly" else 1
            # Spread expiry across next 3 months
            target_m = first_next_month + relativedelta(months=(idx % 3))
            exp1 = target_m + timedelta(days=(idx % 16) + 3)
            start1 = exp1 - relativedelta(months=months_n) + timedelta(days=1)
            sub_plans = [{
                "plan_id": p1["id"],
                "plan_name": p1["name"],
                "selected_validity": val,
                "plan_start_date": start1.isoformat(),
                "plan_expiry_date": exp1.isoformat(),
                "discount": 0.0,
                "discount_validity": None,
                "status": "inactive" if is_suspended else "active",
            }]

        sub_doc = {
            "id": sub_id,
            "name": name,
            "whatsapp_number": phone,
            "email": email,
            "address": address,
            "cable_hardware_id": f"STB-{4400 + idx}" if (idx % 5 == 0 or idx == 19) else None,
            "internet_hardware_id": f"ONT-ZTE-{88100 + idx}",
            "plans": sub_plans,
            "status": "inactive" if is_suspended else "active",
            "operator_id": DEMO_OPERATOR_ID,
            "created_at": (now - timedelta(days=75 - idx * 2)).isoformat(),
            "updated_at": now_iso,
            "deleted_at": None,
        }
        await target_db.subscribers.insert_one(dict(sub_doc))
        subscribers.append(sub_doc)

    # 2 Archived Deleted Users
    for d_idx, (d_name, d_phone) in enumerate([
        ("Gaurav Kulkarni (Archived)", "9820990001"),
        ("Sunita Rao (Archived)", "9820990002"),
    ]):
        await target_db.deleted_subscribers.insert_one({
            "id": f"EBDEL{d_idx + 1:04d}",
            "name": d_name,
            "whatsapp_number": d_phone,
            "email": None,
            "address": "Andheri West, Mumbai",
            "cable_hardware_id": None,
            "internet_hardware_id": f"ONT-OLD-{101 + d_idx}",
            "plans": [{
                "plan_id": "demo-plan-fiber-50",
                "plan_name": "Fiber 50 Mbps Starter",
                "selected_validity": "monthly",
                "plan_start_date": (today_d - timedelta(days=60)).isoformat(),
                "plan_expiry_date": (today_d - timedelta(days=30)).isoformat(),
                "discount": 0.0,
                "status": "inactive",
            }],
            "status": "inactive",
            "operator_id": DEMO_OPERATOR_ID,
            "deleted_at": (now - timedelta(days=12 + d_idx * 5)).isoformat(),
            "deleted_by": DEMO_USER_ID,
        })

    # 6. Sample Invoices across paid, partial, pending, overdue, consolidated, cancelled
    invoices_created = []
    month_tag = today_d.strftime("%Y%m")

    def _build_line_item(plan_doc, validity, start_d, discount=0.0):
        months_n = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}.get(validity, 1)
        end_d = start_d + relativedelta(months=months_n) - timedelta(days=1)
        base_amt = round(float(_price_for_tenure(plan_doc["price"], plan_doc["validity"], validity)), 2)
        buy_amt = round(float(_price_for_tenure(plan_doc["buying_cost"], plan_doc["validity"], validity)), 2)
        disc_amt = round(min(float(discount or 0.0), base_amt), 2)
        net_amt = round(base_amt - disc_amt, 2)
        tax_pct = float(plan_doc.get("tax_percentage") or 0.0)
        tax_type = plan_doc.get("tax_type") or "none"
        if tax_type == "exclusive" and tax_pct > 0:
            tax_amt = round(net_amt * tax_pct / 100.0, 2)
            final_amt = round(net_amt + tax_amt, 2)
        elif tax_type == "inclusive" and tax_pct > 0:
            taxable = net_amt / (1.0 + tax_pct / 100.0)
            tax_amt = round(net_amt - taxable, 2)
            final_amt = round(net_amt, 2)
        else:
            tax_amt = 0.0
            final_amt = round(net_amt, 2)
        return {
            "plan_id": plan_doc["id"],
            "plan_name": plan_doc["name"],
            "plan_description": plan_doc.get("description"),
            "selected_validity": validity,
            "description": None,
            "is_custom": False,
            "base_amount": base_amt,
            "buying_cost": buy_amt,
            "discount": disc_amt,
            "tax_amount": tax_amt,
            "final_amount": final_amt,
            "service_start_date": datetime.combine(start_d, datetime.min.time(), tzinfo=timezone.utc).isoformat(),
            "service_end_date": datetime.combine(end_d, datetime.min.time(), tzinfo=timezone.utc).isoformat(),
        }

    inv_specs = [
        # (sub_idx, plan_id, validity, status, days_ago, due_offset_days, pay_mode, discount, extra_partial)
        (0, "demo-plan-fiber-200", "monthly", "paid", 2, 3, "upi", 50.0, None),
        (1, "demo-plan-fiber-100", "quarterly", "paid", 3, 2, "razorpay", 100.0, None),
        (2, "demo-plan-fiber-50", "monthly", "paid", 4, 1, "cash", 0.0, None),
        (3, "demo-plan-fiber-100", "half_yearly", "paid", 5, 0, "bank_transfer", 0.0, None),
        (4, "demo-plan-fiber-100", "monthly", "paid", 6, 0, "cashfree", 0.0, None),
        (5, "demo-plan-fiber-200", "monthly", "paid", 7, 1, "upi", 50.0, None),
        (6, "demo-plan-fiber-100", "quarterly", "paid", 9, -1, "cash", 100.0, None),
        (7, "demo-plan-fiber-50", "monthly", "paid", 10, 0, "online", 0.0, None),
        (8, "demo-plan-cable-hd", "monthly", "paid", 11, 2, "cash", 0.0, None),
        (15, "demo-plan-annual-gig", "yearly", "paid", 14, -2, "bank_transfer", 0.0, None),
        # Earlier month paid invoices (35-55 days ago) for trend & history
        (0, "demo-plan-cable-hd", "monthly", "paid", 35, -30, "cash", 0.0, None),
        (2, "demo-plan-fiber-50", "monthly", "paid", 38, -32, "upi", 0.0, None),
        (5, "demo-plan-fiber-200", "monthly", "paid", 42, -37, "razorpay", 50.0, None),
        (9, "demo-plan-fiber-100", "monthly", "paid", 48, -43, "cash", 0.0, None),
        # Partial invoices
        (9, "demo-plan-fiber-100", "quarterly", "partial", 6, 4, "cash", 100.0, 1000.0),
        (10, "demo-plan-fiber-200", "quarterly", "partial", 8, 2, "upi", 0.0, 1500.0),
        (11, "demo-plan-fiber-100", "half_yearly", "partial", 12, -2, "bank_transfer", 0.0, 2000.0),
        # Pending invoices (due in future)
        (12, "demo-plan-fiber-50", "monthly", "pending", 1, 6, None, 0.0, None),
        (13, "demo-plan-fiber-100", "quarterly", "pending", 2, 5, None, 100.0, None),
        (14, "demo-plan-fiber-200", "monthly", "pending", 2, 7, None, 0.0, None),
        (16, "demo-plan-cable-hd", "monthly", "pending", 1, 8, None, 0.0, None),
        # Overdue invoices (due in past)
        (17, "demo-plan-fiber-50", "monthly", "overdue", 16, -6, None, 0.0, None),
        (18, "demo-plan-fiber-100", "monthly", "overdue", 19, -9, None, 0.0, None),
        (19, "demo-plan-cable-hd", "monthly", "overdue", 22, -12, None, 0.0, None),
        (11, "demo-plan-basic-tv", "monthly", "overdue", 18, -8, None, 0.0, None),
        # Consolidated & Cancelled invoices
        (13, "demo-plan-cable-hd", "monthly", "consolidated", 25, -20, None, 0.0, None),
        (14, "demo-plan-basic-tv", "monthly", "cancelled", 13, -8, None, 0.0, None),
        (16, "demo-plan-fiber-50", "monthly", "cancelled", 20, -15, None, 0.0, None),
    ]

    for seq, (sub_idx, plan_id, val, st, days_ago, due_off, pay_mode, disc, partial_amt) in enumerate(inv_specs, start=1):
        sub = subscribers[sub_idx]
        pdoc = plans_by_id[plan_id]
        created_dt = now - timedelta(days=days_ago)
        # Keep current-month paid timestamps clearly inside current month where days_ago <= 14
        if days_ago < today_d.day:
            inv_dt = created_dt
        else:
            inv_dt = created_dt
        due_dt = now + timedelta(days=due_off)
        li = _build_line_item(pdoc, val, inv_dt.astimezone(timezone.utc).date(), discount=disc)
        inv_id = f"demo-inv-{seq:03d}"
        inv_num = f"INV-{month_tag}-{seq:04d}"

        paid_at_iso = None
        amount_paid = 0.0
        payments_received = []
        payment_id = None
        cancelled_at_iso = None

        if st == "paid":
            paid_at_iso = (inv_dt + timedelta(hours=4)).isoformat()
            amount_paid = li["final_amount"]
            payment_id = f"pay_demo_{seq:03d}"
            payments_received = [{
                "amount": round(li["final_amount"], 2),
                "mode": pay_mode or "cash",
                "date": paid_at_iso,
                "payment_id": payment_id,
                "gateway": pay_mode if pay_mode in ("razorpay", "cashfree") else None,
            }]
        elif st == "partial":
            p_iso = (inv_dt + timedelta(hours=5)).isoformat()
            amount_paid = min(float(partial_amt or 0), round(li["final_amount"] * 0.6, 2))
            payment_id = f"pay_demo_{seq:03d}"
            payments_received = [{
                "amount": round(amount_paid, 2),
                "mode": pay_mode or "cash",
                "date": p_iso,
                "payment_id": payment_id,
            }]
        elif st == "cancelled":
            cancelled_at_iso = (inv_dt + timedelta(days=1)).isoformat()

        inv_doc = {
            "id": inv_id,
            "invoice_number": inv_num,
            "subscriber_id": sub["id"],
            "subscriber_name": sub["name"],
            "plan_id": pdoc["id"],
            "plan_name": pdoc["name"],
            "line_items": [li],
            "base_amount": li["base_amount"],
            "discount": li["discount"],
            "tax_amount": li["tax_amount"],
            "final_amount": li["final_amount"],
            "due_date": due_dt.isoformat(),
            "invoice_date": inv_dt.isoformat(),
            "status": st,
            "payment_id": payment_id,
            "payment_mode": pay_mode,
            "paid_at": paid_at_iso,
            "cancelled_at": cancelled_at_iso,
            "cancelled_by_role": "operator" if st == "cancelled" else None,
            "operator_id": DEMO_OPERATOR_ID,
            "created_at": inv_dt.isoformat(),
            "updated_at": paid_at_iso or cancelled_at_iso or inv_dt.isoformat(),
            "deleted_at": None,
            "amount_paid": round(amount_paid, 2),
            "payments_received": payments_received,
            "consolidated_into": "demo-inv-019" if st == "consolidated" else None,
        }
        await target_db.invoices.insert_one(dict(inv_doc))
        invoices_created.append(inv_doc)

    # 7. Expenses (daily expenses, material costs, plus auto-synced staff salaries)
    month_first = today_d.replace(day=1)
    expense_samples = [
        ("daily_expense", "Field technician petrol & travel", 1250.0, "cash", month_first.isoformat()),
        ("daily_expense", "Office electricity & internet backup", 2100.0, "upi", (month_first + timedelta(days=min(3, max(0, today_d.day - 1)))).isoformat()),
        ("daily_expense", "Printer paper & receipt rolls", 480.0, "cash", today_d.isoformat()),
        ("material_cost", "1km Armoured Optical Fiber Drum", 6800.0, "bank_transfer", month_first.isoformat()),
        ("material_cost", "Dual-Band GPON ONT Routers (5 units)", 5500.0, "upi", (month_first + timedelta(days=min(2, max(0, today_d.day - 1)))).isoformat()),
        ("material_cost", "RG6 Coaxial Splitters & Patch Cords", 1450.0, "cash", today_d.isoformat()),
    ]
    for e_idx, (cat, title, amt, pmode, exp_date) in enumerate(expense_samples, start=1):
        await target_db.operator_expenses.insert_one({
            "id": f"demo-exp-{e_idx:03d}",
            "operator_id": DEMO_OPERATOR_ID,
            "category": cat,
            "title": title,
            "amount": amt,
            "expense_date": exp_date,
            "payment_mode": pmode,
            "notes": "Sample demo expense record",
            "is_auto_salary": False,
            "staff_id": None,
            "staff_name": None,
            "salary_month": None,
            "created_by_id": DEMO_USER_ID,
            "created_by_name": "Aarav Sharma (Demo)",
            "created_by_role": "operator",
            "created_at": now_iso,
            "updated_at": now_iso,
            "deleted_at": None,
        })

    await ensure_operator_monthly_salaries(
        target_db,
        DEMO_OPERATOR_ID,
        target_month=today_d.strftime("%Y-%m"),
        now_utc=now,
    )

    # 8. Monthly Estimates Cache (computed cleanly from seeded demo subscribers/plans)
    estimates = await compute_monthly_estimates_for_operator(
        target_db, DEMO_OPERATOR_ID, operator_doc, today_d
    )
    await target_db.operator_monthly_estimates_cache.update_one(
        {"operator_id": DEMO_OPERATOR_ID},
        {
            "$set": {
                "operator_id": DEMO_OPERATOR_ID,
                "estimates": estimates,
                "computed_at": now_iso,
                "computed_for_date": today_d.isoformat(),
                "updated_at": now_iso,
            }
        },
        upsert=True,
    )

    # 9. Wallet & Wallet Transactions
    wallet_doc = {
        "id": "demo-wallet-001",
        "operator_id": DEMO_OPERATOR_ID,
        "balance": 2450.0,
        "created_at": created_past_iso,
        "updated_at": now_iso,
    }
    await target_db.operator_wallets.insert_one(wallet_doc)

    wallet_txs = [
        ("credit", 2500.0, 2500.0, "Wallet topup via Razorpay (Demo)", 15),
        ("debit", 20.0, 2480.0, "Invoice creation fees (10 invoices)", 10),
        ("debit", 30.0, 2450.0, "WhatsApp notification reminders (60 messages)", 4),
    ]
    for w_idx, (tx_type, amt, bal_after, desc, days_ago) in enumerate(wallet_txs, start=1):
        ts = (now - timedelta(days=days_ago)).isoformat()
        await target_db.wallet_transactions.insert_one({
            "id": f"demo-wtx-{w_idx:03d}",
            "operator_id": DEMO_OPERATOR_ID,
            "type": tx_type,
            "amount": amt,
            "balance_after": bal_after,
            "description": desc,
            "reference_id": f"demo_ref_{w_idx:03d}",
            "created_at": ts,
        })

    # 10. Invoice Settings, WhatsApp Web Templates, Theme Settings
    await target_db.invoice_settings.insert_one({
        "operator_id": DEMO_OPERATOR_ID,
        "company_name": "Skyline Fiber & Cable Networks",
        "company_phone": "9876501234",
        "company_email": DEMO_EMAIL,
        "company_address": "402 Tech Park Road, Andheri East, Mumbai 400069",
        "gst_number": "27AAACS1234F1Z5",
        "upi_id": "skylinefiber@hdfcbank",
        "terms_conditions": "Please pay before the due date to ensure uninterrupted service.",
        "footer_note": "Thank you for choosing Skyline Fiber & Cable Networks!",
        "accent_color": "#0066B2",
        "accept_payment_gateway": True,
        "preferred_payment_gateway": "razorpay",
        "updated_at": now_iso,
    })

    await target_db.whatsapp_web_templates.insert_one({
        "operator_id": DEMO_OPERATOR_ID,
        "pending_template": "Hi {{customer_name}}, your invoice {{invoice_number}} of Rs.{{amount}} is pending (Due: {{due_date}}). Pay here: {{invoice_link}}",
        "overdue_template": "Reminder: {{customer_name}}, invoice {{invoice_number}} for Rs.{{amount}} is overdue. Please pay promptly: {{invoice_link}}",
        "paid_template": "Thank you {{customer_name}}! We received Rs.{{amount}} for invoice {{invoice_number}}. View receipt: {{invoice_link}}",
        "updated_at": now_iso,
    })

    await target_db.operator_theme.insert_one({
        "operator_id": DEMO_OPERATOR_ID,
        "theme": "classic",
        "updated_at": now_iso,
    })

    # 11. Announcements (simulated history, zero external sends)
    ann_specs = [
        ("Fiber Maintenance Window — Sunday 2 AM", "Routine OLT firmware upgrade in Andheri East between 2:00 AM and 3:00 AM.", 18, True, True, 3),
        ("Diwali Cashback Offer on Yearly Plans", "Renew your 100 Mbps or 200 Mbps annual plan before Friday for zero installation charges.", 18, True, False, 12),
        ("New HD Sports Channels Added", "Star Sports Select HD1 & HD2 are now included in HD Family Cable Pack.", 12, False, True, 24),
    ]
    for a_idx, (title, msg, rec_count, wa_sent, email_sent, d_ago) in enumerate(ann_specs, start=1):
        await target_db.announcements.insert_one({
            "id": f"demo-ann-{a_idx:03d}",
            "operator_id": DEMO_OPERATOR_ID,
            "title": title,
            "message": msg,
            "recipient_count": rec_count,
            "sent_via_whatsapp": wa_sent,
            "sent_via_email": email_sent,
            "created_by": DEMO_USER_ID,
            "created_at": (now - timedelta(days=d_ago)).isoformat(),
        })

    # 12. Audit Logs
    audit_entries = [
        ("create", "subscriber", "Aarav Sharma (Demo)", "operator", 1),
        ("update", "invoice_status", "Rohan Verma", "staff", 2),
        ("create", "invoice", "Neha Patil", "staff", 3),
        ("create", "expense", "Rohan Verma", "staff", 4),
        ("update", "plan", "Aarav Sharma (Demo)", "operator", 6),
        ("create", "staff", "Aarav Sharma (Demo)", "operator", 14),
    ]
    for au_idx, (act, mod, uname, role_name, d_ago) in enumerate(audit_entries, start=1):
        await target_db.audit_logs.insert_one({
            "id": f"demo-audit-{au_idx:03d}",
            "user_id": DEMO_USER_ID if role_name == "operator" else "demo-staff-001",
            "user_name": uname,
            "role": role_name,
            "action": act,
            "module": mod,
            "old_value": None,
            "new_value": {"demo": True, "module": mod},
            "ip_address": "127.0.0.1",
            "operator_id": DEMO_OPERATOR_ID,
            "created_at": (now - timedelta(days=d_ago)).isoformat(),
        })

    # 13. Simulated WhatsApp Logs & Cached Stats (NO external WhatsApp Graph API calls)
    wa_logs = []
    wa_categories = ["invoice_notification", "payment_received", "payment_reminder", "announcement"]
    wa_statuses = ["sent", "sent", "sent", "delivered", "read", "failed"]
    for w_idx in range(1, 21):
        sub = subscribers[(w_idx - 1) % len(subscribers)]
        cat = wa_categories[(w_idx - 1) % len(wa_categories)]
        delivery = "read" if w_idx % 4 == 0 else "delivered" if w_idx % 3 != 0 else "sent"
        status_val = "failed" if w_idx == 19 else "sent"
        if status_val == "failed":
            delivery = "failed"
        log_dt = now - timedelta(days=(w_idx % 12), hours=(w_idx % 8))
        wa_logs.append({
            "id": f"demo-walog-{w_idx:03d}",
            "operator_id": DEMO_OPERATOR_ID,
            "recipient_phone": f"91{sub['whatsapp_number']}",
            "subscriber_id": sub["id"],
            "subscriber_name": sub["name"],
            "template_name": cat,
            "template_category": cat,
            "status": status_val,
            "delivery_status": delivery,
            "message_id": f"wamid.DEMO{w_idx:05d}",
            "error_message": "Simulated demo undelivered number" if status_val == "failed" else None,
            "cost": 0.5,
            "created_at": log_dt.isoformat(),
        })
    await target_db.whatsapp_message_logs.insert_many(wa_logs)

    if hasattr(target_db, "global_settings"):
        await refresh_whatsapp_stats_cache(target_db, operator_id=DEMO_OPERATOR_ID)

    # 14. SaaS Payment History & Support Tickets
    await target_db.saas_payments.insert_one({
        "id": "demo-saas-pay-001",
        "operator_id": DEMO_OPERATOR_ID,
        "saas_plan_id": saas_plan["id"],
        "saas_plan_name": saas_plan["name"],
        "amount": 999.0,
        "status": "completed",
        "payment_gateway": "razorpay",
        "payment_id": "pay_demo_saas_001",
        "created_at": (now - timedelta(days=28)).isoformat(),
        "deleted_at": None,
    })

    await target_db.support_tickets.insert_one({
        "id": "demo-ticket-001",
        "operator_id": DEMO_OPERATOR_ID,
        "operator_name": "Skyline Fiber & Cable Networks",
        "user_id": DEMO_USER_ID,
        "user_name": "Aarav Sharma (Demo)",
        "title": "Sample Support Inquiry: Custom GST Footer Formatting",
        "description": "How do I highlight our HSN/SAC code prominently on printed thermal and A4 invoices?",
        "priority": "medium",
        "status": "resolved",
        "replies": [
            {
                "id": "demo-reply-001",
                "user_id": "admin",
                "user_name": "E-Bill Support",
                "role": "admin",
                "message": "You can customize your footer note and GST display directly under Settings -> Invoice Customization.",
                "created_at": (now - timedelta(days=10)).isoformat(),
            }
        ],
        "created_at": (now - timedelta(days=11)).isoformat(),
        "updated_at": (now - timedelta(days=10)).isoformat(),
    })

    return {
        "email": DEMO_EMAIL,
        "password": DEMO_PASSWORD,
        "operator_id": DEMO_OPERATOR_ID,
        "plans": len(plan_specs),
        "staff": len(staff_specs),
        "subscribers": len(subscribers),
        "invoices": len(invoices_created),
        "monthly_estimates": estimates,
        "wa_logs": len(wa_logs),
    }


async def main() -> None:
    from database import client, db, db_name
    try:
        summary = await seed_demo_account(db)
        print(f"\n[OK] Demo account seeded in database '{db_name}':")
        print(f"  Login Email : {summary['email']}")
        print(f"  Password    : {summary['password']}")
        print(f"  Operator ID : {summary['operator_id']}")
        print(f"  Plans       : {summary['plans']}")
        print(f"  Staff       : {summary['staff']}")
        print(f"  Subscribers : {summary['subscribers']}")
        print(f"  Invoices    : {summary['invoices']}")
        print(f"  WA Logs     : {summary['wa_logs']}\n")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
