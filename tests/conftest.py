from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.config import REDIS_URL
from app.core.security import access_token, hash_password
from app.db.session import engine, sessions
from app.main import app
from app.models.entities import Hotel, Room, User
from app.services.cache import redis


@pytest.fixture(autouse=True)
async def clean_database():
    if engine.url.database != "booking_test" or not REDIS_URL.endswith("/15"):
        pytest.fail("Тестам нужны отдельная БД booking_test и Redis /15")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE users, hotels, rooms, bookings, "
                "room_views, refresh_sessions RESTART IDENTITY"
            )
        )
    await redis.flushdb()
    yield
    await redis.aclose()
    await engine.dispose()


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://app/api/v1/"
    ) as api:
        yield api


@pytest.fixture
async def hotel_data():
    async with sessions.begin() as db:
        users = {}
        encoded = await hash_password("demo-pass-123")
        for login, role in [
            ("guest", "guest"),
            ("other", "guest"),
            ("manager", "manager"),
            ("second", "manager"),
        ]:
            user = User(
                login=login,
                role=role,
                first_name="Имя",
                last_name="Фамилия",
                password_hash=encoded,
            )
            db.add(user)
            await db.flush()
            users[login] = {"Authorization": f"Bearer {access_token(user.id)}"}
            if login == "manager":
                manager = user
        hotel = Hotel(
            manager_id=manager.id,
            name="Маяк",
            city="Казань",
            address="Набережная, 1",
            description="",
        )
        db.add(hotel)
        await db.flush()
        room = Room(
            hotel=hotel, number="101", room_type="Стандарт", price=100, description=""
        )
        db.add(room)
        await db.flush()
        return {**users, "hotel_id": hotel.id, "room_id": room.id}


@pytest.fixture
def dates():
    first = date.today() + timedelta(days=30)
    return {"check_in": str(first), "check_out": str(first + timedelta(days=2))}
