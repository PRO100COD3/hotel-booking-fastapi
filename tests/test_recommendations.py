from app.services.cache import redis


async def test_recommendations_require_login_and_paired_dates(
    client, hotel_data, dates
):
    assert (await client.get("recommendations")).status_code == 401
    result = await client.get(
        "recommendations",
        headers=hotel_data["guest"],
        params={"check_in": dates["check_in"]},
    )
    assert result.status_code == 422


async def test_rank_history_and_live_availability(client, hotel_data, dates):
    manager = hotel_data["manager"]
    guest = hotel_data["guest"]
    hotel_id = hotel_data["hotel_id"]
    base = {"hotel_id": hotel_id, "room_type": "Стандарт"}
    ids = []
    for number, price in [("102", 110), ("103", 80), ("104", 200)]:
        response = await client.post(
            "manager/rooms",
            json={**base, "number": number, "price": price},
            headers=manager,
        )
        ids.append(response.json()["id"])
    cold = (await client.get("recommendations", headers=guest)).json()
    assert cold[0]["id"] == ids[1]
    source = hotel_data["room_id"]
    assert (await client.get(f"rooms/{source}", headers=guest)).status_code == 200
    # У другого гостя ещё нет своей истории, но есть популярный вариант.
    popular = (await client.get("recommendations", headers=hotel_data["other"])).json()
    assert popular[0]["id"] == source
    for _ in range(2):
        ranked = (await client.get("recommendations", headers=guest)).json()
        assert [r["id"] for r in ranked] == ids
    assert await redis.keys("rank:*")
    await client.post("bookings", json={"room_id": ids[0], **dates}, headers=guest)
    free = (await client.get("recommendations", params=dates, headers=guest)).json()
    assert [r["id"] for r in free] == ids[1:]
    await client.get(f"rooms/{ids[1]}", headers=guest)
    assert ids[1] not in [
        r["id"] for r in (await client.get("recommendations", headers=guest)).json()
    ]
