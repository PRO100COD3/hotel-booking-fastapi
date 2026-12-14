import pytest


async def test_manager_catalog(client, hotel_data):
    owner = hotel_data["manager"]
    stranger = hotel_data["second"]
    assert (
        await client.get("manager/hotels", headers=hotel_data["guest"])
    ).status_code == 403
    hotel = {"name": "Парк", "city": "Уфа", "address": "Парковая, 1"}
    created = await client.post("manager/hotels", json=hotel, headers=owner)
    assert created.status_code == 201
    hotel_id = created.json()["id"]
    hotel_url = f"manager/hotels/{hotel_id}"
    assert (await client.get(hotel_url, headers=owner)).json()["name"] == "Парк"
    assert len((await client.get("manager/hotels", headers=owner)).json()) == 2
    assert (
        await client.patch(hotel_url, json={"city": "Самара"}, headers=owner)
    ).json()["city"] == "Самара"
    assert (await client.get(hotel_url, headers=stranger)).status_code == 404
    room = {
        "hotel_id": hotel_id,
        "room_type": "Люкс",
        "number": "22",
        "price": "129.50",
    }
    assert (
        await client.post("manager/rooms", json=room, headers=stranger)
    ).status_code == 404
    response = await client.post("manager/rooms", json=room, headers=owner)
    assert response.status_code == 201
    rid = response.json()["id"]
    room_url = f"manager/rooms/{rid}"
    assert (
        await client.post("manager/rooms", json=room, headers=owner)
    ).status_code == 409
    assert (await client.get(room_url, headers=owner)).json()["hotel"][
        "city"
    ] == "Самара"
    assert len((await client.get("manager/rooms", headers=owner)).json()) == 2
    assert (
        await client.patch(room_url, json={"price": "150.75"}, headers=owner)
    ).json()["price"] == "150.75"
    assert (
        await client.patch(room_url, json={"price": None}, headers=owner)
    ).status_code == 422
    assert (await client.patch(room_url, json={}, headers=owner)).status_code == 422
    filters = {"city": "самара", "min_price": "150.75", "max_price": 151}
    assert [r["id"] for r in (await client.get("rooms", params=filters)).json()] == [
        rid
    ]
    assert (await client.get("rooms", params={**filters, "offset": 1})).json() == []
    assert (await client.delete(room_url, headers=stranger)).status_code == 404
    assert (await client.delete(room_url, headers=owner)).status_code == 204
    assert (await client.get(f"rooms/{rid}")).status_code == 404
    assert (
        await client.patch(room_url, json={"active": True}, headers=owner)
    ).status_code == 200
    assert (await client.delete(hotel_url, headers=owner)).status_code == 204
    assert (await client.get(f"rooms/{rid}")).status_code == 404


@pytest.mark.parametrize(
    "params",
    [
        {"min_price": 5, "max_price": 2},
        {"max_price": -1},
        {"limit": 0},
        {"offset": -1},
        {"offset": 2**63},
        {"city": "Ка\x00зань"},
        {"check_in": "2030-01-01"},
        {"check_in": "2000-01-01", "check_out": "2000-01-02"},
        {"extra": 1},
    ],
)
async def test_invalid_search(client, params):
    assert (await client.get("rooms", params=params)).status_code == 422


async def test_numeric_boundaries(client):
    # Допустимый ID без записи даёт 404. За пределами INTEGER запрос отклоняется.
    assert (await client.get(f"rooms/{2**31 - 1}")).status_code == 404
    for room_id in (0, -1, 2**31):
        assert (await client.get(f"rooms/{room_id}")).status_code == 422
    page = await client.get("rooms", params={"offset": 2**63 - 1})
    assert page.status_code == 200
    assert page.json() == []


async def test_invalid_catalog_fields_leave_data_intact(client, hotel_data):
    owner = hotel_data["manager"]
    hotel_url = f"manager/hotels/{hotel_data['hotel_id']}"
    hotel = {"name": "Парк", "city": "Уфа", "address": "Парковая, 1"}
    invalid = {**hotel, "description": "До\x00после"}
    response = await client.post("manager/hotels", headers=owner, json=invalid)
    assert response.status_code == 422
    assert len((await client.get("manager/hotels", headers=owner)).json()) == 1

    update = await client.patch(hotel_url, headers=owner, json={"address": "А\x00Б"})
    assert update.status_code == 422
    assert (await client.get(hotel_url, headers=owner)).json()[
        "address"
    ] == "Набережная, 1"

    room = {"hotel_id": 2**31, "number": "102", "room_type": "Люкс", "price": 100}
    assert (
        await client.post("manager/rooms", headers=owner, json=room)
    ).status_code == 422
    assert len((await client.get("manager/rooms", headers=owner)).json()) == 1


async def test_manager_cannot_modify_another_hotel(client, hotel_data):
    stranger = hotel_data["second"]
    hotel_url = f"manager/hotels/{hotel_data['hotel_id']}"
    room_url = f"manager/rooms/{hotel_data['room_id']}"
    assert (await client.get(room_url, headers=stranger)).status_code == 404
    update = await client.patch(hotel_url, headers=stranger, json={"name": "Другой"})
    assert update.status_code == 404
    assert (await client.delete(hotel_url, headers=stranger)).status_code == 404
    visible = (await client.get("rooms")).json()
    assert visible[0]["hotel"]["name"] == "Маяк"


@pytest.mark.parametrize("path", ["manager/rooms", "manager/bookings"])
async def test_manager_lists_require_manager_role(client, hotel_data, path):
    assert (await client.get(path, headers=hotel_data["guest"])).status_code == 403
    invalid = await client.get(
        path, headers=hotel_data["manager"], params={"offset": 2**63}
    )
    assert invalid.status_code == 422
