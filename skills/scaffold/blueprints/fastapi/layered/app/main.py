"""Application entry point. Run with: uv run fastapi dev app/main.py"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes.health import router as health_router
from app.api.routes.tasks import router as tasks_router
from app.core.config import get_settings
from app.core.cors import add_cors
from app.core.db import create_db_and_tables
from app.core.errors import register_error_handlers


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    create_db_and_tables()
    yield


def create_app(*, init_db: bool = True) -> FastAPI:
    """Build the app. Tests pass init_db=False so they never touch the configured database."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan if init_db else None,
    )
    register_error_handlers(app)
    add_cors(app, settings.cors_origins)
    # One router per resource in app/api/routes. Register new routers here.
    app.include_router(health_router, prefix="/api")
    app.include_router(tasks_router, prefix="/api")
    return app


app = create_app()
