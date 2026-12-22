import json
from abc import ABC, abstractmethod
from typing import Any

from src.core.config import Settings, get_settings


class LLMProvider(ABC):
    """Clean provider abstraction supporting Anthropic, OpenAI, and deterministic Mock mode."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate_json(
        self,
        *,
        task_name: str,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """Return a structured JSON dictionary for the requested agent task."""


class MockLLMProvider(LLMProvider):
    """Deterministic zero-cost LLM provider for local testing, CI, and portfolio demos."""

    provider_name = "mock"
    model_name = "mock-agency-os-v1"

    def generate_json(
        self,
        *,
        task_name: str,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        if task_name == "margin_guardian":
            return self._mock_margin_guardian(context)
        if task_name == "weekly_digest":
            return self._mock_weekly_digest(context)
        raise ValueError(f"Unsupported mock task: {task_name}")

    def _mock_margin_guardian(self, ctx: dict[str, Any]) -> dict[str, Any]:
        client_name = ctx["client_name"]
        risk = ctx["risk_level"]
        burn = ctx["retainer_burn_rate_pct"]
        margin = ctx["client_margin_pct"]
        target = ctx["target_margin_pct"]
        impact_hours = ctx["impact_hours"]
        impact_dollars = ctx["impact_dollars"]
        out_of_scope = ctx["out_of_scope_hours"]
        day = ctx["day_of_month"]
        founder_email = ctx["founder_email"]
        am_email = ctx["account_manager_email"]

        severity = "CRITICAL" if risk == "HIGH" else "WARNING"
        actions = [
            f"Freeze non-contracted requests for {client_name} until scope alignment is signed off.",
            f"Audit {out_of_scope:.1f}h of out-of-scope work and convert recurring asks into a change order."
            if out_of_scope > 0
            else f"Reallocate senior hours on {client_name} to protect the {target:.0f}% target margin.",
            "Schedule a 15-minute scope-reset call with the client stakeholder within 48 hours.",
        ]

        slack_alert = {
            "channel": "#agency-margin-alerts",
            "severity": severity,
            "headline": f"[{severity}] Margin Risk on {client_name}: {burn:.1f}% retainer burned by day {day}",
            "summary": (
                f"{client_name} is tracking at {margin:.1f}% margin (target: {target:.1f}%) with "
                f"{burn:.1f}% of contracted hours consumed. Projected impact: {impact_hours:.1f}h "
                f"(${impact_dollars:,.2f} at risk)."
            ),
            "impact_dollars": round(impact_dollars, 2),
            "impact_hours": round(impact_hours, 2),
            "recommended_actions": actions,
        }

        email_body = (
            f"Hi {client_name} team,\n\n"
            f"Quick proactive check-in on our monthly retainer pacing. As of day {day}, our team has "
            f"invested {ctx['total_logged_hours']:.1f} of the {ctx['contracted_hours']:.0f} contracted hours "
            f"({burn:.1f}%), largely driven by additional requests outside our original sprint plan"
            + (f" ({out_of_scope:.1f}h out-of-scope)." if out_of_scope > 0 else ".")
            + "\n\n"
            f"To keep your top revenue-driving initiatives moving without slowing down delivery, we have "
            f"two straightforward options for the rest of the month:\n"
            f"1. Prioritize our core contracted deliverables and move extra requests into next month's sprint.\n"
            f"2. Approve a one-time flex block of {max(5.0, round(impact_hours, 1)):.1f} hours "
            f"(~${max(500.0, round(impact_dollars, 0)):,.0f}) so we can ship everything this month.\n\n"
            f"Let me know which option works best for you, or grab 15 minutes tomorrow so we can align.\n\n"
            f"Best,\nAgency Founder"
        )

        scope_reset_email = {
            "to": founder_email,
            "cc": [am_email],
            "subject": f"[Draft for Founder Review] Retainer Pacing & Scope Alignment — {client_name}",
            "body": email_body,
        }

        return {
            "slack_alert": slack_alert,
            "scope_reset_email": scope_reset_email,
        }

    def _mock_weekly_digest(self, ctx: dict[str, Any]) -> dict[str, Any]:
        client_name = ctx["client_name"]
        kpis = ctx["ecommerce_kpis"]
        completed = ctx["completed_tasks"]
        upcoming = ctx["upcoming_tasks"]

        rev = kpis.get("shopify_revenue_usd", 0.0)
        klaviyo_rev = kpis.get("klaviyo_attributed_revenue_usd", 0.0)
        klaviyo_share = (klaviyo_rev / rev * 100.0) if rev > 0 else 0.0
        roas = kpis.get("roas", 0.0)
        orders = kpis.get("shopify_orders", 0)

        highlights = (
            [f"Shipped: {t['title']} ({t['actual_hours']:.1f}h)" for t in completed[:5]]
            if completed
            else ["Maintained active campaign monitoring and lifecycle optimization."]
        )
        priorities = (
            [f"In progress: {t['title']}" for t in upcoming[:4]]
            if upcoming
            else ["Review weekly conversion funnel and prepare next promotional calendar."]
        )

        exec_summary = (
            f"{client_name} generated ${rev:,.0f} in Shopify revenue across {orders:,} orders "
            f"(ROAS {roas:.2f}x), with Klaviyo attributing ${klaviyo_rev:,.0f} ({klaviyo_share:.1f}% of revenue). "
            f"The team completed {len(completed)} deliverable(s) this week."
        )

        markdown_lines = [
            f"# Weekly Client Digest: {client_name}",
            f"**Period:** {ctx['period_start']} to {ctx['period_end']}",
            "",
            "## Executive Summary",
            exec_summary,
            "",
            "## eCommerce Performance",
            f"- **Shopify Revenue:** ${rev:,.2f} ({orders:,} orders, AOV ${kpis.get('aov_usd', 0.0):,.2f})",
            f"- **Klaviyo Attributed Revenue:** ${klaviyo_rev:,.2f} ({klaviyo_share:.1f}% share)",
            f"- **Ad Spend / ROAS:** ${kpis.get('ad_spend_usd', 0.0):,.2f} / {roas:.2f}x",
            "",
            "## Completed This Week",
            *[f"- {item}" for item in highlights],
            "",
            "## Next Week Priorities",
            *[f"- {item}" for item in priorities],
        ]

        slack_summary = (
            f"*{client_name} — Weekly Digest ({ctx['period_start']} → {ctx['period_end']})*\n"
            f"• Shopify: ${rev:,.0f} ({orders:,} orders) | Klaviyo: ${klaviyo_rev:,.0f} ({klaviyo_share:.1f}%) | ROAS: {roas:.2f}x\n"
            f"• Shipped {len(completed)} task(s); {len(priorities)} priority item(s) queued for next week."
        )

        return {
            "executive_summary": exec_summary,
            "completed_highlights": highlights,
            "next_week_priorities": priorities,
            "markdown_report": "\n".join(markdown_lines),
            "slack_summary": slack_summary,
        }


class AnthropicProvider(LLMProvider):
    """Anthropic Claude provider using the official anthropic Python SDK."""

    provider_name = "anthropic"

    def __init__(self, api_key: str, model: str) -> None:
        from anthropic import Anthropic

        self.model_name = model
        self._client = Anthropic(api_key=api_key)

    def generate_json(
        self,
        *,
        task_name: str,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        response = self._client.messages.create(
            model=self.model_name,
            max_tokens=1200,
            system=system_prompt + "\nReturn ONLY valid JSON matching the requested schema.",
            messages=[
                {
                    "role": "user",
                    "content": f"{user_prompt}\n\nContext JSON:\n{json.dumps(context, default=str)}",
                }
            ],
        )
        raw_text = response.content[0].text.strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").removeprefix("json").strip()
        return json.loads(raw_text)


class OpenAIProvider(LLMProvider):
    """OpenAI provider using JSON mode via the official openai Python SDK."""

    provider_name = "openai"

    def __init__(self, api_key: str, model: str) -> None:
        from openai import OpenAI

        self.model_name = model
        self._client = OpenAI(api_key=api_key)

    def generate_json(
        self,
        *,
        task_name: str,
        system_prompt: str,
        user_prompt: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        response = self._client.chat.completions.create(
            model=self.model_name,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": f"{user_prompt}\n\nContext JSON:\n{json.dumps(context, default=str)}",
                },
            ],
        )
        raw_text = (response.choices[0].message.content or "{}").strip()
        return json.loads(raw_text)


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Resolve the active LLM provider based on MOCK_LLM and LLM_PROVIDER settings."""
    cfg = settings or get_settings()
    if cfg.mock_llm or cfg.llm_provider == "mock":
        return MockLLMProvider()
    if cfg.llm_provider == "anthropic":
        if not cfg.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required when MOCK_LLM=false and LLM_PROVIDER=anthropic.")
        return AnthropicProvider(api_key=cfg.anthropic_api_key, model=cfg.anthropic_model)
    if cfg.llm_provider == "openai":
        if not cfg.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when MOCK_LLM=false and LLM_PROVIDER=openai.")
        return OpenAIProvider(api_key=cfg.openai_api_key, model=cfg.openai_model)
    raise ValueError(f"Unsupported LLM_PROVIDER: {cfg.llm_provider}")
