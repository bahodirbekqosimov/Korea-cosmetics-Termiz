"""Savat, buyurtma, holatlar, qoldiq, bot xabarlari va admin buyurtmalar."""

from types import SimpleNamespace

from conftest import API
from factories import put, register, shop, stock

from app.core.db import SessionLocal
from app.models import Product
from app.services.users import save_delivery_location


async def test_cart(client, admin, user_login):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    assert (await put(client, headers, v["green"], quantity=2)).status_code == 200
    response = await put(client, headers, v["red"], quantity=2)
    assert response.status_code == 409 and response.json()["code"] == "insufficient_stock"
    await put(client, headers, v["red"])  # miqdorsiz — 1 dona
    body = (await put(client, headers, v["cream"], quantity=1, is_selected=False)).json()
    assert [(i["color"], i["quantity"]) for i in body["items"]] == [
        ("Yashil", 2),
        ("Qizil", 1),
        (None, 1),
    ]
    assert body["summary"] == {
        "selected_qty": 3,
        "items_total": 180000,
        "discount": 30000,
        "total": 150000,
    }

    body = (
        await client.post(f"{API}/cart/select", json={"is_selected": True}, headers=headers)
    ).json()
    assert body["summary"]["total"] == 250000.5
    await client.patch(
        f"{API}/admin/products/{v['cream_id']}", json={"is_active": False}, headers=admin
    )
    body = (await client.get(f"{API}/cart", headers=headers)).json()
    assert body["items"][2]["available_qty"] == 0 and body["summary"]["total"] == 150000
    body = (
        await put(client, headers, v["cream"], quantity=0)
    ).json()  # nofaolni ham o'chirsa bo'ladi
    assert len(body["items"]) == 2
    response = await client.delete(
        f"{API}/cart/items", params={"variant_ids": [v["red"]]}, headers=headers
    )
    assert [i["variant_id"] for i in response.json()["items"]] == [v["green"]]


async def test_order_lifecycle(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    await put(client, headers, v["green"], quantity=2)
    await put(client, headers, v["cream"], quantity=1, is_selected=False)
    response = await client.post(f"{API}/orders", json={"comment": "3-qavat"}, headers=headers)
    assert response.status_code == 201
    order = response.json()
    assert order["id"] == 1001 and order["status"] == "new" and order["total"] == 100000
    assert order["full_name"] == "Ali Valiyev" and order["phone2"] == "+998910001001"
    assert order["location"] == {"latitude": 37.22, "longitude": 67.27}
    assert order["items"][0]["color"] == "Yashil" and order["items"][0]["image"]
    assert await stock(v["tint_id"]) == 1  # 3 − 2
    cart = (await client.get(f"{API}/cart", headers=headers)).json()
    assert [i["variant_id"] for i in cart["items"]] == [v["cream"]]  # tanlanmagan qoldi
    assert messages.await_args.args[0] == -100 and "#1001" in messages.await_args.args[1]

    url = f"{API}/admin/orders/1001/status"
    response = await client.post(
        url, json={"status": "delivered", "payment_method": "cash"}, headers=admin
    )
    assert response.status_code == 409 and response.json()["code"] == "invalid_transition"
    for status in ("confirmed", "delivering"):
        response = await client.post(
            url, json={"status": status, "courier_name": "Bobur"}, headers=admin
        )
        assert response.status_code == 200 and response.json()["status"] == status
    response = await client.post(url, json={"status": "delivered"}, headers=admin)
    assert response.status_code == 422  # to'lov usuli majburiy
    response = await client.post(
        url, json={"status": "delivered", "payment_method": "card"}, headers=admin
    )
    body = response.json()
    assert (
        body["paid_amount"] == 100000 and body["courier_name"] == "Bobur" and body["delivered_at"]
    )
    assert messages.await_args.args[1].startswith("🎉 #1001")
    async with SessionLocal() as db:
        assert (await db.get(Product, v["tint_id"])).popularity_score == 5  # sotib olish +5

    mine = (await client.get(f"{API}/orders", headers=headers)).json()
    assert mine["total"] == 1 and mine["items"][0]["items_count"] == 1
    dashboard = (await client.get(f"{API}/admin/dashboard", headers=admin)).json()
    assert dashboard["today_revenue"] == 100000 and dashboard["today_orders"] == 1


async def test_cancellation_returns_stock(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    await put(client, headers, v["green"], quantity=3)
    order = (await client.post(f"{API}/orders", json={}, headers=headers)).json()
    assert await stock(v["tint_id"]) == 0
    response = await client.post(
        f"{API}/orders/{order['id']}/cancel", json={"reason": "Adashdim"}, headers=headers
    )
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    assert await stock(v["tint_id"]) == 3
    assert "bekor qildi" in messages.await_args.args[1]

    await put(client, headers, v["green"], quantity=1)
    second = (await client.post(f"{API}/orders", json={}, headers=headers)).json()
    await client.post(
        f"{API}/admin/orders/{second['id']}/status", json={"status": "confirmed"}, headers=admin
    )
    response = await client.post(f"{API}/orders/{second['id']}/cancel", json={}, headers=headers)
    assert response.status_code == 409  # tasdiqlangandan keyin — faqat operator
    url = f"{API}/admin/orders/{second['id']}/status"
    assert (await client.post(url, json={"status": "cancelled"}, headers=admin)).status_code == 422
    response = await client.post(
        url, json={"status": "cancelled", "reason": "Mijoz rad etdi"}, headers=admin
    )
    assert response.json()["cancelled_by"] == "staff" and await stock(v["tint_id"]) == 3


async def test_order_guards(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    response = await client.post(f"{API}/orders", json={}, headers=headers)
    assert response.status_code == 409 and response.json()["code"] == "cart_empty"
    for _ in range(2):
        await put(client, headers, v["cream"], quantity=1)
        assert (await client.post(f"{API}/orders", json={}, headers=headers)).status_code == 201
    await put(client, headers, v["red"], quantity=1)
    response = await client.post(f"{API}/orders", json={}, headers=headers)
    assert response.status_code == 409 and response.json()["code"] == "too_many_active_orders"

    other = await register(client, user_login, user_id=2002)
    await put(client, other, v["red"], quantity=1)
    await client.patch(f"{API}/admin/variants/{v['red']}", json={"stock": 0}, headers=admin)
    response = await client.post(f"{API}/orders", json={}, headers=other)
    assert response.status_code == 409 and "Lip Tint (Qizil): 0 dona" in response.json()["detail"]
    assert (await client.get(f"{API}/orders/1001", headers=other)).status_code == 404


async def test_admin_orders_and_users(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    await put(client, headers, v["green"], quantity=1)
    await client.post(f"{API}/orders", json={}, headers=headers)
    found = (await client.get(f"{API}/admin/orders", params={"q": "#1001"}, headers=admin)).json()
    assert found["total"] == 1 and found["items"][0]["user_id"] == 1
    by_phone = (
        await client.get(
            f"{API}/admin/orders", params={"q": "910001001", "status": "new"}, headers=admin
        )
    ).json()
    assert by_phone["total"] == 1
    note = await client.patch(
        f"{API}/admin/orders/1001", json={"staff_note": "2 marta qo'ng'iroq"}, headers=admin
    )
    assert note.json()["staff_note"] == "2 marta qo'ng'iroq"

    users = (await client.get(f"{API}/admin/users", params={"q": "Ali"}, headers=admin)).json()
    assert users["total"] == 1 and users["items"][0]["orders_count"] == 1
    blocked = await client.post(f"{API}/admin/users/1/block", headers=admin)
    assert blocked.json()["is_blocked"] is True
    assert (await client.get(f"{API}/cart", headers=headers)).status_code == 403
    await client.post(f"{API}/admin/users/1/unblock", headers=admin)
    assert (await client.get(f"{API}/cart", headers=headers)).status_code == 200


async def test_order_to_new_location(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    await put(client, headers, v["cream"], quantity=1)
    response = await client.post(f"{API}/orders", json={"new_location": True}, headers=headers)
    assert response.status_code == 409 and response.json()["code"] == "location_required"

    tg = SimpleNamespace(
        id=1001, first_name="Ali", last_name=None, username=None, language_code="uz"
    )
    async with SessionLocal() as db:
        await save_delivery_location(db, tg, 37.25, 67.3)
    me = (await client.get(f"{API}/me", headers=headers)).json()
    assert me["delivery_location"]["latitude"] == 37.25 and me["delivery_location"]["sent_at"]
    order = (
        await client.post(f"{API}/orders", json={"new_location": True}, headers=headers)
    ).json()
    assert order["location"] == {"latitude": 37.25, "longitude": 67.3}
    me = (await client.get(f"{API}/me", headers=headers)).json()
    assert me["delivery_location"] is None and me["location"] == {
        "latitude": 37.22,
        "longitude": 67.27,
    }

    await put(client, headers, v["green"], quantity=1)
    order = (await client.post(f"{API}/orders", json={}, headers=headers)).json()
    assert order["location"] == {"latitude": 37.22, "longitude": 67.27}  # ro'yxatdagi manzil
    assert "37.22,67.27" in messages.await_args.args[1]  # guruhga to'g'ri xarita havolasi


async def test_purchased_products_and_cancel_reasons(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    assert (await client.get(f"{API}/me/purchased", headers=headers)).json() == {
        "items": [], "total": 0,
    }  # fmt: skip
    await put(client, headers, v["green"], quantity=1)
    await put(client, headers, v["cream"], quantity=1)
    order = (await client.post(f"{API}/orders", json={}, headers=headers)).json()
    url = f"{API}/admin/orders/{order['id']}/status"
    for status in ("confirmed", "delivering"):
        await client.post(url, json={"status": status}, headers=admin)
    await client.post(url, json={"status": "delivered", "payment_method": "cash"}, headers=admin)
    await put(client, headers, v["red"], quantity=1)
    await client.post(f"{API}/orders", json={}, headers=headers)  # yetkazilmagan — kirmaydi
    bought = (await client.get(f"{API}/me/purchased", headers=headers)).json()
    assert bought["total"] == 2 and {p["name"] for p in bought["items"]} == {"Lip Tint", "Krem"}

    reasons = (await client.get(f"{API}/admin/cancel-reasons", headers=admin)).json()
    assert reasons[0] == "Masofa uzoq" and len(reasons) == 5
