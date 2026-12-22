"""Read-only checks for the migrated and seeded service."""

from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import db


@lru_cache(maxsize=1)
def expected_revision():
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_current_head()


def ready(request: Request):
    if db.engine is not None and getattr(request.app.state, "mcp", None) is not None:
        try:
            with db.engine.begin() as connection:
                connection.execute(text("SET LOCAL statement_timeout='2s'"))
                revision = (
                    connection.execute(text("SELECT version_num FROM alembic_version"))
                    .scalars()
                    .all()
                )
                counts = connection.execute(
                    text("""
                    SELECT (SELECT count(*) FROM restaurants),
                           (SELECT count(*) FROM dishes),
                           (SELECT count(*) FROM allergens),
                           (SELECT count(*) FROM dish_allergens)
                """)
                ).one()
                if revision == [expected_revision()] and tuple(counts) == (
                    120,
                    3000,
                    7,
                    3133,
                ):
                    return JSONResponse(
                        {"status": "ready"}, headers={"Cache-Control": "no-store"}
                    )
        except SQLAlchemyError:
            pass
    return JSONResponse(
        {"status": "unready"}, status_code=503, headers={"Cache-Control": "no-store"}
    )
