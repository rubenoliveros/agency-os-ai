"""Seed realistic synthetic eCommerce agency data for local demos and Docker startup.

Usage:
    uv run python scripts/seed_demo.py
    uv run python scripts/seed_demo.py --reset
"""

from __future__ import annotations

import argparse
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.core.database import SessionLocal, init_db
from src.models.orm import (
    AgentRun,
    Client,
    EcommerceSnapshot,
    Project,
    Task,
    TimeEntry,
    WebhookEvent,
)
from src.services.metrics import calculate_agency_summary


def seed_demo_data(db: Session, *, reset: bool = False, reference_date: date | None = None) -> int:
    """Populate 4 realistic synthetic agency clients (healthy, over-serviced, at-risk, high-growth)."""
    if reset:
        for model in (AgentRun, WebhookEvent, EcommerceSnapshot, TimeEntry, Task, Project, Client):
            db.execute(delete(model))
        db.commit()

    existing_count = len(list(db.scalars(select(Client))))
    if existing_count > 0:
        return existing_count

    today = reference_date or date.today()
    month_anchor = date(today.year, today.month, min(today.day, 15))
    week_end = month_anchor
    week_start = week_end - timedelta(days=6)

    clients_spec = [
        {
            "profile": "healthy",
            "client": Client(
                name="Northwind Apparel",
                external_crm_id="hs_demo_northwind",
                monthly_retainer_usd=10000.0,
                contracted_hours=60.0,
                target_margin_pct=55.0,
                blended_hourly_cost_usd=65.0,
                account_manager_email="maya.am@agency-demo.local",
                founder_email="founder@agency-demo.local",
            ),
            "project": "Q2 Retention & Paid Social",
            "tasks": [
                ("Audit Meta Ads Creative Fatigue", "completed", 8.0, 7.5, False),
                ("Launch Post-Purchase Cross-Sell Flow", "completed", 6.0, 6.0, False),
                ("Build Summer Lookbook Landing Page", "in_progress", 10.0, 4.0, False),
            ],
            "entries": [
                ("Maya Lin", "Account Strategist", 12.0, True, 65.0, 4),
                ("Devon Park", "Klaviyo Specialist", 11.0, True, 62.0, 9),
                ("Samira Patel", "Performance Designer", 5.0, False, 60.0, 12),
            ],
            "snapshot": (92000.0, 810, 113.58, 28520.0, 19500.0, 4.72),
        },
        {
            "profile": "over-serviced",
            "client": Client(
                name="Lumen Skincare",
                external_crm_id="hs_demo_lumen",
                monthly_retainer_usd=8500.0,
                contracted_hours=50.0,
                target_margin_pct=55.0,
                blended_hourly_cost_usd=72.0,
                account_manager_email="carlos.am@agency-demo.local",
                founder_email="founder@agency-demo.local",
            ),
            "project": "Shopify CRO & Lifecycle Growth",
            "tasks": [
                ("Emergency Promo Banner Overhaul (Unplanned)", "completed", 2.0, 8.0, True),
                ("Custom Bundle Builder Checkout Fix", "in_progress", 4.0, 6.0, True),
                ("Monthly Klaviyo Campaign Calendar", "completed", 12.0, 14.0, False),
                ("PDP Subscription Widget QA", "review", 6.0, 5.0, False),
            ],
            "entries": [
                ("Jordan Reyes", "Shopify Developer", 22.0, True, 80.0, 5),
                ("Elena Vance", "Lifecycle Strategist", 16.0, True, 68.0, 10),
                ("Carlos Diaz", "Account Manager", 8.0, False, 65.0, 14),
            ],
            "snapshot": (64000.0, 740, 86.49, 17280.0, 18000.0, 3.56),
        },
        {
            "profile": "at-risk-margin",
            "client": Client(
                name="Kora Activewear",
                external_crm_id="hs_demo_kora",
                monthly_retainer_usd=7500.0,
                contracted_hours=55.0,
                target_margin_pct=55.0,
                blended_hourly_cost_usd=82.0,
                account_manager_email="maya.am@agency-demo.local",
                founder_email="founder@agency-demo.local",
            ),
            "project": "Paid Search & Retention Turnaround",
            "tasks": [
                ("Rebuild Google Shopping Feed Rules", "completed", 10.0, 12.0, False),
                ("Ad-hoc Influencer Seeding Dashboard", "completed", 3.0, 6.0, True),
                ("SMS Abandoned Cart A/B Test", "in_progress", 8.0, 5.0, False),
            ],
            "entries": [
                ("Liam Brooks", "Senior Paid Media", 24.0, True, 88.0, 6),
                ("Noah Kim", "Analytics Engineer", 12.0, True, 85.0, 11),
                ("Maya Lin", "Account Strategist", 6.0, False, 65.0, 14),
            ],
            "snapshot": (54000.0, 490, 110.20, 12960.0, 16500.0, 3.27),
        },
        {
            "profile": "high-growth",
            "client": Client(
                name="Aurora Outdoor Gear",
                external_crm_id="hs_demo_aurora",
                monthly_retainer_usd=15000.0,
                contracted_hours=85.0,
                target_margin_pct=58.0,
                blended_hourly_cost_usd=68.0,
                account_manager_email="carlos.am@agency-demo.local",
                founder_email="founder@agency-demo.local",
            ),
            "project": "Full-Funnel Scale & VIP Retention",
            "tasks": [
                ("Launch Klaviyo VIP Tier Winback Flow", "completed", 8.0, 7.5, False),
                ("Scale Meta Advantage+ Trail Campaign", "completed", 10.0, 9.0, False),
                ("Optimize Mobile Cart Upsell Drawer", "completed", 7.0, 6.5, False),
                ("Prepare Q3 Product Drop Waitlist Funnel", "in_progress", 12.0, 4.0, False),
            ],
            "entries": [
                ("Elena Vance", "Lifecycle Strategist", 18.0, True, 68.0, 4),
                ("Liam Brooks", "Senior Paid Media", 16.0, True, 72.0, 9),
                ("Samira Patel", "Performance Designer", 10.0, True, 62.0, 13),
            ],
            "snapshot": (148000.0, 1120, 132.14, 51800.0, 27400.0, 5.40),
        },
    ]

    for spec in clients_spec:
        client: Client = spec["client"]
        db.add(client)
        db.flush()

        project = Project(
            client_id=client.id,
            name=spec["project"],
            external_pm_id=f"cu_proj_{client.id}",
            status="active",
            budget_hours=client.contracted_hours,
            start_date=date(today.year, today.month, 1),
        )
        db.add(project)
        db.flush()

        for idx, (title, status, est, actual, out_of_scope) in enumerate(spec["tasks"], start=1):
            db.add(
                Task(
                    client_id=client.id,
                    project_id=project.id,
                    external_task_id=f"cu_task_{client.id}_{idx}",
                    title=title,
                    status=status,
                    estimated_hours=est,
                    actual_hours=actual,
                    is_out_of_scope=out_of_scope,
                    completed_at=datetime.now(UTC) if status == "completed" else None,
                )
            )

        for idx, (member, role, hours, billable, cost, day_num) in enumerate(
            spec["entries"], start=1
        ):
            safe_day = min(day_num, today.day if today.day >= 15 else day_num)
            logged = date(today.year, today.month, min(safe_day, 28))
            db.add(
                TimeEntry(
                    client_id=client.id,
                    project_id=project.id,
                    external_entry_id=f"cu_time_{client.id}_{idx}",
                    member_name=member,
                    role=role,
                    hours=hours,
                    is_billable=billable,
                    hourly_cost_usd=cost,
                    logged_date=logged,
                    notes=f"Seeded {spec['profile']} retainer activity",
                )
            )

        rev, orders, aov, klaviyo_rev, ad_spend, roas = spec["snapshot"]
        db.add(
            EcommerceSnapshot(
                client_id=client.id,
                period_start=week_start,
                period_end=week_end,
                shopify_revenue_usd=rev,
                shopify_orders=orders,
                aov_usd=aov,
                klaviyo_attributed_revenue_usd=klaviyo_rev,
                ad_spend_usd=ad_spend,
                roas=roas,
            )
        )

    db.commit()
    return len(clients_spec)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic demo data for agency-os-ai.")
    parser.add_argument("--reset", action="store_true", help="Clear existing data before seeding.")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        count = seed_demo_data(db, reset=args.reset)
        ref = date(date.today().year, date.today().month, 15)
        summary = calculate_agency_summary(db, reference_date=ref)
        print(f"Seeded {count} active eCommerce agency clients (ref date: {ref.isoformat()}).")
        print(
            f"Agency MRR: ${summary.total_monthly_retainer_usd:,.2f} | "
            f"Blended Margin: {summary.blended_agency_margin_pct:.1f}% | "
            f"Utilization: {summary.agency_team_utilization_pct:.1f}%"
        )
        print(
            f"Risk breakdown -> HIGH: {summary.high_risk_clients}, "
            f"MEDIUM: {summary.medium_risk_clients}, LOW: {summary.low_risk_clients}"
        )


if __name__ == "__main__":
    main()
