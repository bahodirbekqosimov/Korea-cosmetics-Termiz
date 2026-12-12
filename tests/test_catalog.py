"""Mijoz katalogi: ko'rinish, filtrlar, saralash, qidiruv, mahsulot sahifasi."""

import pytest
from conftest import API
from factories import catalog, create_product, upload_image


async def seed(client, admin) -> dict:
    ids = await catalog(client, admin)
    products = {
        "snail": await create_product(
            client, admin, ids["face"], ids["cosrx"], "Snail Mucin Essence", 189000,
            old_price=210000,
        ),
        "cream": await create_product(
            client, admin, ids["face"], ids["missha"], "Крем для лица Тайм", 99000.5,
            variants=[{"stock": 0}],
        ),
        "tint": await create_product(
            client, admin, ids["makeup"], ids["cosrx"], "Lip Tint Go'zallik", 59000,
            variants=[{"color": "Yashil", "stock": 3}, {"color": "Qizil", "stock": 1}],
        ),
    }  # fmt: skip
    return {**ids, **{name: product["id"] for name, product in products.items()}}


async def names(client, **params) -> list[str]:
    response = await client.get(f"{API}/products", params=params)
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


async def test_list_shows_visible_products_with_stock_first(client, admin):
    ids = await seed(client, admin)
    body = (await client.get(f"{API}/products")).json()
    assert body["total"] == 3
    assert [i["id"] for i in body["items"]] == [ids["tint"], ids["snail"], ids["cream"]]
    card = next(i for i in body["items"] if i["id"] == ids["snail"])
    assert card["brand"] == {"id": ids["cosrx"], "name": "COSRX"}
    assert card["price"] == 189000 and card["discount_percent"] == 10 and card["is_new"] is True

    await client.patch(
        f"{API}/admin/products/{ids['tint']}", json={"is_active": False}, headers=admin
    )
    await client.patch(
        f"{API}/admin/brands/{ids['missha']}", json={"is_active": False}, headers=admin
    )
    assert await names(client) == ["Snail Mucin Essence"]
    await client.patch(
        f"{API}/admin/categories/{ids['care']}", json={"is_active": False}, headers=admin
    )
    assert await names(client) == []


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"category_id": "care"}, ["Snail Mucin Essence", "Крем для лица Тайм"]),
        ({"brand_ids": ["cosrx"]}, ["Lip Tint Go'zallik", "Snail Mucin Essence"]),
        ({"price_min": 60000, "price_max": 190000}, ["Snail Mucin Essence", "Крем для лица Тайм"]),
        ({"discount_min": 1}, ["Snail Mucin Essence"]),
        ({"in_stock": "true", "sort": "price_asc"}, ["Lip Tint Go'zallik", "Snail Mucin Essence"]),
        (
            {"sort": "price_desc"},
            ["Snail Mucin Essence", "Lip Tint Go'zallik", "Крем для лица Тайм"],
        ),
        ({"sort": "name_asc"}, ["Lip Tint Go'zallik", "Snail Mucin Essence", "Крем для лица Тайм"]),
        ({"q": "snail"}, ["Snail Mucin Essence"]),
        ({"q": "крем тайм"}, ["Крем для лица Тайм"]),
        ({"q": "krem"}, ["Крем для лица Тайм"]),
        ({"q": "gozallik"}, ["Lip Tint Go'zallik"]),
        ({"q": "snial mucin"}, ["Snail Mucin Essence"]),
        ({"q": "cosrx", "sort": "name_desc"}, ["Snail Mucin Essence", "Lip Tint Go'zallik"]),
        ({"q": "косркс", "sort": "name_desc"}, ["Snail Mucin Essence", "Lip Tint Go'zallik"]),
    ],
)
async def test_filters_sorting_and_search(client, admin, params, expected):
    ids = await seed(client, admin)
    resolved = {}
    for key, value in params.items():
        if key == "category_id":
            value = ids[value]
        elif key == "brand_ids":
            value = [ids[name] for name in value]
        resolved[key] = value
    assert await names(client, **resolved) == expected


async def test_pagination(client, admin):
    await seed(client, admin)
    body = (await client.get(f"{API}/products", params={"limit": 2, "offset": 2})).json()
    assert body["total"] == 3 and len(body["items"]) == 1
    response = await client.get(f"{API}/products", params={"limit": 101})
    assert response.status_code == 422


async def test_product_detail_and_variant_media(client, admin):
    ids = await seed(client, admin)
    tint = (await client.get(f"{API}/admin/products/{ids['tint']}", headers=admin)).json()
    green, red = (v["id"] for v in tint["variants"])
    red_image = await upload_image(client, admin, "red")
    items = [{"media_id": tint["media"][0]["id"]}, {"media_id": red_image, "variant_id": red}]
    await client.put(
        f"{API}/admin/products/{ids['tint']}/media", json={"items": items}, headers=admin
    )

    detail = (await client.get(f"{API}/products/{ids['tint']}")).json()
    assert [c["name"] for c in detail["category_path"]] == ["Makiyaj"]
    assert [(v["color"], v["stock"]) for v in detail["variants"]] == [("Yashil", 3), ("Qizil", 1)]
    assert [m["variant_id"] for m in detail["media"]] == [None, red]
    assert "is_active" not in detail["variants"][0]

    await client.patch(f"{API}/admin/variants/{red}", json={"is_active": False}, headers=admin)
    detail = (await client.get(f"{API}/products/{ids['tint']}")).json()
    assert [v["id"] for v in detail["variants"]] == [green]
    assert [m["variant_id"] for m in detail["media"]] == [None]  # nofaol rang rasmi ko'rinmaydi

    await client.patch(
        f"{API}/admin/products/{ids['tint']}", json={"is_active": False}, headers=admin
    )
    response = await client.get(f"{API}/products/{ids['tint']}")
    assert response.status_code == 404 and response.json()["code"] == "not_found"


async def test_similar_and_filter_panel(client, admin):
    ids = await seed(client, admin)
    similar = (await client.get(f"{API}/products/{ids['snail']}/similar")).json()
    assert [p["id"] for p in similar] == [ids["cream"]]

    panel = (
        await client.get(f"{API}/products/filters", params={"category_id": ids["care"]})
    ).json()
    assert panel["price_min"] == 99000.5 and panel["price_max"] == 189000
    assert [b["name"] for b in panel["brands"]] == ["COSRX", "Missha"]
    empty = (await client.get(f"{API}/products/filters", params={"q": "yoq-narsa"})).json()
    assert empty == {"price_min": None, "price_max": None, "brands": []}


async def test_card_colors_and_default_variant(client, admin):
    ids = await catalog(client, admin)
    variants = [
        {"color": "Qizil", "color_hex": "#c62828", "stock": 0},
        {"color": "Pushti", "color_hex": "#EC407A", "stock": 2},
        {"color": "Yashil", "color_hex": "#2E7D32", "stock": 5},
    ]
    tint = await create_product(
        client, admin, ids["makeup"], ids["cosrx"], "Water Tint", 59000, variants=variants
    )
    plain = await create_product(client, admin, ids["face"], ids["missha"], "Krem")
    cards = {c["id"]: c for c in (await client.get(f"{API}/products")).json()["items"]}
    assert cards[tint["id"]]["colors"] == ["#C62828", "#EC407A", "#2E7D32"]
    assert cards[tint["id"]]["stock"] == 7 and cards[plain["id"]]["stock"] == 5
    assert cards[tint["id"]]["default_variant_id"] == tint["variants"][1]["id"]  # birinchi mavjud
    assert cards[plain["id"]]["colors"] == []
    assert cards[plain["id"]]["default_variant_id"] == plain["variants"][0]["id"]
    detail = (await client.get(f"{API}/products/{tint['id']}")).json()
    assert detail["default_variant_id"] == tint["variants"][1]["id"] and len(detail["colors"]) == 3
    assert detail["stock"] == 7  # 0 + 2 + 5
