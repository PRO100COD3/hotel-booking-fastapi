from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import DB, Current, Viewer
from app.models.entities import Room
from app.schemas.catalog import (
    BookingCreate,
    BookingFilter,
    BookingInfo,
    OptionalStay,
    RecordId,
    RoomInfo,
    RoomSearch,
    Stay,
)
from app.services import bookings, catalog, recommendations

router = APIRouter(tags=["Каталог и бронирования"])


@router.get("/rooms", response_model=list[RoomInfo])
async def search_rooms(search: Annotated[RoomSearch, Query()], db: DB):
    """Найти номера по городу и цене. Для проверки доступности укажите обе даты."""
    return await catalog.find_available_rooms(db, search)


@router.get("/rooms/{room_id}", response_model=RoomInfo)
async def room_details(room_id: RecordId, db: DB, viewer: Viewer):
    """Показать номер и учесть просмотр в рекомендациях вошедшего гостя."""
    query = catalog.active_rooms().where(Room.id == room_id)
    room = await catalog.required(db, query, "Номер не найден")
    if viewer and viewer.role == "guest":
        await recommendations.record_view(db, viewer.id, room_id)
    return room


@router.get("/recommendations", response_model=list[RoomInfo])
async def alternatives(stay: Annotated[OptionalStay, Query()], user: Current, db: DB):
    """Предложить до пяти вариантов с учётом истории просмотров."""
    return await recommendations.recommend(db, user.id, stay)


@router.post("/bookings", response_model=BookingInfo, status_code=201)
async def create_booking(data: BookingCreate, user: Current, db: DB):
    """Занять номер на выбранные даты до решения управляющего или отмены."""
    return await bookings.create_booking(db, user.id, data)


@router.get("/bookings", response_model=list[BookingInfo])
async def my_bookings(
    filters: Annotated[BookingFilter, Query()], user: Current, db: DB
):
    """Показать свои брони. Фильтры периода применяются к дате заезда."""
    return await bookings.list_bookings(db, user.id, filters)


@router.get("/bookings/{booking_id}", response_model=BookingInfo)
async def booking_details(booking_id: RecordId, user: Current, db: DB):
    return await bookings.get_guest_booking(db, user.id, booking_id)


@router.patch("/bookings/{booking_id}", response_model=BookingInfo)
async def change_dates(booking_id: RecordId, dates: Stay, user: Current, db: DB):
    """Перенести ожидающую заявку с сохранением согласованной цены за ночь."""
    return await bookings.reschedule(db, user.id, booking_id, dates)


@router.delete("/bookings/{booking_id}", status_code=204)
async def cancel_booking(booking_id: RecordId, user: Current, db: DB):
    """Освободить даты и сохранить отменённую бронь в истории гостя."""
    await bookings.cancel(db, user.id, booking_id)
