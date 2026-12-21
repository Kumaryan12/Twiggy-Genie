import json
import logging
import secrets
from collections import deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher, Type
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import session, settings
from .models import User

DB = Annotated[Session, Depends(session)]
hasher = PasswordHasher(type=Type.ID)
dummy = hasher.hash(secrets.token_urlsafe(32))


def event(name):
    logging.getLogger("twiggy").info(json.dumps({"event": name}))


def limit(maximum):
    windows = {}
    lock = Lock()

    def check(request: Request):
        key = request.client.host if request.client else "unknown"
        with lock:
            now = monotonic()
            if len(windows) >= 4096:
                for ip in list(windows):
                    if windows[ip][-1] <= now - 60:
                        del windows[ip]
                if key not in windows and len(windows) >= 4096:
                    raise HTTPException(429, "rate_limited")
            attempts = windows.setdefault(key, deque())
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= maximum:
                raise HTTPException(429, "rate_limited", headers={"Retry-After": "60"})
            attempts.append(now)

    return check


def key():
    secret = settings.jwt_secret.get_secret_value()
    if len(secret.strip().encode()) < 32:
        raise HTTPException(503, "signing_unavailable")
    return secret


def issue(user):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_ttl_minutes),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "jti": str(uuid4()),
        },
        key(),
        algorithm="HS256",
    )


def authenticate(token: str, db: Session) -> User:
    try:
        claims = jwt.decode(
            token,
            key(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": ["iat", "exp", "iss", "aud", "sub", "jti"],
                "strict_aud": True,
            },
        )
        user = db.get(User, UUID(claims["sub"]))
        if user and user.active:
            return user
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        pass
    event("authentication_failure")
    raise HTTPException(401, "invalid_token", headers={"WWW-Authenticate": "Bearer"})


def current(
    db: DB,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    return authenticate(credentials.credentials if credentials else "", db)


Current = Annotated[User, Depends(current)]
