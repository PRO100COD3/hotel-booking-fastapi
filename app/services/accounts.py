from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core import security
from app.models.entities import RefreshSession, User
from app.schemas.accounts import Tokens


async def register(db, data):
    user = User(
        **data.model_dump(exclude={"password"}),
        password_hash=await security.hash_password(data.password),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Логин уже занят") from None
    return user


async def issue_tokens(db, user_id):
    refresh = security.new_refresh()
    db.add(
        RefreshSession(
            user_id=user_id,
            token_hash=security.digest(refresh),
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
    )
    await db.commit()
    return Tokens(access_token=security.access_token(user_id), refresh_token=refresh)


async def login(db, data):
    user = await db.scalar(
        select(User).where(User.login == data.login).with_for_update()
    )
    if not user or not await security.verify_password(
        user.password_hash, data.password
    ):
        raise security.unauthorized()
    return await issue_tokens(db, user.id)


async def rotate(db, raw):
    """Погасить старый токен и сохранить новый в одной транзакции."""
    key = security.digest(raw)
    owner = await db.scalar(
        select(RefreshSession.user_id).where(RefreshSession.token_hash == key)
    )
    if owner is None:
        raise security.unauthorized()
    # Смена пароля и выпуск токенов используют одну блокировку пользователя.
    await db.scalar(select(User.id).where(User.id == owner).with_for_update())
    # Если параллельный запрос уже использовал токен, DELETE вернёт пустой результат.
    removed = await db.scalar(
        delete(RefreshSession)
        .where(
            RefreshSession.token_hash == key,
            RefreshSession.expires_at > datetime.now(UTC),
        )
        .returning(RefreshSession.id)
    )
    if removed is None:
        raise security.unauthorized()
    return await issue_tokens(db, owner)


async def change_password(db, user_id, data):
    user = await db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not await security.verify_password(user.password_hash, data.old_password):
        raise security.unauthorized()
    user.password_hash = await security.hash_password(data.new_password)
    await db.execute(delete(RefreshSession).where(RefreshSession.user_id == user.id))
    await db.commit()
