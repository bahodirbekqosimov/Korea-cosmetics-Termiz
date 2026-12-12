"""TOP ball, sevimlilar va sharhlar."""

from datetime import timedelta

from conftest import API
from factories import catalog, create_product, image_bytes, register, upload_image
from sqlalchemy import insert, select

from app.core.db import SessionLocal
from app.core.timeutil import tashkent_date
from app.models import Product, ProductDailyStat
from app.services.popularity import recompute_scores


async def score(product_id: int) -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(Product.popularity_score).where(Product.id == product_id))


async def two_products(client, admin) -> tuple[int, int]:
    ids = await catalog(client, admin)
    first = await create_product(client, admin, ids["face"], ids["cosrx"], "Birinchi")
    second = await create_product(client, admin, ids["face"], ids["cosrx"], "Ikkinchi")
    return first["id"], second["id"]


async def test_likes_need_registration(client, admin, user_login):
    first, _ = await two_products(client, admin)
    token = (await user_login())["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    response = await client.post(f"{API}/products/{first}/like", headers=headers)
    assert response.status_code == 403 and response.json()["code"] == "registration_required"
    assert (await client.post(f"{API}/products/{first}/like")).status_code == 401


async def test_like_moves_product_to_top_and_back(client, admin, user_login):
    first, _ = await two_products(client, admin)
    names = lambda body: [item["name"] for item in body["items"]]  # noqa: E731
    assert names((await client.get(f"{API}/products")).json()) == ["Ikkinchi", "Birinchi"]

    headers = await register(client, user_login)
    for _ in range(2):  # takroriy like ball qo'shmaydi
        assert (
            await client.post(f"{API}/products/{first}/like", headers=headers)
        ).status_code == 204
    assert await score(first) == 2
    body = (await client.get(f"{API}/products", headers=headers)).json()
    assert names(body) == ["Birinchi", "Ikkinchi"] and body["items"][0]["is_liked"] is True

    likes = (await client.get(f"{API}/me/likes", headers=headers)).json()
    assert likes["total"] == 1 and likes["items"][0]["id"] == first
    assert (await client.delete(f"{API}/products/{first}/like", headers=headers)).status_code == 204
    assert await score(first) == 0
    assert (await client.get(f"{API}/me/likes", headers=headers)).json()["total"] == 0


async def test_view_counts_once_per_day(client, admin, user_login):
    first, _ = await two_products(client, admin)
    await client.get(f"{API}/products/{first}")  # tokensiz — hisoblanmaydi
    assert await score(first) == 0
    headers = {"Authorization": f"Bearer {(await user_login())['access_token']}"}
    for _ in range(3):
        assert (await client.get(f"{API}/products/{first}", headers=headers)).status_code == 200
    assert await score(first) == 1
    other = {"Authorization": f"Bearer {(await user_login(user_id=2002))['access_token']}"}
    await client.get(f"{API}/products/{first}", headers=other)
    assert await score(first) == 2


async def test_points_expire_after_15_days(client, admin):
    first, second = await two_products(client, admin)
    today = tashkent_date()
    rows = [
        {
            "product_id": first,
            "day": today - timedelta(days=14),
            "purchases": 1,
        },  # 5 ball, hali bor
        {"product_id": first, "day": today - timedelta(days=15), "likes": 3},  # eskirgan
        {"product_id": second, "day": today, "views": 2, "likes": 1},  # 2 + 2
    ]
    async with SessionLocal() as db:
        await db.execute(insert(ProductDailyStat), rows)
        await db.commit()
        await recompute_scores(db)
    assert (await score(first), await score(second)) == (5, 4)


async def test_reviews_flow(client, admin, user_login):
    first, _ = await two_products(client, admin)
    headers = await register(client, user_login)
    files = {"file": ("r.png", image_bytes("green"), "image/png")}
    photo = (await client.post(f"{API}/uploads/images", files=files, headers=headers)).json()["id"]

    body = {"rating": 4, "text": " Juda yaxshi ", "photo_ids": [photo]}
    response = await client.put(f"{API}/products/{first}/review", json=body, headers=headers)
    assert response.status_code == 200
    review = response.json()
    assert review["author"] == "Ali V." and review["text"] == "Juda yaxshi" and review["is_mine"]
    assert review["photos"] == [{"id": photo, "url": f"/media/images/{photo}/m.webp"}]

    other = await register(client, user_login, user_id=2002)
    await client.put(f"{API}/products/{first}/review", json={"rating": 2}, headers=other)
    detail = (await client.get(f"{API}/products/{first}")).json()
    assert detail["rating_avg"] == 3.0 and detail["rating_count"] == 2

    response = await client.put(
        f"{API}/products/{first}/review", json={"rating": 5}, headers=headers
    )
    assert response.json()["photos"] == []  # yangilashda rasm yuborilmasa — olib tashlanadi
    listing = (await client.get(f"{API}/products/{first}/reviews", headers=other)).json()
    assert listing["total"] == 2 and [r["is_mine"] for r in listing["items"]] == [True, False]

    taken = {
        "rating": 3,
        "photo_ids": [(await create_product(client, admin, 1, 1))["media"][0]["id"]],
    }
    response = await client.put(f"{API}/products/{first}/review", json=taken, headers=other)
    assert response.status_code == 422 and response.json()["code"] == "invalid_media"

    assert (await client.delete(f"{API}/products/{first}/review", headers=other)).status_code == 204
    detail = (await client.get(f"{API}/products/{first}")).json()
    assert detail["rating_avg"] == 5.0 and detail["rating_count"] == 1


async def test_review_moderation(client, admin, user_login):
    first, _ = await two_products(client, admin)
    headers = await register(client, user_login)
    review = (
        await client.put(f"{API}/products/{first}/review", json={"rating": 1}, headers=headers)
    ).json()
    assert (
        await client.post(f"{API}/admin/reviews/{review['id']}/hide", headers=admin)
    ).status_code == 204
    assert (await client.get(f"{API}/products/{first}/reviews")).json()["total"] == 0
    assert (await client.get(f"{API}/products/{first}")).json()["rating_count"] == 0
    hidden = (
        await client.get(f"{API}/admin/reviews", params={"is_hidden": True}, headers=admin)
    ).json()
    assert hidden["total"] == 1 and hidden["items"][0]["is_hidden"] is True
    await client.post(f"{API}/admin/reviews/{review['id']}/unhide", headers=admin)
    assert (await client.get(f"{API}/products/{first}")).json()["rating_avg"] == 1.0
    assert (
        await client.delete(f"{API}/admin/reviews/{review['id']}", headers=admin)
    ).status_code == 204
    assert (await client.get(f"{API}/products/{first}/reviews")).json()["total"] == 0


async def test_upload_needs_registration(client, user_login, admin):
    token = (await user_login())["access_token"]
    files = {"file": ("r.png", image_bytes("green"), "image/png")}
    response = await client.post(
        f"{API}/uploads/images", files=files, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 403
    assert await upload_image(client, admin)  # admin yuklashi ishlaydi
