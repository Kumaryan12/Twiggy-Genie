import secrets
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from app.db import db_url, session, settings
from app.main import app
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from scripts.seed_database import seed


@pytest.fixture(scope="session")
def database():
    url = db_url(settings.test_database_url)
    if (
        url.database != "twiggy_test"
        or url.host not in ("127.0.0.1", "localhost")
        or url.query
    ):
        pytest.fail("Use a dedicated local twiggy_test database")
    schema = "test_" + uuid4().hex
    engine = create_engine(
        url,
        pool_size=8,
        max_overflow=24,
        pool_timeout=10,
        connect_args={
            "options": f"-csearch_path={schema} -cstatement_timeout=15000 -clock_timeout=8000"
        },
        hide_parameters=True,
    )
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("select current_schema()")) == schema
            conn.commit()
            cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "115318c1affc")
            assert "orders" not in inspect(conn).get_table_names()
            conn.commit()
            command.upgrade(cfg, "head")
            command.downgrade(cfg, "d74e1f9027b1")
            assert not any(
                t.startswith("genie_") for t in inspect(conn).get_table_names()
            )
            assert "order_events" in inspect(conn).get_table_names()
            conn.commit()
            command.upgrade(cfg, "head")
            assert "genie_approvals" in inspect(conn).get_table_names()
            conn.commit()
            command.downgrade(cfg, "115318c1affc")
            assert "carts" in inspect(conn).get_table_names()
            assert "order_confirmations" not in inspect(conn).get_table_names()
            conn.commit()
            command.upgrade(cfg, "head")
            command.downgrade(cfg, "eeb95717f9ad")
            assert "carts" not in inspect(conn).get_table_names()
            assert "users" in inspect(conn).get_table_names()
            conn.commit()
            command.upgrade(cfg, "head")
            command.downgrade(cfg, "base")
            assert set(inspect(conn).get_table_names()) == {"alembic_version"}
            conn.commit()
            command.upgrade(cfg, "head")
            command.check(cfg)
        yield engine
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture(scope="session")
def seeded(database):
    first = seed(database)
    assert seed(database) == first
    return database


@pytest.fixture
def client(seeded, monkeypatch):
    monkeypatch.setattr("app.db.engine", seeded)
    monkeypatch.setattr(settings, "order_simulator_enabled", False)
    monkeypatch.setattr(settings, "jwt_secret", SecretStr(secrets.token_hex(40)))

    def override():
        with Session(seeded, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[session] = override
    try:
        with TestClient(app, client=(str(uuid4()), 50000)) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
