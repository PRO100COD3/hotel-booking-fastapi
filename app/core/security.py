import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.core.config import JWT_SECRET

hasher = PasswordHasher()


async def hash_password(password: str) -> str:
    # Argon2 нагружает процессор, поэтому выполняем его вне цикла событий.
    return await run_in_threadpool(hasher.hash, password)


async def verify_password(encoded: str, password: str) -> bool:
    try:
        return await run_in_threadpool(hasher.verify, encoded, password)
    except VerifyMismatchError:
        return False


def access_token(user_id: int) -> str:
    payload = {"sub": str(user_id), "exp": datetime.now(UTC) + timedelta(minutes=15)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def token_owner(token: str) -> int:
    try:
        claims = jwt.decode(
            token, JWT_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]}
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized() from None


def unauthorized():
    return HTTPException(
        401,
        "Неверные или истёкшие учётные данные",
        headers={"WWW-Authenticate": "Bearer"},
    )


def new_refresh() -> str:
    return secrets.token_urlsafe(48)


def digest(token: str) -> str:
    """Получить хеш для поиска сессии, не сохраняя исходный токен в базе."""
    return hashlib.sha256(token.encode()).hexdigest()
