import hashlib
import json
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.database import get_db
from src.models.orm import Client, EcommerceSnapshot, Task, TimeEntry, WebhookEvent
from src.models.schemas import (
    ClickUpEventWebhook,
    EcommerceKPIWebhook,
    HubSpotDealWebhook,
    WebhookResponse,
)
from src.services.retry import TransientWebhookError, execute_with_backoff

router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhooks (n8n / Make / Zapier)"])


def _verify_webhook_secret(x_webhook_secret: str | None) -> None:
    expected = get_settings().webhook_shared_secret
    if expected and x_webhook_secret != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-Webhook-Secret header.",
        )


def _derive_idempotency_key(source: str, payload_json: str, header_key: str | None) -> str:
    if header_key and header_key.strip():
        return header_key.strip()
    digest = hashlib.sha256(f"{source}:{payload_json}".encode()).hexdigest()[:24]
    return f"{source}-{digest}"


def _resolve_client(
    db: Session, client_id: int | None, external_crm_id: str | None
) -> Client:
    client: Client | None = None
    if client_id is not None:
        client = db.get(Client, client_id)
    elif external_crm_id:
        client = db.scalar(select(Client).where(Client.external_crm_id == external_crm_id))
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target client not found. Provide a valid client_id or external_crm_id.",
        )
    return client


def _record_and_execute(
    db: Session,
    *,
    source: str,
    event_type: str,
    payload_dict: dict,
    idempotency_header: str | None,
    simulate_failures: int,
    handler,
) -> WebhookResponse:
    payload_json = json.dumps(payload_dict, sort_keys=True, default=str)
    idem_key = _derive_idempotency_key(source, payload_json, idempotency_header)

    existing = db.scalar(select(WebhookEvent).where(WebhookEvent.idempotency_key == idem_key))
    if existing:
        return WebhookResponse(
            status="duplicate",
            idempotency_key=idem_key,
            source=source,
            event_type=event_type,
            attempts=existing.attempts,
            retry_delays_ms=[],
            detail="Event already processed; skipped via idempotency key.",
        )

    def _run_attempt(attempt: int) -> str:
        if attempt <= simulate_failures:
            raise TransientWebhookError(f"Simulated transient failure #{attempt}")
        return handler()

    try:
        outcome = execute_with_backoff(_run_attempt, max_attempts=4, base_delay_ms=10)
    except TransientWebhookError as exc:
        failed_event = WebhookEvent(
            idempotency_key=idem_key,
            source=source,
            event_type=event_type,
            payload_json=payload_json,
            status="failed",
            attempts=4,
            last_error=str(exc),
        )
        db.add(failed_event)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Webhook failed after retries: {exc}",
        ) from exc

    event = WebhookEvent(
        idempotency_key=idem_key,
        source=source,
        event_type=event_type,
        payload_json=payload_json,
        status="processed",
        attempts=outcome.attempts,
        processed_at=datetime.now(UTC),
    )
    db.add(event)
    db.commit()

    return WebhookResponse(
        status="processed",
        idempotency_key=idem_key,
        source=source,
        event_type=event_type,
        attempts=outcome.attempts,
        retry_delays_ms=outcome.retry_delays_ms,
        detail=outcome.result,
    )


@router.post("/hubspot", response_model=WebhookResponse)
def ingest_hubspot_deal(
    payload: HubSpotDealWebhook,
    x_idempotency_key: str | None = Header(default=None),
    x_webhook_secret: str | None = Header(default=None),
    x_simulate_transient_failures: int = Header(default=0, ge=0, le=5),
    db: Session = Depends(get_db),
) -> WebhookResponse:
    """Ingest a HubSpot closed-won deal or retainer update (idempotent)."""
    _verify_webhook_secret(x_webhook_secret)

    def _handle() -> str:
        client = db.scalar(
            select(Client).where(Client.external_crm_id == payload.external_crm_id)
        )
        if client:
            client.name = payload.client_name
            client.monthly_retainer_usd = payload.monthly_retainer_usd
            client.contracted_hours = payload.contracted_hours
            client.target_margin_pct = payload.target_margin_pct
            client.blended_hourly_cost_usd = payload.blended_hourly_cost_usd
            client.account_manager_email = payload.account_manager_email
            client.founder_email = payload.founder_email
            db.flush()
            return f"Updated retainer for client '{client.name}' (id={client.id})."

        client = Client(
            name=payload.client_name,
            external_crm_id=payload.external_crm_id,
            monthly_retainer_usd=payload.monthly_retainer_usd,
            contracted_hours=payload.contracted_hours,
            target_margin_pct=payload.target_margin_pct,
            blended_hourly_cost_usd=payload.blended_hourly_cost_usd,
            account_manager_email=payload.account_manager_email,
            founder_email=payload.founder_email,
        )
        db.add(client)
        db.flush()
        return f"Created client '{client.name}' (id={client.id}) from HubSpot deal."

    return _record_and_execute(
        db,
        source="hubspot",
        event_type=payload.event_type,
        payload_dict=payload.model_dump(),
        idempotency_header=x_idempotency_key,
        simulate_failures=x_simulate_transient_failures,
        handler=_handle,
    )


@router.post("/clickup", response_model=WebhookResponse)
def ingest_clickup_event(
    payload: ClickUpEventWebhook,
    x_idempotency_key: str | None = Header(default=None),
    x_webhook_secret: str | None = Header(default=None),
    x_simulate_transient_failures: int = Header(default=0, ge=0, le=5),
    db: Session = Depends(get_db),
) -> WebhookResponse:
    """Ingest ClickUp task status updates and/or logged time entries."""
    _verify_webhook_secret(x_webhook_secret)
    client = _resolve_client(db, payload.client_id, payload.external_crm_id)

    def _handle() -> str:
        actions: list[str] = []
        task: Task | None = None

        if payload.external_task_id or payload.task_title:
            if payload.external_task_id:
                task = db.scalar(
                    select(Task).where(Task.external_task_id == payload.external_task_id)
                )
            if task:
                if payload.task_title:
                    task.title = payload.task_title
                task.status = payload.task_status
                task.estimated_hours = payload.estimated_hours or task.estimated_hours
                task.actual_hours = payload.actual_hours or task.actual_hours
                task.is_out_of_scope = payload.is_out_of_scope
                if payload.task_status == "completed" and task.completed_at is None:
                    task.completed_at = datetime.now(UTC)
                actions.append(f"updated task '{task.title}'")
            else:
                task = Task(
                    client_id=client.id,
                    external_task_id=payload.external_task_id,
                    title=payload.task_title or "Untitled ClickUp Task",
                    status=payload.task_status,
                    estimated_hours=payload.estimated_hours,
                    actual_hours=payload.actual_hours,
                    is_out_of_scope=payload.is_out_of_scope,
                    completed_at=(
                        datetime.now(UTC) if payload.task_status == "completed" else None
                    ),
                )
                db.add(task)
                db.flush()
                actions.append(f"created task '{task.title}'")

        if payload.logged_hours > 0:
            entry = TimeEntry(
                client_id=client.id,
                task_id=task.id if task else None,
                external_entry_id=payload.external_entry_id,
                member_name=payload.member_name or "Agency Team Member",
                role=payload.role,
                hours=payload.logged_hours,
                is_billable=payload.is_billable,
                hourly_cost_usd=payload.hourly_cost_usd,
                logged_date=payload.logged_date or date.today(),
                notes=payload.notes,
            )
            db.add(entry)
            db.flush()
            actions.append(f"logged {payload.logged_hours}h for {entry.member_name}")

        return f"Client '{client.name}': " + (", ".join(actions) or "no-op")

    return _record_and_execute(
        db,
        source="clickup",
        event_type=payload.event_type,
        payload_dict=payload.model_dump(),
        idempotency_header=x_idempotency_key,
        simulate_failures=x_simulate_transient_failures,
        handler=_handle,
    )


@router.post("/ecommerce", response_model=WebhookResponse)
def ingest_ecommerce_kpis(
    payload: EcommerceKPIWebhook,
    x_idempotency_key: str | None = Header(default=None),
    x_webhook_secret: str | None = Header(default=None),
    x_simulate_transient_failures: int = Header(default=0, ge=0, le=5),
    db: Session = Depends(get_db),
) -> WebhookResponse:
    """Ingest weekly Shopify & Klaviyo KPI snapshots."""
    _verify_webhook_secret(x_webhook_secret)
    client = _resolve_client(db, payload.client_id, payload.external_crm_id)

    def _handle() -> str:
        aov = (
            payload.aov_usd
            if payload.aov_usd is not None
            else (
                round(payload.shopify_revenue_usd / payload.shopify_orders, 2)
                if payload.shopify_orders > 0
                else 0.0
            )
        )
        roas = (
            payload.roas
            if payload.roas is not None
            else (
                round(payload.shopify_revenue_usd / payload.ad_spend_usd, 2)
                if payload.ad_spend_usd > 0
                else 0.0
            )
        )
        snapshot = EcommerceSnapshot(
            client_id=client.id,
            period_start=payload.period_start,
            period_end=payload.period_end,
            shopify_revenue_usd=payload.shopify_revenue_usd,
            shopify_orders=payload.shopify_orders,
            aov_usd=aov,
            klaviyo_attributed_revenue_usd=payload.klaviyo_attributed_revenue_usd,
            ad_spend_usd=payload.ad_spend_usd,
            roas=roas,
        )
        db.add(snapshot)
        db.flush()
        return (
            f"Stored KPI snapshot for '{client.name}' "
            f"(${payload.shopify_revenue_usd:,.0f} Shopify rev, "
            f"${payload.klaviyo_attributed_revenue_usd:,.0f} Klaviyo rev)."
        )

    return _record_and_execute(
        db,
        source=payload.source,
        event_type=payload.event_type,
        payload_dict=payload.model_dump(),
        idempotency_header=x_idempotency_key,
        simulate_failures=x_simulate_transient_failures,
        handler=_handle,
    )


@router.get("/events")
def list_recent_webhook_events(
    limit: int = 20,
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return recent ingested webhook events for operational auditing."""
    events = list(
        db.scalars(select(WebhookEvent).order_by(WebhookEvent.id.desc()).limit(min(limit, 100)))
    )
    return [
        {
            "id": e.id,
            "idempotency_key": e.idempotency_key,
            "source": e.source,
            "event_type": e.event_type,
            "status": e.status,
            "attempts": e.attempts,
            "received_at": e.received_at,
            "processed_at": e.processed_at,
        }
        for e in events
    ]
