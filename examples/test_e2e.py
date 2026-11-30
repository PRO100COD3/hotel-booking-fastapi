"""Сквозной тест использует только HTTP и выделенный номер."""

import os
from datetime import date, timedelta
from getpass import getpass
from uuid import uuid4

import httpx


def test_booking_over_http():
    base = os.getenv("E2E_URL", "http://127.0.0.1:8000/api/v1/")
    with httpx.Client(base_url=base, timeout=15) as client:

        def call(method, path, **kwargs):
            result = client.request(method, path, **kwargs)
            result.raise_for_status()
            return result.json() if result.content else None

        def sign_in(login, password):
            tokens = call(
                "POST", "auth/login", json={"login": login, "password": password}
            )
            return {"Authorization": "Bearer " + tokens["access_token"]}

        suffix = uuid4().hex[:12]
        login = "guest_" + suffix
        password = uuid4().hex
        call(
            "POST",
            "auth/register",
            json={
                "first_name": "Тест",
                "last_name": "Гость",
                "login": login,
                "password": password,
            },
        )
        guest = sign_in(login, password)
        manager_password = os.getenv("DEMO_PASSWORD") or getpass(
            "Пароль demo_manager: "
        )
        manager = sign_in("demo_manager", manager_password)
        hotel = call(
            "POST",
            "manager/hotels",
            headers=manager,
            json={"name": "E2E", "city": "E2E-" + suffix, "address": "Тестовая, 1"},
        )
        try:
            room = call(
                "POST",
                "manager/rooms",
                headers=manager,
                json={
                    "hotel_id": hotel["id"],
                    "number": "1",
                    "room_type": "Стандарт",
                    "price": "5200.00",
                },
            )
            start = date.today() + timedelta(days=14)
            dates = {
                "check_in": str(start),
                "check_out": str(start + timedelta(days=2)),
            }
            filters = {"city": hotel["city"], **dates}
            assert call("GET", "rooms", params=filters)[0]["id"] == room["id"]
            assert (
                call("GET", f"rooms/{room['id']}", headers=guest)["hotel"]["name"]
                == "E2E"
            )
            booking = call(
                "POST", "bookings", json={**dates, "room_id": room["id"]}, headers=guest
            )
            assert booking["status"] == "pending"
            inbox = call(
                "GET", "manager/bookings", params={"status": "pending"}, headers=manager
            )
            assert booking["id"] in [row["id"] for row in inbox]
            call(
                "PATCH",
                f"manager/bookings/{booking['id']}/status",
                json={"status": "confirmed"},
                headers=manager,
            )
            card = call("GET", f"bookings/{booking['id']}", headers=guest)
            assert (card["status"], card["total"]) == ("confirmed", "10400.00")
            assert call("GET", "rooms", params=filters) == []
        finally:
            call("DELETE", f"manager/hotels/{hotel['id']}", headers=manager)
