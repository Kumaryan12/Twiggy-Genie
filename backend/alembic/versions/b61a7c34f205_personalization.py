"""Store opt-in for purchase-history personalization."""

import sqlalchemy as sa
from alembic import op

revision = "b61a7c34f205"
down_revision = "a86b12cd70ef"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user_profiles",
        sa.Column(
            "personalization_enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade():
    op.drop_column("user_profiles", "personalization_enabled")
