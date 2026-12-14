from fastapi import APIRouter

from app.api.dependencies import DB, Current
from app.schemas.accounts import (
    ChangePassword,
    Credentials,
    Refresh,
    Register,
    Tokens,
    UserInfo,
)
from app.services import accounts

router = APIRouter(tags=["Учётная запись"])


@router.post("/auth/register", response_model=UserInfo, status_code=201)
async def register(data: Register, db: DB):
    """Создать учётную запись гостя. Роль назначает сервер."""
    return await accounts.register(db, data)


@router.post("/auth/login", response_model=Tokens)
async def login(data: Credentials, db: DB):
    """Выдать пару токенов после проверки логина и пароля."""
    return await accounts.login(db, data)


@router.post("/auth/refresh", response_model=Tokens)
async def refresh(data: Refresh, db: DB):
    """Обменять одноразовый refresh-токен на новую пару токенов."""
    return await accounts.rotate(db, data.refresh_token)


@router.patch("/auth/password", status_code=204)
async def change_password(data: ChangePassword, user: Current, db: DB):
    """Сменить пароль и отозвать все refresh-сессии пользователя."""
    await accounts.change_password(db, user.id, data)


@router.get("/users/me", response_model=UserInfo)
async def profile(user: Current):
    return user
