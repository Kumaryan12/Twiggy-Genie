from uuid import uuid4

from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import StrictBool
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from .models import Profile, Restaurant, User, UserAllergen
from .preferences import PreferencesView, history
from .schemas import (
    Credentials,
    Evaluation,
    Identity,
    Input,
    Patch,
    ProfileView,
    Signup,
    Token,
)
from .security import DB, Current, dummy, event, hasher, issue, limit

router = APIRouter(prefix="/api")


class Personalization(Input):
    enabled: StrictBool


@router.get("/preferences")
def preferences(user: Current, db: DB) -> PreferencesView:
    return history(db, db.get(Profile, user.id)).public()


@router.patch("/preferences")
def personalize(data: Personalization, user: Current, db: DB) -> Personalization:
    profile = db.get(Profile, user.id, with_for_update=True)
    profile.personalization_enabled = data.enabled
    db.commit()
    return data


def apply_profile(db, profile, data):
    fields = data.model_dump(include=set(Patch.model_fields), exclude_unset=True)
    if "city" in fields:
        city = db.scalar(
            select(Restaurant.city)
            .where(func.lower(Restaurant.city) == fields["city"].lower())
            .limit(1)
        )
        if not city:
            raise HTTPException(422, "unsupported_city")
        if profile.city != city:
            profile.latitude = profile.longitude = None
        profile.city = city
    if "budget" in fields:
        profile.budget_paise = fields["budget"] * 100
    for field in ("full_name", "address", "latitude", "longitude", "diet"):
        if field in fields:
            setattr(profile, field, fields[field])
    if "allergens" in fields:
        db.execute(delete(UserAllergen).where(UserAllergen.user_id == profile.user_id))
        db.add_all(
            UserAllergen(user_id=profile.user_id, allergen=a)
            for a in fields["allergens"]
        )
        profile.updated_at = func.now()


def create(db, user, data):
    try:
        db.add(user)
        db.flush()
        profile = Profile(user_id=user.id)
        apply_profile(db, profile, data)
        db.add(profile)
        token = issue(user)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if (
            error.orig.sqlstate == "23505"
            and error.orig.diag.constraint_name == "users_email_key"
        ):
            raise HTTPException(409, "email_taken") from None
        raise
    event(
        "evaluation_created" if user.account_type == "evaluation" else "account_created"
    )
    return Token(token=token)


@router.post("/auth/signup", status_code=201, dependencies=[Depends(limit(20))])
def signup(data: Signup, db: DB) -> Token:
    return create(
        db,
        User(
            email=data.email.lower(),
            account_type="regular",
            password_hash=hasher.hash(data.password.get_secret_value()),
        ),
        data,
    )


@router.post("/eval/token", dependencies=[Depends(limit(180))])
def evaluation(data: Evaluation, db: DB) -> Token:
    return create(
        db,
        User(email=f"{uuid4().hex}@eval.example.org", account_type="evaluation"),
        data,
    )


@router.post("/auth/login", dependencies=[Depends(limit(30))])
def login(data: Credentials, db: DB) -> Token:
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    stored = user.password_hash if user and user.account_type == "regular" else None
    try:
        valid = hasher.verify(stored or dummy, data.password.get_secret_value())
    except (VerificationError, InvalidHashError):
        valid = False
    if not valid or not stored or not user.active:
        event("authentication_failure")
        raise HTTPException(401, "invalid_credentials")
    return Token(token=issue(user))


@router.get("/auth/me")
def me(user: Current) -> Identity:
    return Identity(
        id=user.id,
        email=user.email if user.account_type == "regular" else None,
        account_type=user.account_type,
    )


def view(db, p):
    tags = db.scalars(
        select(UserAllergen.allergen).where(UserAllergen.user_id == p.user_id)
    ).all()
    return ProfileView(
        city=p.city,
        diet=p.diet,
        budget=p.budget_paise // 100,
        allergens=tags,
        full_name=p.full_name,
        address=p.address,
        latitude=p.latitude,
        longitude=p.longitude,
    )


@router.get("/profile")
def profile(user: Current, db: DB) -> ProfileView:
    return view(db, db.get(Profile, user.id))


@router.patch("/profile")
def update(data: Patch, user: Current, db: DB) -> ProfileView:
    p = db.get(Profile, user.id, with_for_update=True)
    apply_profile(db, p, data)
    db.flush()
    result = view(db, p)
    db.commit()
    event("profile_updated")
    return result
