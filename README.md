# agency-os-ai

An AI-native operating system and agent suite that helps eCommerce and marketing agencies protect retainer margins, track team capacity and automate weekly client reporting.

## Read this first

I built this project with AI assistance, mainly Claude and Gemini. Did I read every line of code? Between you and me: you got me, I skimmed some of it. What I did read, every time, was each function, closely enough to know what it does and what it should do. Then I reviewed the change and ran it.

If you are hiring, this is the way of working you should be looking for. Your team will not write code from memory, recall every piece of syntax or search Stack Overflow for snippets to adapt to the project. It will work with an AI assistant and its harness every day. What matters is knowing what to ask for, catching what is wrong and owning the result.

This is how I worked here:

* I made the decisions: architecture, data model, trade-offs and what to test.
* AI assisted me in writing code, tests and documentation faster.
* I reviewed every change, ran the tests and checked the results against what I expected.

I worked in an AI-assisted software development lifecycle, or AI-SDLC: AI takes part in every step, from planning to code, tests and documentation, and a person steers and owns each decision. That is how good teams work today, or at least in December 2026, when I built this repo; this field changes fast. They work hand in hand with AI, without leaving everything to it and without refusing to use it out of habit.

> Showcase project: built with 100% synthetic eCommerce agency data. No client code, names or secrets.

![Agency OS AI Operational Dashboard](docs/dashboard.png)

## Why

eCommerce and marketing agencies lose margin silently between disconnected tools: retainers live in HubSpot, tasks and time logs live in ClickUp, and revenue results live in Shopify and Klaviyo. By the time a founder notices a client burned 90% of contracted hours by day 15, the profit for that month is already gone.

I built `agency-os-ai` to unify those layers into a single operational API and run two structured AI agents on top:

* **Margin Guardian Agent**: scans active retainers, detects over-servicing and out-of-scope creep, calculates exact dollar and hour impact, and drafts a Slack alert plus a plain-English scope-reset email for the founder.
* **Weekly Client Digest Agent**: combines completed ClickUp tasks with Shopify and Klaviyo KPIs into an executive-ready weekly report in Markdown and Slack format.

## Architecture

```mermaid
flowchart LR
    HS["HubSpot Deals"] -->|Webhook| API["FastAPI Operational Hub"]
    CU["ClickUp Tasks & Time"] -->|Webhook| API
    SK["Shopify & Klaviyo KPIs"] -->|Webhook| API
    N8N["n8n / Make / Zapier"] -->|Idempotent REST + Retry| API

    API --> DB["SQLAlchemy 2.0 (SQLite / Postgres)"]
    DB --> METRICS["Metrics Engine: Margin %, Burn Rate, Utilization, Risk"]
    METRICS --> MG["Margin Guardian Agent"]
    METRICS --> WD["Weekly Client Digest Agent"]

    LLM["LLM Provider: Mock / Anthropic / OpenAI"] --> MG
    LLM --> WD

    MG --> SLACK["Slack Alerts + Founder Scope-Reset Draft"]
    WD --> REPORT["Executive Markdown + Slack Client Digest"]
    API --> UI["1-File Dashboard at / & Swagger at /docs"]
```

## Run it

### Option 1: local with uv

```bash
git clone https://github.com/rubenoliveros/agency-os-ai.git && cd agency-os-ai
uv sync --all-extras --dev
uv run python scripts/seed_demo.py
uv run uvicorn src.main:app --reload
```

Open `http://127.0.0.1:8000/` for the operational dashboard, or `http://127.0.0.1:8000/docs` for interactive Swagger API docs. By default `MOCK_LLM=true`, so the full flow runs locally with zero API keys.

### Option 2: one-command Docker startup

```bash
docker compose up --build
```

### Run tests and linter

```bash
uv run ruff check src tests scripts
uv run pytest -q
```

## Illustrative Agency ROI

This table models the operational pattern this system is designed to automate for a 15-client eCommerce agency; it is a sizing model rather than measured output from the synthetic demo.

| Workflow | Manual cadence | Automated with agency-os-ai | Estimated hours returned per week |
|---|---|---|---|
| Weekly client reporting across 15 accounts | 45 min per client across ClickUp, Shopify and Klaviyo | Scheduled n8n trigger to `POST /api/v1/agents/weekly-digest/{id}` | ~10.0 hrs/week |
| Mid-month retainer burn and margin audit | 3 hrs per week reconciling spreadsheets and time logs | Daily `POST /api/v1/agents/margin-guardian/run` + Slack alert | ~2.5 hrs/week |
| Scope-creep escalation drafting | 30 min per at-risk account for AM and founder | Pre-drafted founder scope-reset email with exact hours and dollars | ~1.5 hrs/week |
| **Total** | | | **~14.0 hrs/week returned** |

## Sample API and Agent Outputs

### Margin Guardian Agent response

`POST /api/v1/agents/margin-guardian/run?reference_date=2026-12-15`

```json
{
  "provider": "mock",
  "model": "mock-agency-os-v1",
  "scanned_clients": 4,
  "alerts_triggered": 2,
  "reports": [
    {
      "client_id": 2,
      "client_name": "Lumen Skincare",
      "risk_level": "HIGH",
      "client_margin_pct": 60.38,
      "target_margin_pct": 55.0,
      "retainer_burn_rate_pct": 92.0,
      "impact_dollars": 3244.8,
      "impact_hours": 45.07,
      "slack_alert": {
        "channel": "#agency-margin-alerts",
        "severity": "CRITICAL",
        "headline": "[CRITICAL] Margin Risk on Lumen Skincare: 92.0% retainer burned by day 15"
      }
    }
  ]
}
```

### Weekly Client Digest output

`POST /api/v1/agents/weekly-digest/4`

```markdown
# Weekly Client Digest: Aurora Outdoor Gear
**Period:** 2026-12-09 to 2026-12-15

## Executive Summary
Aurora Outdoor Gear generated $148,000 in Shopify revenue across 1,120 orders (ROAS 5.40x), with Klaviyo attributing $51,800 (35.0% of revenue). The team completed 3 deliverable(s) this week.
```

## Key Design Decisions

* **Deterministic metrics first, LLM second**: all margin, burn rate, utilization and overage dollar math runs in pure Python inside `src/services/metrics.py` before any prompt is sent; the LLM formats and communicates verified numbers rather than doing arithmetic.
* **Provider abstraction with `MOCK_LLM=true`**: switching between `MockLLMProvider`, `AnthropicProvider` and `OpenAIProvider` is a single environment variable change, keeping CI deterministic and letting reviewers test the whole stack without API keys.
* **Idempotent webhooks with exponential backoff**: every HubSpot, ClickUp and Shopify/Klaviyo webhook records an `idempotency_key` in `webhook_events` so retries from n8n, Make or Zapier never double-log hours or duplicate deals.
* **Built-in LLM observability**: every agent call logs prompt tokens, completion tokens, estimated USD cost, latency and status in `agent_runs`, summarized via `GET /api/v1/agents/telemetry` with `p95` latency and per-agent breakdowns.
* **Zero-build operational UI**: a single static HTML dashboard served at `/` makes the 4-client demo, LLM telemetry and both agents immediately inspectable without adding a frontend build pipeline.

## Non-Technical Guide

See [docs/FOUNDER_PLAYBOOK.md](docs/FOUNDER_PLAYBOOK.md) for a plain-English guide explaining how founders and account managers act on Margin Guardian alerts and extend workflows in n8n and Slack without engineering help.

## License

MIT
