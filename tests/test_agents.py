from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.orm import Client, EcommerceSnapshot, Task, TimeEntry


def test_margin_guardian_agent_flags_overserviced_client(
    api_client: TestClient, db_session: Session
) -> None:
    healthy = Client(
        name="Healthy Brand",
        monthly_retainer_usd=10000.0,
        contracted_hours=60.0,
        target_margin_pct=55.0,
        blended_hourly_cost_usd=65.0,
    )
    risky = Client(
        name="Over-Serviced Brand",
        monthly_retainer_usd=8000.0,
        contracted_hours=45.0,
        target_margin_pct=55.0,
        blended_hourly_cost_usd=70.0,
    )
    db_session.add_all([healthy, risky])
    db_session.flush()

    db_session.add_all(
        [
            TimeEntry(
                client_id=healthy.id,
                member_name="Alex",
                hours=20.0,
                is_billable=True,
                logged_date=date(2026, 5, 10),
            ),
            TimeEntry(
                client_id=risky.id,
                member_name="Jordan",
                hours=40.0,
                is_billable=True,
                logged_date=date(2026, 5, 12),
            ),
            Task(
                client_id=risky.id,
                title="Emergency Landing Page Redesign",
                status="in_progress",
                actual_hours=11.0,
                is_out_of_scope=True,
            ),
        ]
    )
    db_session.commit()

    resp = api_client.post(
        "/api/v1/agents/margin-guardian/run",
        params={"reference_date": "2026-05-15"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider"] == "mock"
    assert body["scanned_clients"] == 2
    assert body["alerts_triggered"] == 1

    report = body["reports"][0]
    assert report["client_name"] == "Over-Serviced Brand"
    assert report["risk_level"] == "HIGH"
    assert report["impact_dollars"] > 0
    assert report["slack_alert"]["severity"] == "CRITICAL"
    assert report["scope_reset_email"] is not None
    assert "Over-Serviced Brand" in report["scope_reset_email"]["subject"]


def test_weekly_client_digest_agent_combines_tasks_and_kpis(
    api_client: TestClient, db_session: Session
) -> None:
    client = Client(
        name="Aurora Outdoor Gear",
        monthly_retainer_usd=14000.0,
        contracted_hours=80.0,
        target_margin_pct=58.0,
        blended_hourly_cost_usd=68.0,
    )
    db_session.add(client)
    db_session.flush()

    db_session.add_all(
        [
            Task(
                client_id=client.id,
                title="Launch Klaviyo VIP Winback Flow",
                status="completed",
                actual_hours=6.5,
            ),
            Task(
                client_id=client.id,
                title="Optimize PDP Checkout Upsell",
                status="in_progress",
                estimated_hours=8.0,
            ),
            EcommerceSnapshot(
                client_id=client.id,
                period_start=date(2026, 5, 8),
                period_end=date(2026, 5, 14),
                shopify_revenue_usd=125000.0,
                shopify_orders=980,
                aov_usd=127.55,
                klaviyo_attributed_revenue_usd=43750.0,
                ad_spend_usd=25000.0,
                roas=5.0,
            ),
        ]
    )
    db_session.commit()

    resp = api_client.post(f"/api/v1/agents/weekly-digest/{client.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["client_name"] == "Aurora Outdoor Gear"
    assert body["ecommerce_kpis"]["shopify_revenue_usd"] == 125000.0
    assert len(body["completed_highlights"]) == 1
    assert "Launch Klaviyo VIP Winback Flow" in body["completed_highlights"][0]
    assert "# Weekly Client Digest: Aurora Outdoor Gear" in body["markdown_report"]

    runs = api_client.get("/api/v1/agents/runs").json()
    assert len(runs) == 1
    assert runs[0]["agent_name"] == "weekly_digest"
    assert runs[0]["prompt_tokens"] > 0
    assert runs[0]["completion_tokens"] > 0
    assert runs[0]["status"] == "success"


def test_agent_telemetry_handles_empty_and_computes_p95(
    api_client: TestClient, db_session: Session
) -> None:
    from src.models.orm import AgentRun

    empty = api_client.get("/api/v1/agents/telemetry")
    assert empty.status_code == 200
    assert empty.json()["total_runs"] == 0
    assert empty.json()["p95_latency_ms"] == 0

    for ms in [10, 20, 30, 40, 50, 60, 70, 80, 90, 250]:
        db_session.add(
            AgentRun(
                agent_name="margin_guardian",
                provider="mock",
                model="mock-agency-os-v1",
                output_json="{}",
                status="success",
                prompt_tokens=100,
                completion_tokens=50,
                estimated_cost_usd=0.001,
                latency_ms=ms,
            )
        )
    db_session.commit()

    resp = api_client.get("/api/v1/agents/telemetry")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_runs"] == 10
    assert body["success_rate_pct"] == 100.0
    assert body["total_tokens"] == 1500
    assert body["p95_latency_ms"] == 250
    assert body["by_agent"][0]["agent_name"] == "margin_guardian"
