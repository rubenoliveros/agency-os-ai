import math
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.margin_guardian import run_margin_guardian
from src.agents.weekly_digest import run_weekly_client_digest
from src.core.database import get_db
from src.models.orm import AgentRun
from src.models.schemas import (
    AgentTelemetryBreakdown,
    AgentTelemetrySummary,
    MarginGuardianResponse,
    WeeklyClientDigestResponse,
)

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


def _percentile_95(values: list[int]) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    idx = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[idx]


@router.get("/telemetry", response_model=AgentTelemetrySummary)
def get_agent_telemetry(db: Session = Depends(get_db)) -> AgentTelemetrySummary:
    """Return LLM observability metrics: p95 latency, token totals, cost, and success rate."""
    runs = list(db.scalars(select(AgentRun).order_by(AgentRun.id.asc())))
    total = len(runs)
    if total == 0:
        return AgentTelemetrySummary(
            total_runs=0,
            success_runs=0,
            error_runs=0,
            success_rate_pct=100.0,
            total_prompt_tokens=0,
            total_completion_tokens=0,
            total_tokens=0,
            total_estimated_cost_usd=0.0,
            avg_latency_ms=0.0,
            p95_latency_ms=0,
            by_agent=[],
        )

    success_runs = sum(1 for r in runs if r.status == "success")
    error_runs = total - success_runs
    latencies = [r.latency_ms for r in runs]
    prompt_tokens = sum(r.prompt_tokens for r in runs)
    completion_tokens = sum(r.completion_tokens for r in runs)
    total_cost = round(sum(r.estimated_cost_usd for r in runs), 6)

    grouped: dict[str, list[AgentRun]] = defaultdict(list)
    for run in runs:
        grouped[run.agent_name].append(run)

    breakdown = [
        AgentTelemetryBreakdown(
            agent_name=name,
            runs=len(items),
            avg_latency_ms=round(sum(i.latency_ms for i in items) / len(items), 1),
            p95_latency_ms=_percentile_95([i.latency_ms for i in items]),
            total_tokens=sum(i.prompt_tokens + i.completion_tokens for i in items),
            estimated_cost_usd=round(sum(i.estimated_cost_usd for i in items), 6),
        )
        for name, items in sorted(grouped.items())
    ]

    return AgentTelemetrySummary(
        total_runs=total,
        success_runs=success_runs,
        error_runs=error_runs,
        success_rate_pct=round((success_runs / total) * 100.0, 1),
        total_prompt_tokens=prompt_tokens,
        total_completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        total_estimated_cost_usd=total_cost,
        avg_latency_ms=round(sum(latencies) / total, 1),
        p95_latency_ms=_percentile_95(latencies),
        by_agent=breakdown,
    )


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
            "status": r.status,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "estimated_cost_usd": r.estimated_cost_usd,
            "latency_ms": r.latency_ms,
            "created_at": r.created_at,
        }
        for r in runs
    ]
