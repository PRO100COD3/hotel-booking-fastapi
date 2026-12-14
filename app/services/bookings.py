from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import contains_eager

from app.models.entities import Booking, Hotel, Room, Status
from app.services import catalog
from app.services.cache import publish_status


def booking_query():
    """Загрузить бронь, номер и отель одним запросом для карточки гостя."""
    return (
        select(Booking)
        .join(Booking.room)
        .join(Room.hotel)
        .options(contains_eager(Booking.room).contains_eager(Room.hotel))
    )


async def get_guest_booking(db, user_id, booking_id, *, lock=False):
    query = booking_query().where(Booking.id == booking_id, Booking.guest_id == user_id)
    if lock:
        query = query.with_for_update(of=Booking)
    return await catalog.required(db, query, "Бронирование не найдено")


async def list_bookings(db, owner, filters, *, managing=False):
    owner_field = Hotel.manager_id if managing else Booking.guest_id
    query = booking_query().where(owner_field == owner)
    if filters.status:
        query = query.where(Booking.status == filters.status)
    if filters.date_from:
        query = query.where(Booking.check_in >= filters.date_from)
    if filters.date_to:
        query = query.where(Booking.check_in <= filters.date_to)
    query = (
        query.order_by(Booking.id.desc()).offset(filters.offset).limit(filters.limit)
    )
    return (await db.scalars(query)).all()


async def reserve_dates(db, room_id, stay, excluding=None):
    # Очередь на один физический номер. Проверка занятости выполняется
    # отдельным запросом ПОСЛЕ получения блокировки в READ COMMITTED.
    query = catalog.active_rooms().where(Room.id == room_id).with_for_update(of=Room)
    room = await catalog.required(db, query, "Номер недоступен")
    conflict = catalog.occupied(stay.check_in, stay.check_out, excluding)
    busy = await db.scalar(select(conflict).select_from(Room).where(Room.id == room_id))
    if busy:
        raise HTTPException(409, "Номер занят на выбранные даты")
    return room


async def create_booking(db, user_id, data):
    room = await reserve_dates(db, data.room_id, data)
    booking = Booking(
        guest_id=user_id,
        room=room,
        nightly_price=room.price,
        check_in=data.check_in,
        check_out=data.check_out,
    )
    db.add(booking)
    await db.commit()
    return booking


def require_pending(booking):
    if booking.status != Status.pending:
        raise HTTPException(409, "Заявка уже обработана")


async def reschedule(db, user_id, booking_id, dates):
    # При переносе новые даты могут пересекаться с прежними датами этой же брони.
    booking = await get_guest_booking(db, user_id, booking_id, lock=True)
    require_pending(booking)
    await reserve_dates(db, booking.room_id, dates, excluding=booking.id)
    booking.check_in = dates.check_in
    booking.check_out = dates.check_out
    await db.commit()
    return booking


async def set_status(db, booking, status):
    booking.status = status
    await db.commit()
    await publish_status(booking.id, status)
    return booking


async def cancel(db, user_id, booking_id):
    booking = await get_guest_booking(db, user_id, booking_id, lock=True)
    if booking.status not in catalog.OCCUPIED:
        raise HTTPException(409, "Эта бронь уже закрыта")
    await set_status(db, booking, Status.cancelled)


async def decide(db, manager_id, booking_id, decision):
    # Блокируем заявку до записи решения, чтобы гость не перенёс её одновременно.
    query = (
        booking_query()
        .where(Booking.id == booking_id, Hotel.manager_id == manager_id)
        .with_for_update(of=Booking)
    )
    booking = await catalog.required(db, query, "Бронирование не найдено")
    require_pending(booking)
    return await set_status(db, booking, decision.status)
