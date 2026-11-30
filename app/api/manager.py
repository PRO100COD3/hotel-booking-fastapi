from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.dependencies import DB, Manager
from app.models.entities import Hotel, Room
from app.schemas.catalog import (
    BookingFilter,
    BookingInfo,
    Decision,
    HotelCreate,
    HotelInfo,
    HotelPatch,
    Page,
    RoomCreate,
    RoomInfo,
    RoomPatch,
)
from app.services import bookings, catalog

router = APIRouter(prefix="/manager", tags=["Кабинет управляющего"])
Pagination = Annotated[Page, Query()]


@router.get("/hotels", response_model=list[HotelInfo])
async def hotels(user: Manager, db: DB, page: Pagination):
    query = select(Hotel).where(Hotel.manager_id == user.id).order_by(Hotel.id)
    return (await db.scalars(query.offset(page.offset).limit(page.limit))).all()


@router.post("/hotels", response_model=HotelInfo, status_code=201)
async def add_hotel(data: HotelCreate, user: Manager, db: DB):
    return await catalog.create_hotel(db, user.id, data)


@router.get("/hotels/{hotel_id}", response_model=HotelInfo)
async def hotel_details(hotel_id: int, user: Manager, db: DB):
    return await catalog.owned_hotel(db, user.id, hotel_id)


@router.patch("/hotels/{hotel_id}", response_model=HotelInfo)
async def change_hotel(hotel_id: int, data: HotelPatch, user: Manager, db: DB):
    hotel = await catalog.owned_hotel(db, user.id, hotel_id)
    return await catalog.edit(db, hotel, data)


@router.delete("/hotels/{hotel_id}", status_code=204)
async def hide_hotel(hotel_id: int, user: Manager, db: DB):
    hotel = await catalog.owned_hotel(db, user.id, hotel_id)
    hotel.active = False
    await db.commit()


@router.get("/rooms", response_model=list[RoomInfo])
async def rooms(user: Manager, db: DB, page: Pagination):
    query = catalog.rooms_query().where(Hotel.manager_id == user.id).order_by(Room.id)
    return (await db.scalars(query.offset(page.offset).limit(page.limit))).all()


@router.post("/rooms", response_model=RoomInfo, status_code=201)
async def add_room(data: RoomCreate, user: Manager, db: DB):
    return await catalog.create_room(db, user.id, data)


@router.get("/rooms/{room_id}", response_model=RoomInfo)
async def room_details(room_id: int, user: Manager, db: DB):
    return await catalog.owned_room(db, user.id, room_id)


@router.patch("/rooms/{room_id}", response_model=RoomInfo)
async def change_room(room_id: int, data: RoomPatch, user: Manager, db: DB):
    room = await catalog.owned_room(db, user.id, room_id)
    return await catalog.edit(db, room, data)


@router.delete("/rooms/{room_id}", status_code=204)
async def hide_room(room_id: int, user: Manager, db: DB):
    room = await catalog.owned_room(db, user.id, room_id)
    room.active = False
    await db.commit()


@router.get("/bookings", response_model=list[BookingInfo])
async def hotel_bookings(
    filters: Annotated[BookingFilter, Query()], user: Manager, db: DB
):
    return await bookings.list_bookings(db, user.id, filters, managing=True)


@router.patch("/bookings/{booking_id}/status", response_model=BookingInfo)
async def decide_booking(booking_id: int, decision: Decision, user: Manager, db: DB):
    return await bookings.decide(db, user.id, booking_id, decision)
