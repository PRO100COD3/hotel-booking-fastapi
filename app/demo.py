"""Повторный запуск дополняет демокаталог без дубликатов."""

import asyncio
import os
import secrets

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import engine, sessions
from app.models.entities import Hotel, Room, User


async def seed():
    async with sessions.begin() as db:
        login = "demo_manager"
        user = await db.scalar(select(User).where(User.login == login))
        if user and user.role != "manager":
            raise ValueError("Демонстрационный логин уже занят гостем")
        password = None
        if user is None:
            password = os.getenv("DEMO_PASSWORD") or secrets.token_urlsafe(16)
            user = User(
                login=login,
                first_name="Анна",
                last_name="Орлова",
                role="manager",
                password_hash=await hash_password(password),
            )
            db.add(user)
            await db.flush()
        hotel = await db.scalar(
            select(Hotel).where(Hotel.manager_id == user.id).order_by(Hotel.id)
        )
        if hotel is None:
            hotel = Hotel(
                manager_id=user.id,
                name="Отель у озера",
                city="Казань",
                address="Озёрная ул., 1",
                description="Учебный отель",
            )
            db.add(hotel)
            await db.flush()
        for number, category, price in [
            ("101", "Стандарт", 3500),
            ("102", "Стандарт", 3800),
            ("201", "Люкс", 6800),
        ]:
            exists = await db.scalar(
                select(Room.id).where(Room.hotel_id == hotel.id, Room.number == number)
            )
            if exists is None:
                db.add(
                    Room(
                        hotel=hotel,
                        number=number,
                        room_type=category,
                        price=price,
                        description="Номер с видом на озеро",
                    )
                )
    print("Демокаталог готов. Логин:", login)
    if password:
        print("Пароль при первом создании:", password)


async def main():
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
