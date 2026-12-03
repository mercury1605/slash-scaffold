"""Shared fixtures: every test gets a fresh in-memory database and a TestClient wired to it."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.db import build_engine, create_db_and_tables, get_session
from app.main import create_app


@pytest.fixture
def session() -> Iterator[Session]:
    engine = build_engine("sqlite://")
    create_db_and_tables(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    app = create_app(init_db=False)
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield client
