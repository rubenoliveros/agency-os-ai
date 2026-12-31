from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ClientCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    external_crm_id: str | None = None
    status: str = "active"
    monthly_retainer_usd: float = Field(..., gt=0)
    contracted_hours: float = Field(..., gt=0)
    target_margin_pct: float = Field(default=55.0, ge=0, le=100)
    blended_hourly_cost_usd: float = Field(default=65.0, gt=0)
    account_manager_email: str = "am@agency-demo.local"
    founder_email: str = "founder@agency-demo.local"


class ClientRead(ClientCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


class ClientMetrics(BaseModel):
    client_id: int
    client_name: str
    reference_date: date
    day_of_month: int
    days_in_month: int
    monthly_retainer_usd: float
    contracted_hours: float
    target_margin_pct: float
    blended_hourly_cost_usd: float
    total_logged_hours: float
    billable_hours: float
    non_billable_hours: float
    out_of_scope_hours: float
    overage_hours: float
    delivery_cost_usd: float
    gross_margin_usd: float
    client_margin_pct: float
    margin_gap_pct: float
    retainer_burn_rate_pct: float
    team_utilization_pct: float
    projected_month_end_hours: float
    projected_overage_cost_usd: float
    over_servicing_risk: Literal["LOW", "MEDIUM", "HIGH"]
    risk_reasons: list[str]


class AgencyMetricsSummary(BaseModel):
    reference_date: date
    active_clients: int
    total_monthly_retainer_usd: float
    total_delivery_cost_usd: float
    blended_agency_margin_pct: float
    agency_team_utilization_pct: float
    high_risk_clients: int
    medium_risk_clients: int
    low_risk_clients: int
    clients: list[ClientMetrics]


# --- Webhook Payloads ---


class HubSpotDealWebhook(BaseModel):
    event_type: str = "deal.closed_won"
    external_crm_id: str = Field(..., min_length=1)
    client_name: str = Field(..., min_length=1)
    monthly_retainer_usd: float = Field(..., gt=0)
    contracted_hours: float = Field(..., gt=0)
    target_margin_pct: float = Field(default=55.0, ge=0, le=100)
    blended_hourly_cost_usd: float = Field(default=65.0, gt=0)
    account_manager_email: str = "am@agency-demo.local"
    founder_email: str = "founder@agency-demo.local"


class ClickUpEventWebhook(BaseModel):
    event_type: Literal["task.updated", "time_entry.created"] = "task.updated"
    client_id: int | None = None
    external_crm_id: str | None = None
    external_task_id: str | None = None
    task_title: str | None = None
    task_status: Literal["todo", "in_progress", "review", "completed"] = "in_progress"
    estimated_hours: float = Field(default=0.0, ge=0)
    actual_hours: float = Field(default=0.0, ge=0)
    is_out_of_scope: bool = False
    external_entry_id: str | None = None
    member_name: str | None = None
    role: str = "Specialist"
    logged_hours: float = Field(default=0.0, ge=0)
    is_billable: bool = True
    hourly_cost_usd: float | None = Field(default=None, gt=0)
    logged_date: date | None = None
    notes: str | None = None


class EcommerceKPIWebhook(BaseModel):
    event_type: str = "kpi.weekly_snapshot"
    source: Literal["shopify", "klaviyo", "shopify_klaviyo"] = "shopify_klaviyo"
    client_id: int | None = None
    external_crm_id: str | None = None
    period_start: date
    period_end: date
    shopify_revenue_usd: float = Field(..., ge=0)
    shopify_orders: int = Field(default=0, ge=0)
    aov_usd: float | None = Field(default=None, ge=0)
    klaviyo_attributed_revenue_usd: float = Field(default=0.0, ge=0)
    ad_spend_usd: float = Field(default=0.0, ge=0)
    roas: float | None = Field(default=None, ge=0)


class WebhookResponse(BaseModel):
    status: Literal["processed", "duplicate"]
    idempotency_key: str
    source: str
    event_type: str
    attempts: int
    retry_delays_ms: list[int] = Field(default_factory=list)
    detail: str


# --- AI Agent Outputs ---


class SlackAlertBlock(BaseModel):
    channel: str
    severity: Literal["INFO", "WARNING", "CRITICAL"]
    headline: str
    summary: str
    impact_dollars: float
    impact_hours: float
    recommended_actions: list[str]


class ScopeResetEmailDraft(BaseModel):
    to: str
    cc: list[str] = Field(default_factory=list)
    subject: str
    body: str


class MarginGuardianClientReport(BaseModel):
    client_id: int
    client_name: str
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    client_margin_pct: float
    target_margin_pct: float
    retainer_burn_rate_pct: float
    impact_dollars: float
    impact_hours: float
    slack_alert: SlackAlertBlock
    scope_reset_email: ScopeResetEmailDraft | None = None


class MarginGuardianResponse(BaseModel):
    provider: str
    model: str
    reference_date: date
    scanned_clients: int
    alerts_triggered: int
    reports: list[MarginGuardianClientReport]


class WeeklyClientDigestResponse(BaseModel):
    provider: str
    model: str
    client_id: int
    client_name: str
    period_start: date
    period_end: date
    executive_summary: str
    completed_highlights: list[str]
    ecommerce_kpis: dict[str, float | int]
    next_week_priorities: list[str]
    markdown_report: str
    slack_summary: str


class AgentTelemetryBreakdown(BaseModel):
    agent_name: str
    runs: int
    avg_latency_ms: float
    p95_latency_ms: int
    total_tokens: int
    estimated_cost_usd: float


class AgentTelemetrySummary(BaseModel):
    total_runs: int
    success_runs: int
    error_runs: int
    success_rate_pct: float
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_estimated_cost_usd: float
    avg_latency_ms: float
    p95_latency_ms: int
    by_agent: list[AgentTelemetryBreakdown]
