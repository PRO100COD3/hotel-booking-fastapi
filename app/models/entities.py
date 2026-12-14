"""Таблицы каталога, бронирований и учётных записей."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Status(StrEnum):
    pending = "pending"
    confirmed = "confirmed"
    rejected = "rejected"
    cancelled = "cancelled"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('guest', 'manager')"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    login: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(String(10), default="guest")


class Hotel(Base):
    __tablename__ = "hotels"
    id: Mapped[int] = mapped_column(primary_key=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(String(200))
    description: Mapped[str]
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Room(Base):
    """Физический номер с уникальным обозначением в пределах отеля."""

    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("hotel_id", "number", name="uq_room_number"),
        CheckConstraint("price > 0", name="ck_room_price"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id"))
    number: Mapped[str] = mapped_column(String(30))
    room_type: Mapped[str] = mapped_column(String(80))
    description: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    active: Mapped[bool] = mapped_column(default=True)
    hotel: Mapped[Hotel] = relationship(lazy="raise")


class Booking(Base):
    """Заявка гостя с ценой за ночь, зафиксированной в момент оформления."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("check_out > check_in", name="ck_booking_dates"),
        CheckConstraint("nightly_price > 0", name="ck_booking_price"),
        CheckConstraint("status IN ('pending', 'confirmed', 'rejected', 'cancelled')"),
        Index("ix_booking_period", "room_id", "check_in", "check_out"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    check_in: Mapped[date]
    check_out: Mapped[date]
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(12), default=Status.pending)
    room: Mapped[Room] = relationship(lazy="raise")

    @property
    def total(self) -> Decimal:
        return self.nightly_price * (self.check_out - self.check_in).days


class RoomView(Base):
    """Один просмотр. Повторные визиты учитываются при подсчёте популярности."""

    __tablename__ = "room_views"
    id: Mapped[int] = mapped_column(primary_key=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
