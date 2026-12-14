from collections import Counter
from decimal import Decimal

from sqlalchemy import func, select

from app.models.entities import Room, RoomView
from app.services import cache, catalog


async def record_view(db, user_id, room_id):
    db.add(RoomView(guest_id=user_id, room_id=room_id))
    await db.commit()


def similarity(candidate, source):
    # Город весит два балла, категория и близкая цена — по одному.
    points = 2 if candidate.hotel.city.casefold() == source.hotel.city.casefold() else 0
    if candidate.room_type.casefold() == source.room_type.casefold():
        points += 1
    if abs(candidate.price - source.price) <= source.price * Decimal("0.20"):
        points += 1
    return points


async def rank(db, user_id):
    """Исключить всю историю из выдачи, а для сравнения взять пять последних номеров."""
    query = (
        select(RoomView.room_id, func.max(RoomView.id).label("last_view"))
        .where(RoomView.guest_id == user_id)
        .group_by(RoomView.room_id)
        .order_by(func.max(RoomView.id).desc())
    )
    seen = list((await db.scalars(query)).all())
    candidates = list((await db.scalars(catalog.active_rooms())).all())
    if seen:
        sources = (
            await db.scalars(catalog.rooms_query().where(Room.id.in_(seen[:5])))
        ).all()
        seen_ids = set(seen)
        candidates = [room for room in candidates if room.id not in seen_ids]

        def order(room):
            score = sum(similarity(room, source) for source in sources)
            return -score, room.id
    else:
        counts = await db.execute(
            select(RoomView.room_id, func.count()).group_by(RoomView.room_id)
        )
        popularity = Counter(dict(counts.all()))

        def order(room):
            return -popularity[room.id], room.price, room.id

    return [room.id for room in sorted(candidates, key=order)]


async def recommend(db, user_id, stay):
    # Новый просмотр меняет ключ. Старый рейтинг удалится по TTL.
    version = await db.scalar(
        select(func.max(RoomView.id)).where(RoomView.guest_id == user_id)
    )
    key = f"rank:{user_id}:{version or 0}"
    ids = await cache.cached_ids(key)
    if ids is None:
        ids = await rank(db, user_id)
        await cache.store_ids(key, ids)

    # Пока рейтинг хранился в кеше, номер могли забронировать или скрыть.
    query = catalog.active_rooms().where(Room.id.in_(ids))
    if stay.check_in:
        query = query.where(~catalog.occupied(stay.check_in, stay.check_out))
    available = {room.id: room for room in (await db.scalars(query)).all()}
    return [available[room_id] for room_id in ids if room_id in available][:5]
