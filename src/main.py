from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from src.api.agents import router as agents_router
from src.api.clients import router as clients_router
from src.api.webhooks import router as webhooks_router
from src.core.config import get_settings
from src.core.database import init_db

DASHBOARD_PATH = Path(__file__).parent / "static" / "dashboard.html"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Agency OS AI",
        version=settings.app_version,
        description=(
            "AI-Native Operating System and Agent Suite for eCommerce & Marketing Agencies. "
            "Unifies HubSpot, ClickUp, Time Tracking, and Shopify/Klaviyo data to protect "
            "margins and automate client reporting."
        ),
        lifespan=lifespan,
    )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> HTMLResponse:
        return HTMLResponse(content=DASHBOARD_PATH.read_text(encoding="utf-8"))

    @app.get("/health", tags=["System"])
    def healthcheck() -> dict[str, str | bool]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "mock_llm": settings.mock_llm,
        }

    app.include_router(clients_router)
    app.include_router(webhooks_router)
    app.include_router(agents_router)
    return app


app = create_app()
