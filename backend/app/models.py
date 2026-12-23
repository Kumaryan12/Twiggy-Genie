from datetime import datetime, time
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import CheckConstraint as Check
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped
from sqlalchemy.orm import mapped_column as column


class Base(DeclarativeBase):
    pass


class Timestamps:
    created_at: Mapped[datetime] = column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(Timestamps, Base):
    __tablename__ = "users"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    email: Mapped[str] = column(unique=True)
    password_hash: Mapped[str | None]
    account_type: Mapped[str]
    active: Mapped[bool] = column(server_default=text("true"))
    __table_args__ = (
        Check("email=lower(trim(email)) AND length(email)>0"),
        Check(
            "(account_type='regular' AND password_hash IS NOT NULL AND password_hash LIKE '$argon2id$%') OR (account_type='evaluation' AND password_hash IS NULL)"
        ),
    )


class Profile(Timestamps, Base):
    __tablename__ = "user_profiles"
    user_id: Mapped[UUID] = column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    full_name: Mapped[str | None]
    diet: Mapped[str]
    budget_paise: Mapped[int]
    personalization_enabled: Mapped[bool] = column(server_default=text("false"))
    city: Mapped[str]
    address: Mapped[str | None]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    __table_args__ = (
        Check("diet IN ('veg','nonveg','jain','eggetarian')"),
        Check("budget_paise>0"),
        Check(
            "(latitude IS NULL)=(longitude IS NULL) AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180"
        ),
    )


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = column(primary_key=True)
    name: Mapped[str]
    description: Mapped[str]
    city: Mapped[str] = column(index=True)
    cuisine: Mapped[str] = column(index=True)
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    opening_time: Mapped[time]
    closing_time: Mapped[time]
    is_open: Mapped[bool]
    price_band: Mapped[int]
    __table_args__ = (
        Check("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
        Check("rating BETWEEN 0 AND 5"),
        Check("price_band BETWEEN 1 AND 4"),
    )


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = column(primary_key=True)
    restaurant_id: Mapped[str] = column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str]
    description: Mapped[str | None]
    price_paise: Mapped[int]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]
    allergens_known: Mapped[bool]
    __table_args__ = (
        Check("price_paise>0"),
        Check("prep_minutes>0"),
        Check("veg_type IN ('veg','egg','nonveg')"),
        Check("spice_level BETWEEN 0 AND 5"),
        Check("rating BETWEEN 0 AND 5"),
    )


class Allergen(Base):
    __tablename__ = "allergens"
    name: Mapped[str] = column(primary_key=True)


class UserAllergen(Base):
    __tablename__ = "user_allergens"
    user_id: Mapped[UUID] = column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    allergen: Mapped[str] = column(
        ForeignKey("allergens.name", ondelete="RESTRICT"), primary_key=True
    )


class DishAllergen(Base):
    __tablename__ = "dish_allergens"
    dish_id: Mapped[str] = column(
        ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True
    )
    allergen: Mapped[str] = column(
        ForeignKey("allergens.name", ondelete="RESTRICT"), primary_key=True, index=True
    )


class Cart(Timestamps, Base):
    __tablename__ = "carts"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = column(ForeignKey("users.id", ondelete="CASCADE"))
    restaurant_id: Mapped[str | None] = column(
        ForeignKey("restaurants.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = column(server_default="active")
    version: Mapped[int] = column(BigInteger, server_default="0")
    __table_args__ = (
        Check("status IN ('active','converted')"),
        Check("version >= 0"),
        Index(
            "uq_active_cart_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )


class CartItem(Timestamps, Base):
    __tablename__ = "cart_items"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    cart_id: Mapped[UUID] = column(ForeignKey("carts.id", ondelete="CASCADE"))
    dish_id: Mapped[str] = column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), index=True
    )
    quantity: Mapped[int]
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id"),
        Check("quantity BETWEEN 1 AND 20"),
    )


class CartConstraints(Base):
    __tablename__ = "cart_constraints"
    cart_id: Mapped[UUID] = column(
        ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True
    )
    max_total_paise: Mapped[int | None]
    diet: Mapped[str | None]
    max_eta: Mapped[int | None]
    min_spice: Mapped[int | None]
    max_spice: Mapped[int | None]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    location_city: Mapped[str | None]
    __table_args__ = (
        Check("max_total_paise>0"),
        Check("max_eta>0"),
        Check("diet IN ('veg','nonveg','jain','eggetarian')"),
        Check(
            "min_spice BETWEEN 0 AND 5 AND max_spice BETWEEN 0 AND 5 AND min_spice<=max_spice"
        ),
        Check(
            "(latitude IS NULL)=(longitude IS NULL) AND (latitude IS NULL)=(location_city IS NULL) AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180"
        ),
    )


class CartAllergen(Base):
    __tablename__ = "cart_allergens"
    cart_id: Mapped[UUID] = column(
        ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True
    )
    allergen: Mapped[str] = column(
        ForeignKey("allergens.name", ondelete="RESTRICT"), primary_key=True
    )


class CartRetry(Base):
    __tablename__ = "cart_retries"
    user_id: Mapped[UUID] = column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    operation: Mapped[str] = column(primary_key=True)
    key_digest: Mapped[str] = column(primary_key=True)
    payload_digest: Mapped[str]
    response: Mapped[dict] = column(JSONB)
    created_at: Mapped[datetime] = column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    __table_args__ = (Index("ix_cart_retry_retention", "user_id", "created_at"),)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = column(ForeignKey("users.id"), index=True)
    cart_id: Mapped[UUID] = column(ForeignKey("carts.id"), unique=True)
    restaurant_id: Mapped[str] = column(ForeignKey("restaurants.id"))
    status: Mapped[str] = column(server_default="PLACED")
    subtotal_paise: Mapped[int] = column(BigInteger)
    delivery_paise: Mapped[int] = column(BigInteger)
    fees_paise: Mapped[int] = column(BigInteger)
    total_paise: Mapped[int] = column(BigInteger)
    snapshot: Mapped[dict] = column(JSONB)
    created_at: Mapped[datetime] = column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_orders_history", "user_id", "created_at", "id"),
        Check("status='PLACED'"),
        Check(
            "subtotal_paise>0 AND delivery_paise>=0 AND fees_paise>=0 AND total_paise=subtotal_paise+delivery_paise+fees_paise"
        ),
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    order_id: Mapped[UUID] = column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[str] = column(ForeignKey("dishes.id"), primary_key=True)
    name: Mapped[str]
    quantity: Mapped[int]
    unit_price_paise: Mapped[int]
    subtotal_paise: Mapped[int] = column(BigInteger)
    metadata_snapshot: Mapped[dict] = column(JSONB)
    __table_args__ = (
        Check(
            "quantity BETWEEN 1 AND 20 AND unit_price_paise>0 AND subtotal_paise=quantity::bigint*unit_price_paise"
        ),
    )


class Confirmation(Base):
    __tablename__ = "order_confirmations"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    token_digest: Mapped[str] = column(unique=True)
    user_id: Mapped[UUID] = column(ForeignKey("users.id"))
    cart_id: Mapped[UUID] = column(ForeignKey("carts.id"), index=True)
    cart_version: Mapped[int] = column(BigInteger)
    snapshot: Mapped[dict] = column(JSONB)
    snapshot_digest: Mapped[str]
    parent_id: Mapped[UUID | None] = column(
        ForeignKey("order_confirmations.id"), unique=True
    )
    order_id: Mapped[UUID | None] = column(ForeignKey("orders.id"), unique=True)
    key_digest: Mapped[str | None]
    created_at: Mapped[datetime] = column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = column(DateTime(timezone=True))
    __table_args__ = (
        Check(
            "cart_version>=0 AND expires_at>created_at AND length(token_digest)=64 AND length(snapshot_digest)=64"
        ),
        Check(
            "consumed_at IS NULL OR (invalidated_at IS NULL AND consumed_at>=created_at AND consumed_at<expires_at)"
        ),
        Check("order_id IS NULL OR consumed_at IS NOT NULL"),
        Check(
            "parent_id IS NULL OR (parent_id<>id AND (consumed_at IS NULL OR order_id IS NOT NULL))"
        ),
        Check(
            "key_digest IS NULL OR (consumed_at IS NOT NULL AND length(key_digest)=64)"
        ),
        UniqueConstraint("user_id", "key_digest"),
        Index(
            "uq_checkout_live",
            "user_id",
            unique=True,
            postgresql_where=text("consumed_at IS NULL AND invalidated_at IS NULL"),
        ),
    )


class Fulfilment(Base):
    __tablename__ = "order_fulfilments"
    order_id: Mapped[UUID] = column(ForeignKey("orders.id"), primary_key=True)
    status: Mapped[str]
    version: Mapped[int]
    speed: Mapped[int]
    accepted_at: Mapped[datetime] = column(DateTime(timezone=True))
    preparing_at: Mapped[datetime] = column(DateTime(timezone=True))
    dispatch_at: Mapped[datetime] = column(DateTime(timezone=True))
    completion_at: Mapped[datetime] = column(DateTime(timezone=True))
    next_at: Mapped[datetime | None] = column(DateTime(timezone=True))
    changed_at: Mapped[datetime] = column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = column(DateTime(timezone=True))
    reason: Mapped[str | None]
    created_at: Mapped[datetime] = column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = column(DateTime(timezone=True))
    __table_args__ = (
        Check(
            "status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')"
        ),
        Check("speed BETWEEN 1 AND 3600 AND version BETWEEN 1 AND 5"),
        Check(
            "created_at<=accepted_at AND accepted_at<=preparing_at AND preparing_at<=dispatch_at AND dispatch_at<=completion_at"
        ),
        Check("(next_at IS NULL)=(status IN ('DELIVERED','CANCELLED'))"),
        Check(
            "(cancelled_at IS NOT NULL)=(status='CANCELLED') AND (reason IS NULL OR (status='CANCELLED' AND length(trim(reason)) BETWEEN 1 AND 240))"
        ),
        Index(
            "ix_due_fulfilments",
            "next_at",
            "order_id",
            postgresql_where=text("next_at IS NOT NULL"),
        ),
    )


class OrderEvent(Base):
    __tablename__ = "order_events"
    id: Mapped[UUID] = column(primary_key=True, server_default=func.gen_random_uuid())
    order_id: Mapped[UUID] = column(ForeignKey("order_fulfilments.order_id"))
    sequence: Mapped[int]
    previous_status: Mapped[str | None]
    status: Mapped[str]
    event_type: Mapped[str]
    source: Mapped[str]
    effective_at: Mapped[datetime] = column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = column(DateTime(timezone=True))
    reason: Mapped[str | None]
    __table_args__ = (
        UniqueConstraint("order_id", "sequence"),
        UniqueConstraint("order_id", "status"),
        Check("sequence BETWEEN 1 AND 5 AND (sequence=1)=(previous_status IS NULL)"),
        Check("effective_at<=recorded_at"),
    )


class Conversation(Timestamps, Base):
    __tablename__ = "genie_conversations"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = column(default=0)
    context: Mapped[dict] = column(JSONB, default=dict)
    lease: Mapped[UUID | None]
    until: Mapped[datetime | None] = column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("id", "owner"),
        Check("version>=0 AND (lease IS NULL)=(until IS NULL)"),
    )


class Turn(Timestamps, Base):
    """One client message and its bounded public reply form a single ordered pair."""

    __tablename__ = "genie_turns"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = column(
        ForeignKey("genie_conversations.id", ondelete="CASCADE")
    )
    sequence: Mapped[int]
    client_message_id: Mapped[str]
    message: Mapped[str]
    events: Mapped[list] = column(JSONB, server_default="[]")
    response: Mapped[dict | None] = column(JSONB)
    __table_args__ = (
        Check(
            "jsonb_typeof(events)='array' AND jsonb_array_length(events)<=128 AND octet_length(events::text)<=65536",
            name="bounded_events",
        ),
        UniqueConstraint("conversation_id", "sequence"),
        UniqueConstraint("conversation_id", "client_message_id"),
        Check("length(message) BETWEEN 1 AND 2000 AND sequence>0"),
    )


class Approval(Timestamps, Base):
    __tablename__ = "genie_approvals"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID]
    owner: Mapped[UUID]
    kind: Mapped[str]
    status: Mapped[str] = column(default="pending")
    summary: Mapped[dict] = column(JSONB)
    protected: Mapped[bytes | None]
    execution_key: Mapped[UUID] = column(default=uuid4, unique=True)
    expires: Mapped[datetime] = column(DateTime(timezone=True))
    result: Mapped[dict | None] = column(JSONB)
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "owner"],
            ["genie_conversations.id", "genie_conversations.owner"],
            ondelete="CASCADE",
        ),
        Index(
            "uq_genie_pending",
            "conversation_id",
            unique=True,
            postgresql_where=text("status='pending'"),
        ),
        Check("kind IN ('purchase','additional','preference','clear','cancel')"),
        Check(
            "status IN ('pending','executing','uncertain','completed','expired','rejected','failed','invalidated')"
        ),
        Check(
            "(protected IS NOT NULL) = (kind IN ('purchase','additional') AND status IN ('pending','executing','uncertain'))"
        ),
        Check("(status='completed')=(result IS NOT NULL)"),
    )


class GroupOrder(Timestamps, Base):
    __tablename__ = "group_orders"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    host_id: Mapped[UUID] = column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    restaurant_id: Mapped[str | None] = column(
        ForeignKey("restaurants.id", ondelete="RESTRICT")
    )
    city: Mapped[str]
    status: Mapped[str] = column(server_default="open")
    version: Mapped[int] = column(BigInteger, server_default="0")
    invite_token_digest: Mapped[str | None] = column(unique=True)
    invite_expires_at: Mapped[datetime] = column(DateTime(timezone=True))
    invite_revoked_at: Mapped[datetime | None] = column(DateTime(timezone=True))
    finalized_cart_id: Mapped[UUID | None] = column(
        ForeignKey("carts.id", ondelete="SET NULL"), unique=True
    )
    order_id: Mapped[UUID | None] = column(
        ForeignKey("orders.id", ondelete="RESTRICT"), unique=True
    )
    __table_args__ = (
        Check("status IN ('open','locked','ordered','cancelled')"),
        Check("version >= 0"),
        Check("invite_token_digest IS NULL OR length(invite_token_digest)=64"),
        Check("invite_revoked_at IS NULL OR invite_token_digest IS NULL"),
        Check("status <> 'ordered' OR order_id IS NOT NULL"),
    )


class GroupParticipant(Base):
    __tablename__ = "group_participants"
    group_id: Mapped[UUID] = column(
        ForeignKey("group_orders.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str]
    display_name: Mapped[str]
    joined_at: Mapped[datetime] = column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        Check("role IN ('host','member')"),
        Check("length(trim(display_name)) BETWEEN 1 AND 80"),
        Index(
            "uq_group_host",
            "group_id",
            unique=True,
            postgresql_where=text("role = 'host'"),
        ),
    )


class GroupItem(Timestamps, Base):
    __tablename__ = "group_items"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    group_id: Mapped[UUID] = column(index=True)
    owner_id: Mapped[UUID] = column(index=True)
    dish_id: Mapped[str] = column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), index=True
    )
    quantity: Mapped[int]
    shared: Mapped[bool] = column(server_default=text("false"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["group_id", "owner_id"],
            ["group_participants.group_id", "group_participants.user_id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("group_id", "owner_id", "dish_id", "shared"),
        Check("quantity BETWEEN 1 AND 20"),
    )


class GroupApproval(Timestamps, Base):
    __tablename__ = "group_approvals"
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    group_id: Mapped[UUID] = column(
        ForeignKey("group_orders.id", ondelete="CASCADE"), index=True
    )
    host_id: Mapped[UUID] = column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str]
    status: Mapped[str] = column(server_default="pending")
    summary: Mapped[dict] = column(JSONB)
    protected: Mapped[bytes | None]
    execution_key: Mapped[UUID] = column(default=uuid4, unique=True)
    expires_at: Mapped[datetime] = column(DateTime(timezone=True))
    result: Mapped[dict | None] = column(JSONB)
    __table_args__ = (
        Index(
            "uq_group_pending_approval",
            "group_id",
            unique=True,
            postgresql_where=text("status='pending'"),
        ),
        Check("kind IN ('purchase','additional')"),
        Check(
            "status IN ('pending','completed','expired','rejected','failed','invalidated')"
        ),
        Check("(protected IS NOT NULL) = (status='pending')"),
        Check("(status='completed')=(result IS NOT NULL)"),
    )
