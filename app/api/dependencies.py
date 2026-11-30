from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import token_owner, unauthorized
from app.db.session import get_session
from app.models.entities import User

DB = Annotated[AsyncSession, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)


async def optional_user(
    db: DB, token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
):
    if token is None:
        return None
    user = await db.get(User, token_owner(token.credentials))
    if user is None:
        raise unauthorized()
    return user


Viewer = Annotated[User | None, Depends(optional_user)]


async def current_user(user: Viewer):
    if user is None:
        raise unauthorized()
    return user


Current = Annotated[User, Depends(current_user)]


async def manager(user: Current):
    if user.role != "manager":
        raise HTTPException(403, "Требуется роль управляющего")
    return user


Manager = Annotated[User, Depends(manager)]
