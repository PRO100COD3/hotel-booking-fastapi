"""Запросы к каталогу и проверка доступности номера."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import contains_eager

from app.models.entities import Booking, Hotel, Room, Status

OCCUPIED = (Status.pending, Status.confirmed)


def rooms_query():
    return select(Room).join(Room.hotel).options(contains_eager(Room.hotel))


def active_rooms():
    return rooms_query().where(Room.active, Hotel.active)


def occupied(start, end, excluding=None):
    # Полуоткрытый интервал: в день выезда разрешён следующий заезд.
    query = select(Booking.id).where(
        Booking.room_id == Room.id,
        Booking.status.in_(OCCUPIED),
        Booking.check_in < end,
        Booking.check_out > start,
    )
    if excluding is not None:
        query = query.where(Booking.id != excluding)
    return query.exists()


async def find_available_rooms(db, search):
    query = active_rooms()
    if search.city:
        query = query.where(
            func.lower(Hotel.city.collate("pg_unicode_fast")) == search.city.lower()
        )
    if search.min_price:
        query = query.where(Room.price >= search.min_price)
    if search.max_price:
        query = query.where(Room.price <= search.max_price)
    if search.check_in:
        query = query.where(~occupied(search.check_in, search.check_out))
    query = (
        query.order_by(Room.price, Room.id).offset(search.offset).limit(search.limit)
    )
    return (await db.scalars(query)).all()


async def required(db, query, detail):
    record = await db.scalar(query)
    if record is None:
        raise HTTPException(404, detail)
    return record


async def owned_hotel(db, manager_id, hotel_id):
    query = select(Hotel).where(Hotel.manager_id == manager_id, Hotel.id == hotel_id)
    return await required(db, query, "Отель не найден")


async def owned_room(db, manager_id, room_id):
    query = rooms_query().where(Hotel.manager_id == manager_id, Room.id == room_id)
    return await required(db, query, "Номер не найден")


async def create_hotel(db, manager_id, data):
    hotel = Hotel(manager_id=manager_id, **data.model_dump())
    db.add(hotel)
    await db.commit()
    return hotel


async def create_room(db, manager_id, data):
    hotel = await owned_hotel(db, manager_id, data.hotel_id)
    room = Room(hotel=hotel, **data.model_dump())
    db.add(room)
    await save_catalog(db)
    return room


async def edit(db, record, patch):
    # PATCH меняет только переданные поля. Пропущенные значения берём из записи.
    for key, value in patch.model_dump(exclude_unset=True).items():
        setattr(record, key, value)
    await save_catalog(db)
    return record


async def save_catalog(db):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Обозначение номера уже занято в этом отеле") from None
