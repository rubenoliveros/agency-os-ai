import json
import time
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.agents.llm_provider import LLMProvider, get_llm_provider
from src.models.orm import AgentRun, Client
from src.models.schemas import (
    MarginGuardianClientReport,
    MarginGuardianResponse,
    ScopeResetEmailDraft,
    SlackAlertBlock,
)
from src.services.metrics import calculate_client_metrics

SYSTEM_PROMPT = (
    "You are the Margin Guardian Agent for an eCommerce & Marketing Agency. "
    "Analyze retainer burn rate, margin gap, and out-of-scope hours. "
    "Produce a structured JSON object with keys 'slack_alert' and 'scope_reset_email' "
    "using plain, founder-ready English and exact dollar/hour figures."
)


def run_margin_guardian(
    db: Session,
    *,
    reference_date: date | None = None,
    client_id: int | None = None,
    provider: LLMProvider | None = None,
) -> MarginGuardianResponse:
    """Scan active retainers for over-servicing or margin erosion and generate alerts + email drafts."""
    ref = reference_date or date.today()
    llm = provider or get_llm_provider()

    if client_id is not None:
        client = db.get(Client, client_id)
        clients = [client] if client else []
    else:
        clients = list(db.scalars(select(Client).where(Client.status == "active").order_by(Client.id)))

    reports: list[MarginGuardianClientReport] = []

    for client in clients:
        metrics = calculate_client_metrics(db, client, reference_date=ref)
        if metrics.over_servicing_risk == "LOW":
            continue

        started = time.perf_counter()
        target_gross_margin_usd = client.monthly_retainer_usd * (client.target_margin_pct / 100.0)
        margin_shortfall_usd = max(0.0, target_gross_margin_usd - metrics.gross_margin_usd)
        impact_dollars = round(max(metrics.projected_overage_cost_usd, margin_shortfall_usd), 2)
        impact_hours = round(
            max(
                metrics.overage_hours,
                max(0.0, metrics.projected_month_end_hours - metrics.contracted_hours),
                metrics.out_of_scope_hours,
            ),
            2,
        )

        context = {
            "client_id": client.id,
            "client_name": client.name,
            "founder_email": client.founder_email,
            "account_manager_email": client.account_manager_email,
            "risk_level": metrics.over_servicing_risk,
            "day_of_month": metrics.day_of_month,
            "contracted_hours": metrics.contracted_hours,
            "total_logged_hours": metrics.total_logged_hours,
            "out_of_scope_hours": metrics.out_of_scope_hours,
            "retainer_burn_rate_pct": metrics.retainer_burn_rate_pct,
            "client_margin_pct": metrics.client_margin_pct,
            "target_margin_pct": metrics.target_margin_pct,
            "impact_hours": impact_hours,
            "impact_dollars": impact_dollars,
            "risk_reasons": metrics.risk_reasons,
        }

        raw_output = llm.generate_json(
            task_name="margin_guardian",
            system_prompt=SYSTEM_PROMPT,
            user_prompt=(
                f"Generate a Slack alert and a plain-English scope-reset email draft for {client.name}."
            ),
            context=context,
        )

        slack_alert = SlackAlertBlock.model_validate(raw_output["slack_alert"])
        email_draft = (
            ScopeResetEmailDraft.model_validate(raw_output["scope_reset_email"])
            if raw_output.get("scope_reset_email")
            else None
        )

        report = MarginGuardianClientReport(
            client_id=client.id,
            client_name=client.name,
            risk_level=metrics.over_servicing_risk,
            client_margin_pct=metrics.client_margin_pct,
            target_margin_pct=metrics.target_margin_pct,
            retainer_burn_rate_pct=metrics.retainer_burn_rate_pct,
            impact_dollars=impact_dollars,
            impact_hours=impact_hours,
            slack_alert=slack_alert,
            scope_reset_email=email_draft,
        )
        reports.append(report)

        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        usage = getattr(llm, "last_usage", None)
        db.add(
            AgentRun(
                agent_name="margin_guardian",
                client_id=client.id,
                provider=llm.provider_name,
                model=llm.model_name,
                output_json=json.dumps(report.model_dump(), default=str),
                status="success",
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                estimated_cost_usd=usage.estimated_cost_usd if usage else 0.0,
                latency_ms=elapsed_ms,
            )
        )

    db.commit()

    return MarginGuardianResponse(
        provider=llm.provider_name,
        model=llm.model_name,
        reference_date=ref,
        scanned_clients=len(clients),
        alerts_triggered=len(reports),
        reports=reports,
    )
