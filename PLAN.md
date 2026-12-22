# PLAN: agency-os-ai

## Goal
Build a production-grade, portfolio-ready AI-Native Operating System and Agent Suite for eCommerce and marketing agencies, connecting CRM, project management, time tracking, and eCommerce KPIs into a unified API with margin-protection and client-reporting agents.

## Phases
1. **Scaffold, data models, and metrics engine**: `pyproject.toml` (uv), SQLAlchemy 2.0 ORM, Pydantic v2 schemas, real-time margin / burn rate / utilization / over-servicing risk service, and unit tests.
2. **Webhook ingestion and REST API**: Normalized HubSpot, ClickUp, and Shopify/Klaviyo webhook endpoints with idempotency keys and exponential backoff retry simulation, plus client/metrics REST endpoints and integration tests.
3. **LLM provider abstraction and AI agents**: Clean provider layer (`MockLLMProvider`, `AnthropicProvider`, `OpenAIProvider`), Margin Guardian Agent (Slack alert + founder scope-reset email), Weekly Client Digest Agent (Markdown/JSON executive report), and agent tests.
4. **Demo seed, 1-file HTML dashboard, Docker, and CI**: Realistic 4-client synthetic dataset, zero-build dashboard served at `/`, `Dockerfile`, `docker-compose.yml`, and `.github/workflows/ci.yml`.
5. **Executive documentation and portfolio registration**: `README.md` (portfolio standards + Mermaid + ROI), `docs/FOUNDER_PLAYBOOK.md`, and updates to `PORTFOLIO.md` and `portfolio.json`.
