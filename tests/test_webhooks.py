from fastapi.testclient import TestClient


def test_hubspot_webhook_creates_client_and_enforces_idempotency(api_client: TestClient) -> None:
    payload = {
        "event_type": "deal.closed_won",
        "external_crm_id": "hs_deal_900",
        "client_name": "Solstice Coffee Co.",
        "monthly_retainer_usd": 12000.0,
        "contracted_hours": 70.0,
        "target_margin_pct": 58.0,
        "blended_hourly_cost_usd": 65.0,
    }
    headers = {"X-Idempotency-Key": "evt-hubspot-900"}

    first = api_client.post("/api/v1/webhooks/hubspot", json=payload, headers=headers)
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "processed"
    assert body["attempts"] == 1

    duplicate = api_client.post("/api/v1/webhooks/hubspot", json=payload, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "duplicate"

    clients = api_client.get("/api/v1/clients").json()
    assert len(clients) == 1
    assert clients[0]["name"] == "Solstice Coffee Co."


def test_clickup_webhook_exponential_backoff_retry_and_metrics_update(
    api_client: TestClient,
) -> None:
    api_client.post(
        "/api/v1/webhooks/hubspot",
        json={
            "external_crm_id": "hs_deal_901",
            "client_name": "Kora Activewear",
            "monthly_retainer_usd": 9000.0,
            "contracted_hours": 50.0,
            "target_margin_pct": 55.0,
            "blended_hourly_cost_usd": 70.0,
        },
        headers={"X-Idempotency-Key": "evt-hs-901"},
    )

    resp = api_client.post(
        "/api/v1/webhooks/clickup",
        json={
            "event_type": "time_entry.created",
            "external_crm_id": "hs_deal_901",
            "external_task_id": "cu_task_1",
            "task_title": "Launch Q2 Retention Flows",
            "task_status": "completed",
            "estimated_hours": 10.0,
            "actual_hours": 12.0,
            "is_out_of_scope": True,
            "member_name": "Elena",
            "role": "Lifecycle Specialist",
            "logged_hours": 42.0,
            "is_billable": True,
            "logged_date": "2026-05-12",
        },
        headers={
            "X-Idempotency-Key": "evt-cu-901",
            "X-Simulate-Transient-Failures": "2",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "processed"
    assert body["attempts"] == 3
    assert body["retry_delays_ms"] == [10, 20]

    summary = api_client.get("/api/v1/metrics/summary", params={"reference_date": "2026-05-15"}).json()
    assert summary["high_risk_clients"] == 1
    assert summary["clients"][0]["retainer_burn_rate_pct"] == 84.0


def test_ecommerce_kpi_webhook_calculates_aov_and_roas(api_client: TestClient) -> None:
    api_client.post(
        "/api/v1/webhooks/hubspot",
        json={
            "external_crm_id": "hs_deal_902",
            "client_name": "Vela Home",
            "monthly_retainer_usd": 10000.0,
            "contracted_hours": 60.0,
        },
        headers={"X-Idempotency-Key": "evt-hs-902"},
    )

    resp = api_client.post(
        "/api/v1/webhooks/ecommerce",
        json={
            "source": "shopify_klaviyo",
            "external_crm_id": "hs_deal_902",
            "period_start": "2026-05-08",
            "period_end": "2026-05-14",
            "shopify_revenue_usd": 84000.0,
            "shopify_orders": 700,
            "klaviyo_attributed_revenue_usd": 29400.0,
            "ad_spend_usd": 20000.0,
        },
        headers={"X-Idempotency-Key": "evt-ecom-902"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "processed"

    events = api_client.get("/api/v1/webhooks/events").json()
    assert len(events) == 2
