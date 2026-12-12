"""Hisobotlar (sotuv, TOP mahsulotlar, qoldiq), audit jurnali va qidiruv tarixi."""

from conftest import API, bearer
from factories import catalog, put, register, shop

from app.core.timeutil import tashkent_date
from app.models import Role


async def order(client, headers, variant_id: int, quantity: int = 1) -> int:
    await put(client, headers, variant_id, quantity=quantity)
    response = await client.post(f"{API}/orders", json={}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def set_status(client, admin, order_id: int, *statuses: str, **body) -> None:
    for status in statuses:
        url = f"{API}/admin/orders/{order_id}/status"
        response = await client.post(url, json={"status": status, **body}, headers=admin)
        assert response.status_code == 200, response.text


async def test_sales_top_products_and_stock(client, admin, user_login, messages, staff_token):
    v = await shop(client, admin)
    ali, vali = await register(client, user_login), await register(client, user_login, 2002)
    await put(client, ali, v["cream"], quantity=1)
    first = await order(client, ali, v["green"], 2)  # 2 × 50 000 + 100 000,5
    second = await order(client, vali, v["green"])
    third = await order(client, vali, v["red"])
    await set_status(client, admin, first, "confirmed", "delivering")
    await set_status(client, admin, first, "delivered", payment_method="cash")
    await set_status(client, admin, second, "confirmed", "delivering")
    await set_status(client, admin, second, "delivered", payment_method="card")
    await set_status(client, admin, third, "cancelled", reason="Mijoz rad etdi")

    report = (await client.get(f"{API}/admin/reports/sales", headers=admin)).json()
    assert report["orders"] == {
        "total": 3, "new": 0, "confirmed": 0, "delivering": 0, "delivered": 2, "cancelled": 1,
    }  # fmt: skip
    assert (report["revenue"], report["cash"], report["card"]) == (250000.5, 200000.5, 50000)
    assert (report["delivered"], report["items_sold"], report["average_check"]) == (2, 4, 125000.25)
    today = tashkent_date().isoformat()
    assert len(report["days"]) == 30 and report["date_to"] == today
    assert report["days"][-1] == {"day": today, "orders": 3, "delivered": 2, "revenue": 250000.5}

    top = (await client.get(f"{API}/admin/reports/products", headers=admin)).json()
    assert [(p["name"], p["quantity"], p["orders"], p["revenue"]) for p in top] == [
        ("Lip Tint", 3, 2, 150000),
        ("Krem", 1, 1, 100000.5),
    ]
    low = (await client.get(f"{API}/admin/reports/stock", headers=admin)).json()
    assert low["total"] == 2  # Yashil 0, Qizil 1 (bekor qilingan buyurtmadan qaytdi); Krem 4
    assert [(row["color"], row["stock"]) for row in low["items"]] == [("Yashil", 0), ("Qizil", 1)]

    url = f"{API}/admin/reports/sales"
    past = await client.get(url, params={"from": "2020-01-01", "to": "2020-01-31"}, headers=admin)
    assert past.json()["orders"]["total"] == 0 and len(past.json()["days"]) == 31
    for wrong in (
        {"from": "2026-02-01", "to": "2026-01-01"},
        {"from": "2024-01-01", "to": "2025-12-31"},
    ):
        response = await client.get(url, params=wrong, headers=admin)
        assert response.status_code == 422 and response.json()["code"] == "validation_error"
    operator = bearer(await staff_token("operator", Role.operator))
    assert (await client.get(url, headers=operator)).status_code == 403


async def test_audit_log(client, admin):
    ids = await catalog(client, admin)
    await client.patch(
        f"{API}/admin/brands/{ids['cosrx']}", json={"name": "COSRX Korea"}, headers=admin
    )
    url = f"{API}/admin/audit"
    brands = (await client.get(url, params={"entity": "brand"}, headers=admin)).json()
    assert brands["total"] == 3
    latest = brands["items"][0]
    assert (latest["action"], latest["entity_id"], latest["details"]) == (
        "brand.update", ids["cosrx"], {"fields": ["name"]},
    )  # fmt: skip
    assert latest["staff"]["username"] == "boss"
    one = await client.get(
        url, params={"entity": "brand", "entity_id": ids["cosrx"]}, headers=admin
    )
    assert one.json()["total"] == 2
    staff = (await client.get(url, params={"entity": "staff"}, headers=admin)).json()
    assert staff["items"][0]["staff"] is None  # birinchi admin buyruq qatoridan yaratilgan
    today = tashkent_date().isoformat()
    everything = (await client.get(url, headers=admin)).json()["total"]
    assert (await client.get(url, params={"from": today}, headers=admin)).json()[
        "total"
    ] == everything
    assert (await client.get(url, params={"to": "2020-01-01"}, headers=admin)).json()["total"] == 0


async def test_search_history(client, admin, user_login):
    await shop(client, admin)
    headers = bearer((await user_login())["access_token"])
    for query in ("krem", "  Lip   tint ", "krem", "yo'q narsa", "k"):
        await client.get(f"{API}/products", params={"q": query}, headers=headers)
    await client.get(f"{API}/products", params={"q": "cosrx", "offset": 20}, headers=headers)
    await client.get(f"{API}/products", params={"q": "missha"})  # tokensiz — yozilmaydi

    mine = await client.get(f"{API}/me/searches", headers=headers)
    assert mine.json() == ["yo'q narsa", "krem", "Lip tint"]
    report = (await client.get(f"{API}/admin/reports/searches", headers=admin)).json()
    assert report["top"][0] == {"query": "krem", "count": 2} and len(report["top"]) == 3
    assert report["not_found"] == [{"query": "yoq narsa", "count": 1}]
    assert (await client.delete(f"{API}/me/searches", headers=headers)).status_code == 204
    assert (await client.get(f"{API}/me/searches", headers=headers)).json() == []
    assert (await client.get(f"{API}/me/searches")).status_code == 401
