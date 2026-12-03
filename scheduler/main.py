"""FastAPI app. Run with: uvicorn scheduler.main:app --port 8010 --workers 1"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from scheduler.api import auth, health
from scheduler.config import get_settings
from scheduler.migrate import run_migrations

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    applied = await run_migrations()
    if applied:
        log.info("migrations applied: %s", ", ".join(applied))
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        lifespan=lifespan,
        # API docs only in DEBUG: this service is private to the team.
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
    )
    app.include_router(health.router)
    app.include_router(auth.router, prefix=settings.API_PREFIX)
    return app


app = create_app()
