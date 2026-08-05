from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from agentcv.api.routes import dashboard, jobs, webhooks
from agentcv.config.logging import setup_logging
from agentcv.config.settings import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings.log_level)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    try:
        from agentcv.adapters.persistence.database import init_db

        await init_db(settings)
    except Exception:  # noqa: BLE001
        pass
    yield


app = FastAPI(
    title="AgentCV — AI Job Application Agent",
    version="2.0.0",
    lifespan=lifespan,
)
app.include_router(jobs.router)
app.include_router(webhooks.router)
app.include_router(dashboard.router)


def run() -> None:
    import uvicorn

    uvicorn.run("agentcv.api.main:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    run()
