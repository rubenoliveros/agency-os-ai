import calendar
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.orm import Client, Task, TimeEntry
from src.models.schemas import AgencyMetricsSummary, ClientMetrics


def _month_bounds(reference_date: date) -> tuple[date, date, int]:
    days_in_month = calendar.monthrange(reference_date.year, reference_date.month)[1]
    start = date(reference_date.year, reference_date.month, 1)
    end = date(reference_date.year, reference_date.month, days_in_month)
    return start, end, days_in_month


def calculate_client_metrics(
    db: Session,
    client: Client,
    reference_date: date | None = None,
) -> ClientMetrics:
    """Compute real-time margin, retainer burn rate, utilization, and over-servicing risk."""
    ref = reference_date or date.today()
    month_start, month_end, days_in_month = _month_bounds(ref)
    day_of_month = ref.day

    entries = list(
        db.scalars(
            select(TimeEntry).where(
                TimeEntry.client_id == client.id,
                TimeEntry.logged_date >= month_start,
                TimeEntry.logged_date <= month_end,
            )
        )
    )
    tasks = list(db.scalars(select(Task).where(Task.client_id == client.id)))

    total_logged_hours = sum(e.hours for e in entries)
    billable_hours = sum(e.hours for e in entries if e.is_billable)
    non_billable_hours = total_logged_hours - billable_hours
    out_of_scope_hours = sum(t.actual_hours for t in tasks if t.is_out_of_scope)

    delivery_cost_usd = sum(
        e.hours * (e.hourly_cost_usd if e.hourly_cost_usd is not None else client.blended_hourly_cost_usd)
        for e in entries
    )
    gross_margin_usd = client.monthly_retainer_usd - delivery_cost_usd
    client_margin_pct = (
        (gross_margin_usd / client.monthly_retainer_usd) * 100.0
        if client.monthly_retainer_usd > 0
        else 0.0
    )
    margin_gap_pct = client_margin_pct - client.target_margin_pct

    retainer_burn_rate_pct = (
        (total_logged_hours / client.contracted_hours) * 100.0
        if client.contracted_hours > 0
        else 0.0
    )
    team_utilization_pct = (
        (billable_hours / total_logged_hours) * 100.0 if total_logged_hours > 0 else 0.0
    )

    overage_hours = max(0.0, total_logged_hours - client.contracted_hours)
    projected_month_end_hours = (
        (total_logged_hours / day_of_month) * days_in_month if day_of_month > 0 else total_logged_hours
    )
    projected_overage_hours = max(0.0, projected_month_end_hours - client.contracted_hours)
    projected_overage_cost_usd = projected_overage_hours * client.blended_hourly_cost_usd

    risk_reasons: list[str] = []
    if retainer_burn_rate_pct > 80.0 and day_of_month < 20:
        risk_reasons.append(
            f"Retainer burn rate is {retainer_burn_rate_pct:.1f}% on day {day_of_month} (threshold: >80% before day 20)."
        )
    if retainer_burn_rate_pct >= 100.0:
        risk_reasons.append(
            f"Contracted hours exceeded by {overage_hours:.1f}h ({retainer_burn_rate_pct:.1f}% burned)."
        )
    if client_margin_pct < client.target_margin_pct:
        risk_reasons.append(
            f"Current margin ({client_margin_pct:.1f}%) is below target ({client.target_margin_pct:.1f}%)."
        )
    if out_of_scope_hours > 0:
        risk_reasons.append(
            f"{out_of_scope_hours:.1f}h logged on out-of-scope tasks indicating scope creep."
        )

    if (
        (retainer_burn_rate_pct > 80.0 and day_of_month < 20)
        or retainer_burn_rate_pct >= 100.0
        or client_margin_pct < (client.target_margin_pct - 15.0)
    ):
        risk_level = "HIGH"
    elif (
        client_margin_pct < client.target_margin_pct
        or retainer_burn_rate_pct >= 75.0
        or out_of_scope_hours > 0
    ):
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    return ClientMetrics(
        client_id=client.id,
        client_name=client.name,
        reference_date=ref,
        day_of_month=day_of_month,
        days_in_month=days_in_month,
        monthly_retainer_usd=round(client.monthly_retainer_usd, 2),
        contracted_hours=round(client.contracted_hours, 2),
        target_margin_pct=round(client.target_margin_pct, 2),
        blended_hourly_cost_usd=round(client.blended_hourly_cost_usd, 2),
        total_logged_hours=round(total_logged_hours, 2),
        billable_hours=round(billable_hours, 2),
        non_billable_hours=round(non_billable_hours, 2),
        out_of_scope_hours=round(out_of_scope_hours, 2),
        overage_hours=round(overage_hours, 2),
        delivery_cost_usd=round(delivery_cost_usd, 2),
        gross_margin_usd=round(gross_margin_usd, 2),
        client_margin_pct=round(client_margin_pct, 2),
        margin_gap_pct=round(margin_gap_pct, 2),
        retainer_burn_rate_pct=round(retainer_burn_rate_pct, 2),
        team_utilization_pct=round(team_utilization_pct, 2),
        projected_month_end_hours=round(projected_month_end_hours, 2),
        projected_overage_cost_usd=round(projected_overage_cost_usd, 2),
        over_servicing_risk=risk_level,
        risk_reasons=risk_reasons,
    )


def calculate_agency_summary(
    db: Session,
    reference_date: date | None = None,
) -> AgencyMetricsSummary:
    """Aggregate margin, utilization, and risk distribution across all active clients."""
    ref = reference_date or date.today()
    clients = list(db.scalars(select(Client).where(Client.status == "active").order_by(Client.id)))
    metrics_list = [calculate_client_metrics(db, client, reference_date=ref) for client in clients]

    total_retainer = sum(m.monthly_retainer_usd for m in metrics_list)
    total_cost = sum(m.delivery_cost_usd for m in metrics_list)
    total_hours = sum(m.total_logged_hours for m in metrics_list)
    total_billable = sum(m.billable_hours for m in metrics_list)

    blended_margin = (
        ((total_retainer - total_cost) / total_retainer) * 100.0 if total_retainer > 0 else 0.0
    )
    agency_utilization = (total_billable / total_hours) * 100.0 if total_hours > 0 else 0.0

    return AgencyMetricsSummary(
        reference_date=ref,
        active_clients=len(metrics_list),
        total_monthly_retainer_usd=round(total_retainer, 2),
        total_delivery_cost_usd=round(total_cost, 2),
        blended_agency_margin_pct=round(blended_margin, 2),
        agency_team_utilization_pct=round(agency_utilization, 2),
        high_risk_clients=sum(1 for m in metrics_list if m.over_servicing_risk == "HIGH"),
        medium_risk_clients=sum(1 for m in metrics_list if m.over_servicing_risk == "MEDIUM"),
        low_risk_clients=sum(1 for m in metrics_list if m.over_servicing_risk == "LOW"),
        clients=metrics_list,
    )
