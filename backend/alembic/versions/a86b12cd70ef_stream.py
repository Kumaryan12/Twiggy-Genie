"""Bounded per-turn stream journal, including legacy completed turns."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "a86b12cd70ef"
down_revision = "f08c4a19de31"
branch_labels = depends_on = None


def upgrade():
    op.add_column(
        "genie_turns", sa.Column("events", JSONB, nullable=False, server_default="[]")
    )
    op.create_check_constraint(
        "bounded_events",
        "genie_turns",
        "jsonb_typeof(events)='array' AND jsonb_array_length(events)<=128 AND octet_length(events::text)<=65536",
    )


def downgrade():
    op.drop_constraint("bounded_events", "genie_turns")
    op.drop_column("genie_turns", "events")
