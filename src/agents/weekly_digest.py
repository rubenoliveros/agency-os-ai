import json
import time
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.llm_provider import LLMProvider, get_llm_provider
from src.models.orm import AgentRun, Client, EcommerceSnapshot, Task
from src.models.schemas import WeeklyClientDigestResponse

SYSTEM_PROMPT = (
    "You are the Weekly Client Digest Agent for an eCommerce & Marketing Agency. "
    "Combine completed ClickUp tasks with Shopify and Klaviyo KPIs into a concise, "
    "executive-ready weekly report. Return JSON with keys: executive_summary, "
    "completed_highlights, next_week_priorities, markdown_report, slack_summary."
)


def run_weekly_client_digest(
    db: Session,
    *,
    client_id: int,
    provider: LLMProvider | None = None,
) -> WeeklyClientDigestResponse:
    """Generate an executive weekly client digest from completed tasks and eCommerce snapshots."""
    client = db.get(Client, client_id)
    if not client:
        raise LookupError(f"Client {client_id} not found.")

    llm = provider or get_llm_provider()
    started = time.perf_counter()

    latest_snapshot = db.scalar(
        select(EcommerceSnapshot)
        .where(EcommerceSnapshot.client_id == client.id)
        .order_by(EcommerceSnapshot.period_end.desc())
        .limit(1)
    )
    completed_tasks = list(
        db.scalars(
            select(Task)
            .where(Task.client_id == client.id, Task.status == "completed")
            .order_by(Task.id.desc())
        )
    )
    upcoming_tasks = list(
        db.scalars(
            select(Task)
            .where(Task.client_id == client.id, Task.status.in_(["todo", "in_progress", "review"]))
            .order_by(Task.id.asc())
        )
    )

    today = date.today()
    period_start = latest_snapshot.period_start if latest_snapshot else (today - timedelta(days=7))
    period_end = latest_snapshot.period_end if latest_snapshot else today

    ecommerce_kpis: dict[str, float | int] = {
        "shopify_revenue_usd": latest_snapshot.shopify_revenue_usd if latest_snapshot else 0.0,
        "shopify_orders": latest_snapshot.shopify_orders if latest_snapshot else 0,
        "aov_usd": latest_snapshot.aov_usd if latest_snapshot else 0.0,
        "klaviyo_attributed_revenue_usd": (
            latest_snapshot.klaviyo_attributed_revenue_usd if latest_snapshot else 0.0
        ),
        "ad_spend_usd": latest_snapshot.ad_spend_usd if latest_snapshot else 0.0,
        "roas": latest_snapshot.roas if latest_snapshot else 0.0,
    }

    context = {
        "client_id": client.id,
        "client_name": client.name,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "ecommerce_kpis": ecommerce_kpis,
        "completed_tasks": [
            {"title": t.title, "actual_hours": t.actual_hours, "is_out_of_scope": t.is_out_of_scope}
            for t in completed_tasks
        ],
        "upcoming_tasks": [
            {"title": t.title, "status": t.status, "estimated_hours": t.estimated_hours}
            for t in upcoming_tasks
        ],
    }

    raw_output = llm.generate_json(
        task_name="weekly_digest",
        system_prompt=SYSTEM_PROMPT,
        user_prompt=f"Write the weekly client digest for {client.name}.",
        context=context,
    )

    digest = WeeklyClientDigestResponse(
        provider=llm.provider_name,
        model=llm.model_name,
        client_id=client.id,
        client_name=client.name,
        period_start=period_start,
        period_end=period_end,
        executive_summary=raw_output["executive_summary"],
        completed_highlights=raw_output["completed_highlights"],
        ecommerce_kpis=ecommerce_kpis,
        next_week_priorities=raw_output["next_week_priorities"],
        markdown_report=raw_output["markdown_report"],
        slack_summary=raw_output["slack_summary"],
    )

    elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
    usage = getattr(llm, "last_usage", None)
    db.add(
        AgentRun(
            agent_name="weekly_digest",
            client_id=client.id,
            provider=llm.provider_name,
            model=llm.model_name,
            output_json=json.dumps(digest.model_dump(), default=str),
            status="success",
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            estimated_cost_usd=usage.estimated_cost_usd if usage else 0.0,
            latency_ms=elapsed_ms,
        )
    )
    db.commit()
    return digest
