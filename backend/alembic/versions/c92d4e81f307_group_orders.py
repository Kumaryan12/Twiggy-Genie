"""Add minimal shared group ordering tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c92d4e81f307"
down_revision = "b61a7c34f205"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "group_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("host_id", sa.Uuid(), nullable=False),
        sa.Column("restaurant_id", sa.String(), nullable=True),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="open", nullable=False),
        sa.Column("version", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("invite_token_digest", sa.String(), nullable=True),
        sa.Column("invite_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("invite_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_cart_id", sa.Uuid(), nullable=True),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("invite_revoked_at IS NULL OR invite_token_digest IS NULL"),
        sa.CheckConstraint(
            "invite_token_digest IS NULL OR length(invite_token_digest)=64"
        ),
        sa.CheckConstraint("status <> 'ordered' OR order_id IS NOT NULL"),
        sa.CheckConstraint("status IN ('open','locked','ordered','cancelled')"),
        sa.CheckConstraint("version >= 0"),
        sa.ForeignKeyConstraint(
            ["finalized_cart_id"], ["carts.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["host_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("finalized_cart_id"),
        sa.UniqueConstraint("invite_token_digest"),
        sa.UniqueConstraint("order_id"),
    )
    op.create_index(
        op.f("ix_group_orders_host_id"), "group_orders", ["host_id"], unique=False
    )

    op.create_table(
        "group_participants",
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("display_name", sa.String(), nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("length(trim(display_name)) BETWEEN 1 AND 80"),
        sa.CheckConstraint("role IN ('host','member')"),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "user_id"),
    )
    op.create_index(
        op.f("ix_group_participants_user_id"),
        "group_participants",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "uq_group_host",
        "group_participants",
        ["group_id"],
        unique=True,
        postgresql_where=sa.text("role = 'host'"),
    )

    op.create_table(
        "group_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("dish_id", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("shared", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 20"),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["group_id", "owner_id"],
            ["group_participants.group_id", "group_participants.user_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "owner_id", "dish_id", "shared"),
    )
    op.create_index(
        op.f("ix_group_items_dish_id"), "group_items", ["dish_id"], unique=False
    )
    op.create_index(
        op.f("ix_group_items_group_id"), "group_items", ["group_id"], unique=False
    )
    op.create_index(
        op.f("ix_group_items_owner_id"), "group_items", ["owner_id"], unique=False
    )

    op.create_table(
        "group_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("host_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="pending", nullable=False),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("protected", sa.LargeBinary(), nullable=True),
        sa.Column("execution_key", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("(protected IS NOT NULL) = (status='pending')"),
        sa.CheckConstraint("(status='completed')=(result IS NOT NULL)"),
        sa.CheckConstraint("kind IN ('purchase','additional')"),
        sa.CheckConstraint(
            "status IN ('pending','completed','expired','rejected','failed','invalidated')"
        ),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["host_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("execution_key"),
    )
    op.create_index(
        op.f("ix_group_approvals_group_id"),
        "group_approvals",
        ["group_id"],
        unique=False,
    )
    op.create_index(
        "uq_group_pending_approval",
        "group_approvals",
        ["group_id"],
        unique=True,
        postgresql_where=sa.text("status='pending'"),
    )


def downgrade():
    op.drop_index("uq_group_pending_approval", table_name="group_approvals")
    op.drop_index(op.f("ix_group_approvals_group_id"), table_name="group_approvals")
    op.drop_table("group_approvals")
    op.drop_index(op.f("ix_group_items_owner_id"), table_name="group_items")
    op.drop_index(op.f("ix_group_items_group_id"), table_name="group_items")
    op.drop_index(op.f("ix_group_items_dish_id"), table_name="group_items")
    op.drop_table("group_items")
    op.drop_index("uq_group_host", table_name="group_participants")
    op.drop_index(
        op.f("ix_group_participants_user_id"), table_name="group_participants"
    )
    op.drop_table("group_participants")
    op.drop_index(op.f("ix_group_orders_host_id"), table_name="group_orders")
    op.drop_table("group_orders")
