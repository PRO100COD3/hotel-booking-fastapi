from sqlalchemy import func, select

from app.db.session import sessions
from app.demo import seed
from app.models.entities import Hotel, Room, User


async def test_repeatable_demo(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "test-password")
    await seed()
    await seed()
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 1
        assert await db.scalar(select(func.count()).select_from(Hotel)) == 1
        assert await db.scalar(select(func.count()).select_from(Room)) == 3
