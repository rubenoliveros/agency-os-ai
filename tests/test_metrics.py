from datetime import date

from sqlalchemy.orm import Session

from src.models.orm import Client, Task, TimeEntry
from src.services.metrics import calculate_agency_summary, calculate_client_metrics


def test_healthy_client_metrics(db_session: Session) -> None:
    client = Client(
        name="Northwind Apparel",
        external_crm_id="hs_101",
        monthly_retainer_usd=10000.0,
        contracted_hours=60.0,
        target_margin_pct=55.0,
        blended_hourly_cost_usd=65.0,
    )
    db_session.add(client)
    db_session.flush()

    db_session.add_all(
        [
            TimeEntry(
                client_id=client.id,
                member_name="Alex",
                role="Strategist",
                hours=25.0,
                is_billable=True,
                logged_date=date(2026, 5, 10),
            ),
            TimeEntry(
                client_id=client.id,
                member_name="Sam",
                role="Designer",
                hours=5.0,
                is_billable=False,
                logged_date=date(2026, 5, 12),
            ),
        ]
    )
    db_session.commit()

    metrics = calculate_client_metrics(db_session, client, reference_date=date(2026, 5, 15))

    assert metrics.total_logged_hours == 30.0
    assert metrics.billable_hours == 25.0
    assert metrics.non_billable_hours == 5.0
    assert metrics.delivery_cost_usd == 1950.0
    assert metrics.client_margin_pct == 80.5
    assert metrics.retainer_burn_rate_pct == 50.0
    assert metrics.team_utilization_pct == 83.33
    assert metrics.over_servicing_risk == "LOW"
    assert metrics.risk_reasons == []


def test_over_serviced_before_day_20_triggers_high_risk(db_session: Session) -> None:
    client = Client(
        name="Lumen Skincare",
        external_crm_id="hs_102",
        monthly_retainer_usd=8000.0,
        contracted_hours=50.0,
        target_margin_pct=55.0,
        blended_hourly_cost_usd=70.0,
    )
    db_session.add(client)
    db_session.flush()

    db_session.add(
        Task(
            client_id=client.id,
            title="Unplanned Shopify Theme Rebuild",
            status="in_progress",
            estimated_hours=4.0,
            actual_hours=12.0,
            is_out_of_scope=True,
        )
    )
    db_session.add(
        TimeEntry(
            client_id=client.id,
            member_name="Jordan",
            role="Developer",
            hours=44.0,
            is_billable=True,
            logged_date=date(2026, 5, 14),
        )
    )
    db_session.commit()

    metrics = calculate_client_metrics(db_session, client, reference_date=date(2026, 5, 15))

    assert metrics.retainer_burn_rate_pct == 88.0
    assert metrics.out_of_scope_hours == 12.0
    assert metrics.over_servicing_risk == "HIGH"
    assert any("before day 20" in reason for reason in metrics.risk_reasons)
    assert metrics.projected_overage_cost_usd > 0


def test_agency_summary_aggregates_clients(db_session: Session) -> None:
    c1 = Client(
        name="Client A",
        monthly_retainer_usd=10000.0,
        contracted_hours=50.0,
        target_margin_pct=55.0,
        blended_hourly_cost_usd=60.0,
    )
    c2 = Client(
        name="Client B",
        monthly_retainer_usd=5000.0,
        contracted_hours=30.0,
        target_margin_pct=55.0,
        blended_hourly_cost_usd=80.0,
    )
    db_session.add_all([c1, c2])
    db_session.flush()

    db_session.add_all(
        [
            TimeEntry(
                client_id=c1.id,
                member_name="Alex",
                hours=20.0,
                is_billable=True,
                logged_date=date(2026, 5, 10),
            ),
            TimeEntry(
                client_id=c2.id,
                member_name="Jordan",
                hours=35.0,
                is_billable=True,
                logged_date=date(2026, 5, 12),
            ),
        ]
    )
    db_session.commit()

    summary = calculate_agency_summary(db_session, reference_date=date(2026, 5, 15))

    assert summary.active_clients == 2
    assert summary.total_monthly_retainer_usd == 15000.0
    assert summary.total_delivery_cost_usd == 4000.0
    assert summary.high_risk_clients == 1
    assert summary.low_risk_clients == 1
