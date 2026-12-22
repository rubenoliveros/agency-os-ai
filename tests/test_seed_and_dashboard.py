from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from scripts.seed_demo import seed_demo_data


def test_seed_demo_and_dashboard_end_to_end(api_client: TestClient, db_session: Session) -> None:
    ref = date(2026, 5, 15)
    count = seed_demo_data(db_session, reset=True, reference_date=ref)
    assert count == 4

    # Idempotent re-seed without reset keeps 4 clients
    assert seed_demo_data(db_session, reset=False, reference_date=ref) == 4

    health = api_client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    dashboard = api_client.get("/")
    assert dashboard.status_code == 200
    assert "Agency OS AI" in dashboard.text

    summary = api_client.get(
        "/api/v1/metrics/summary", params={"reference_date": ref.isoformat()}
    ).json()
    assert summary["active_clients"] == 4
    assert summary["high_risk_clients"] == 1
    assert summary["medium_risk_clients"] == 1
    assert summary["low_risk_clients"] == 2

    guardian = api_client.post(
        "/api/v1/agents/margin-guardian/run", params={"reference_date": ref.isoformat()}
    ).json()
    assert guardian["scanned_clients"] == 4
    assert guardian["alerts_triggered"] == 2
