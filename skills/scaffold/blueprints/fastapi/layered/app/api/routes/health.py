from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlmodel import Session

from app.core.config import get_settings
from app.core.db import get_session

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: Literal["ok", "error"]


@router.get("/health")
def health(session: Annotated[Session, Depends(get_session)]) -> HealthResponse:
    try:
        session.connection().execute(text("SELECT 1"))
        database: Literal["ok", "error"] = "ok"
    except Exception:
        database = "error"
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        version=get_settings().app_version,
        database=database,
    )
