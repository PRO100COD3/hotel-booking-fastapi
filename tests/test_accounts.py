import asyncio
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select

from app.core.config import JWT_SECRET
from app.db.session import sessions
from app.models.entities import RefreshSession, User

ACCOUNT = {
    "login": "Alice",
    "password": "correct123",
    "first_name": "Алиса",
    "last_name": "Иванова",
}


async def test_account_lifecycle(client):
    response = await client.post("auth/register", json=ACCOUNT)
    assert response.status_code == 201
    assert response.json()["role"] == "guest"
    assert "password_hash" not in response.json()
    assert (await client.post("auth/register", json=ACCOUNT)).status_code == 409
    credentials = {"login": "alice", "password": ACCOUNT["password"]}
    assert (
        await client.post("auth/login", json={**credentials, "password": "wrongpass"})
    ).status_code == 401
    tokens = (await client.post("auth/login", json=credentials)).json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    assert (await client.get("users/me", headers=headers)).json()["login"] == "alice"
    refresh = {"refresh_token": tokens["refresh_token"]}
    attempts = await asyncio.gather(
        client.post("auth/refresh", json=refresh),
        client.post("auth/refresh", json=refresh),
    )
    assert sorted(r.status_code for r in attempts) == [200, 401]
    updated = next(r.json() for r in attempts if r.status_code == 200)
    password = {"old_password": credentials["password"], "new_password": "changed123"}
    assert (
        await client.patch(
            "auth/password",
            json={**password, "old_password": "incorrect"},
            headers=headers,
        )
    ).status_code == 401
    assert (
        await client.patch("auth/password", json=password, headers=headers)
    ).status_code == 204
    assert (
        await client.post(
            "auth/refresh", json={"refresh_token": updated["refresh_token"]}
        )
    ).status_code == 401
    assert (await client.post("auth/login", json=credentials)).status_code == 401
    async with sessions() as db:
        assert (await db.scalar(select(User.password_hash))).startswith("$argon2")
        assert await db.scalar(select(RefreshSession.id)) is None


async def test_null_character_in_name_is_rejected(client):
    data = {**ACCOUNT, "first_name": "Али\x00са"}
    response = await client.post("auth/register", json=data)
    assert response.status_code == 422
    assert (await client.post("auth/register", json=ACCOUNT)).status_code == 201


async def test_auth_errors(client):
    assert (await client.get("users/me")).status_code == 401
    for token in [
        "bad-token",
        jwt.encode(
            {"sub": "1", "exp": datetime.now(UTC) - timedelta(seconds=1)},
            JWT_SECRET,
            algorithm="HS256",
        ),
    ]:
        assert (
            await client.get("users/me", headers={"Authorization": f"Bearer {token}"})
        ).status_code == 401
    for invalid in [
        {"role": "manager"},
        {"password": "123"},
        {"login": "a b"},
        {"first_name": "  "},
    ]:
        assert (
            await client.post("auth/register", json={**ACCOUNT, **invalid})
        ).status_code == 422
