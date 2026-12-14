from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from app.models.entities import Status
from app.schemas.accounts import DatabaseText, Input, Output

# Первичные и внешние ключи в нашей схеме имеют тип PostgreSQL INTEGER.
RecordId = Annotated[int, Field(gt=0, le=2**31 - 1)]

Text = Annotated[
    DatabaseText, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Address = Annotated[
    DatabaseText, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Description = Annotated[DatabaseText, Field(max_length=3000)]
Number = Annotated[
    DatabaseText, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)
]
RoomType = Annotated[
    DatabaseText, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
Price = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class HotelCreate(Input):
    name: Text
    city: Text
    address: Address
    description: Description = ""


class PartialUpdate(Input):
    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("Передайте хотя бы одно изменяемое поле")
        if any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Значение null недопустимо")
        return self


class HotelPatch(PartialUpdate):
    name: Text | None = None
    city: Text | None = None
    address: Address | None = None
    description: Description | None = None
    active: bool | None = None


class HotelInfo(Output):
    id: int
    name: str
    city: str
    address: str
    description: str
    active: bool


class RoomCreate(Input):
    hotel_id: RecordId
    number: Number
    room_type: RoomType
    price: Price
    description: Description = ""


class RoomPatch(PartialUpdate):
    number: Number | None = None
    room_type: RoomType | None = None
    price: Price | None = None
    description: Description | None = None
    active: bool | None = None


class RoomInfo(Output):
    id: int
    hotel: HotelInfo
    number: str
    room_type: str
    description: str
    price: Decimal
    active: bool


def validate_stay(start, end):
    if start < date.today():
        raise ValueError("Дата заезда уже прошла")
    if end <= start:
        raise ValueError("Выезд должен быть позже заезда")


class OptionalStay(Input):
    check_in: date | None = None
    check_out: date | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if (self.check_in is None) != (self.check_out is None):
            raise ValueError("Укажите обе даты проживания")
        if self.check_in is not None:
            validate_stay(self.check_in, self.check_out)
        return self


class Page(Input):
    limit: int = Field(20, ge=1, le=100)
    # PostgreSQL принимает OFFSET в диапазоне BIGINT.
    offset: int = Field(0, ge=0, le=2**63 - 1)


class RoomSearch(OptionalStay, Page):
    city: Text | None = None
    min_price: Price | None = None
    max_price: Price | None = None

    @model_validator(mode="after")
    def check_prices(self):
        if self.min_price and self.max_price and self.min_price > self.max_price:
            raise ValueError("Минимальная цена выше максимальной")
        return self


class Stay(Input):
    check_in: date
    check_out: date

    @model_validator(mode="after")
    def check_dates(self):
        validate_stay(self.check_in, self.check_out)
        return self


class BookingCreate(Stay):
    room_id: RecordId


class BookingInfo(Output):
    id: int
    guest_id: int
    room: RoomInfo
    check_in: date
    check_out: date
    nightly_price: Decimal
    total: Decimal
    status: Status


class BookingFilter(Page):
    status: Status | None = None
    date_from: date | None = None
    date_to: date | None = None

    @model_validator(mode="after")
    def check_range(self):
        if self.date_from and self.date_to and self.date_to < self.date_from:
            raise ValueError("Конец периода раньше начала")
        return self


class Decision(Input):
    status: Literal["confirmed", "rejected"]
