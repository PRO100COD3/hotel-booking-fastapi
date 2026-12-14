import asyncio
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.db.session import sessions
from app.models.entities import Booking
from app.services.cache import redis


async def test_simultaneous_requests(client, hotel_data, dates):
    data = {"room_id": hotel_data["room_id"], **dates}
    first, second = await asyncio.gather(
        client.post("bookings", json=data, headers=hotel_data["guest"]),
        client.post("bookings", json=data, headers=hotel_data["other"]),
    )
    assert sorted([first.status_code, second.status_code]) == [201, 409]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Booking)) == 1


async def test_guest_dates_price_and_cancel(client, hotel_data, dates):
    guest = hotel_data["guest"]
    room = hotel_data["room_id"]
    data = {"room_id": room, **dates}
    first = (await client.post("bookings", json=data, headers=guest)).json()
    url = f"bookings/{first['id']}"
    assert Decimal(first["total"]) == 200
    assert (await client.get("rooms", params=dates)).json() == []
    await client.patch(
        f"manager/rooms/{room}", json={"price": 150}, headers=hotel_data["manager"]
    )
    assert (
        Decimal((await client.get(url, headers=guest)).json()["nightly_price"]) == 100
    )
    exit_day = date.fromisoformat(dates["check_out"])
    next_stay = {
        "check_in": str(exit_day),
        "check_out": str(exit_day + timedelta(days=1)),
    }
    next_booking = await client.post(
        "bookings", json={"room_id": room, **next_stay}, headers=guest
    )
    assert next_booking.status_code == 201
    assert (await client.patch(url, json=next_stay, headers=guest)).status_code == 409
    assert (await client.get(url, headers=guest)).json()["check_in"] == dates[
        "check_in"
    ]
    shorter = {**dates, "check_out": str(exit_day - timedelta(days=1))}
    assert (await client.patch(url, json=shorter, headers=guest)).json()[
        "total"
    ] == "100.00"
    filters = {
        "status": "pending",
        "date_from": dates["check_in"],
        "date_to": dates["check_in"],
        "limit": 1,
    }
    assert [
        entry["id"]
        for entry in (
            await client.get("bookings", headers=guest, params=filters)
        ).json()
    ] == [first["id"]]
    assert (await client.get("bookings", headers=hotel_data["other"])).json() == []
    for method, kwargs in [("get", {}), ("patch", {"json": dates}), ("delete", {})]:
        response = await getattr(client, method)(
            url, headers=hotel_data["other"], **kwargs
        )
        assert response.status_code == 404
    assert (await client.delete(url, headers=guest)).status_code == 204
    assert (await client.delete(url, headers=guest)).status_code == 409
    assert (await client.get(url, headers=guest)).json()["status"] == "cancelled"
    assert (await client.post("bookings", json=data, headers=guest)).status_code == 201


async def test_manager_decision_and_notification(client, hotel_data, dates):
    data = {"room_id": hotel_data["room_id"], **dates}
    booking = (
        await client.post("bookings", json=data, headers=hotel_data["guest"])
    ).json()
    url = f"manager/bookings/{booking['id']}/status"
    owner = hotel_data["manager"]
    assert (await client.get("manager/bookings", headers=owner)).json()[0][
        "id"
    ] == booking["id"]
    assert (
        await client.get("manager/bookings", headers=hotel_data["second"])
    ).json() == []
    confirmed = {"status": "confirmed"}
    assert (
        await client.patch(url, json=confirmed, headers=hotel_data["second"])
    ).status_code == 404
    assert (
        await client.patch(url, json={"status": "cancelled"}, headers=owner)
    ).status_code == 422
    async with redis.pubsub() as listener:
        await listener.subscribe("booking.status")
        await listener.get_message(timeout=2)
        assert (await client.patch(url, json=confirmed, headers=owner)).json()[
            "status"
        ] == "confirmed"
        event = await listener.get_message(timeout=2)
        assert '"confirmed"' in event["data"]
    assert (
        await client.patch(url, json={"status": "rejected"}, headers=owner)
    ).status_code == 409
    guest_url = f"bookings/{booking['id']}"
    assert (
        await client.patch(guest_url, json=dates, headers=hotel_data["guest"])
    ).status_code == 409


async def test_rejected_releases_room(client, hotel_data, dates):
    data = {"room_id": hotel_data["room_id"], **dates}
    reservation = (
        await client.post("bookings", json=data, headers=hotel_data["guest"])
    ).json()
    url = f"manager/bookings/{reservation['id']}/status"
    assert (
        await client.patch(
            url, json={"status": "rejected"}, headers=hotel_data["manager"]
        )
    ).status_code == 200
    assert (await client.get("rooms", params=dates)).json()[0]["id"] == data["room_id"]


async def test_oversized_ids_are_rejected(client, hotel_data, dates):
    guest = hotel_data["guest"]
    invalid_id = 2**31
    data = {"room_id": invalid_id, **dates}
    response = await client.post("bookings", headers=guest, json=data)
    assert response.status_code == 422
    assert (await client.get("bookings", headers=guest)).json() == []
    assert (
        await client.get(f"bookings/{invalid_id}", headers=guest)
    ).status_code == 422
    decision = await client.patch(
        f"manager/bookings/{invalid_id}/status",
        headers=hotel_data["manager"],
        json={"status": "confirmed"},
    )
    assert decision.status_code == 422


async def test_invalid_booking_keeps_database_empty(client, hotel_data, dates):
    guest = hotel_data["guest"]
    for changes in [
        {"check_out": dates["check_in"]},
        {"check_in": "1999-01-01"},
        {"check_in": "broken"},
    ]:
        response = await client.post(
            "bookings",
            json={"room_id": hotel_data["room_id"], **dates, **changes},
            headers=guest,
        )
        assert response.status_code == 422
    assert (
        await client.post("bookings", json={"room_id": 999, **dates}, headers=guest)
    ).status_code == 404
    assert (await client.get("bookings", headers=guest)).json() == []
    assert (
        await client.get(
            "bookings",
            params={"date_from": dates["check_out"], "date_to": dates["check_in"]},
            headers=guest,
        )
    ).status_code == 422
