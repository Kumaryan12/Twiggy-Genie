"""Initialize the Render database before starting the existing single API worker."""

import json
import os
import re
import sys
from pathlib import Path


def main():
    host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
    port = os.environ.get("PORT", "10000")
    if (
        os.environ.get("ENVIRONMENT") != "production"
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.onrender\.com", host)
        or not port.isascii()
        or not port.isdecimal()
    ):
        raise SystemExit(
            "Render startup requires production mode and a Render hostname and port"
        )
    os.environ["PORT"] = port
    os.environ.setdefault("MCP_ALLOWED_HOSTS", json.dumps([f"127.0.0.1:{port}", host]))
    os.environ.setdefault("MCP_ALLOWED_ORIGINS", "[]")
    os.environ.setdefault("CORS_ORIGINS", "[]")

    try:
        initialize()
    except Exception as error:  # noqa: BLE001 - startup errors can include secrets
        raise SystemExit(
            f"Render database initialization failed ({type(error).__name__})"
        ) from None
    os.execv(sys.executable, [sys.executable, "-m", "app.serve"])


def initialize():
    from alembic import command
    from alembic.config import Config
    from app.db import engine
    from app.readiness import CATALOGUE_COUNTS, catalogue_counts, expected_revision
    from sqlalchemy import text

    from scripts.bootstrap_catalogue import bootstrap

    config = Config(str(Path(__file__).with_name("alembic.ini")))
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL lock_timeout = '60s'"))
        connection.execute(text("SELECT pg_advisory_xact_lock(73413798548679301)"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        counts = catalogue_counts(connection)
        if counts != CATALOGUE_COUNTS:
            bootstrap(connection)
            counts = catalogue_counts(connection)
        if counts != CATALOGUE_COUNTS:
            raise RuntimeError("Catalogue counts do not match the official archive")
        postgres = connection.execute(text("SHOW server_version")).scalar_one()
    print(
        json.dumps(
            {
                "event": "render_database_ready",
                "postgres_version": postgres,
                "alembic_revision": expected_revision(),
                "restaurants": counts[0],
                "dishes": counts[1],
                "allergens": counts[2],
                "dish_allergens": counts[3],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
