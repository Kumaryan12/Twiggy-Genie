from alembic import context
from app.models import Base


def migrate(connection):
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    from app.db import engine

    if engine is None:
        raise RuntimeError("Configure DATABASE_URL")
    with engine.connect() as connection:
        migrate(connection)
