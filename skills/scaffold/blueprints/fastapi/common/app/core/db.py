"""Database engine and session handling (SQLModel on top of SQLAlchemy)."""

from collections.abc import Iterator

from sqlalchemy import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import get_settings


def build_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            # One shared connection, otherwise every connection gets its own empty database.
            return create_engine(database_url, connect_args=connect_args, poolclass=StaticPool)
        return create_engine(database_url, connect_args=connect_args)
    return create_engine(database_url, pool_pre_ping=True)


engine = build_engine(get_settings().database_url)


def create_db_and_tables(target: Engine | None = None) -> None:
    """Create tables for every imported SQLModel model.

    Fine for a new project; switch to Alembic migrations once the schema needs to evolve with real data.
    """
    SQLModel.metadata.create_all(target or engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with Session(engine) as session:
        yield session
