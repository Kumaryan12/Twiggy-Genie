from datetime import datetime, time
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint as Check
from sqlalchemy import DateTime, ForeignKey, func, text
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
