from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.margin_guardian import run_margin_guardian
from src.agents.weekly_digest import run_weekly_client_digest
from src.core.database import get_db
from src.models.orm import AgentRun
from src.models.schemas import MarginGuardianResponse, WeeklyClientDigestResponse

router = APIRouter(prefix="/api/v1/agents", tags=["AI Agents"])


@router.post("/margin-guardian/run", response_model=MarginGuardianResponse)
def trigger_margin_guardian(
    client_id: int | None = Query(default=None, description="Optional single client ID to scan."),
    reference_date: date | None = Query(
        default=None, description="Optional YYYY-MM-DD date for burn-rate evaluation."
    ),
    db: Session = Depends(get_db),
) -> MarginGuardianResponse:
    """Run the Margin Guardian Agent across active retainers."""
    return run_margin_guardian(db, reference_date=reference_date, client_id=client_id)


@router.post("/weekly-digest/{client_id}", response_model=WeeklyClientDigestResponse)
def trigger_weekly_digest(
    client_id: int,
    db: Session = Depends(get_db),
) -> WeeklyClientDigestResponse:
    """Run the Weekly Client Digest Agent for a specific client."""
    try:
        return run_weekly_client_digest(db, client_id=client_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/runs")
def list_agent_runs(limit: int = 20, db: Session = Depends(get_db)) -> list[dict]:
    """Inspect recent AI agent runs for observability and auditing."""
    runs = list(db.scalars(select(AgentRun).order_by(AgentRun.id.desc()).limit(min(limit, 100))))
    return [
        {
            "id": r.id,
            "agent_name": r.agent_name,
            "client_id": r.client_id,
            "provider": r.provider,
            "model": r.model,
            "latency_ms": r.latency_ms,
            "created_at": r.created_at,
        }
        for r in runs
    ]
