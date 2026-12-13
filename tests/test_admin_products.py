"""Admin: rasm yuklash, mahsulot, rang variantlari va galereya."""

import os
from pathlib import Path

import pytest
from conftest import API
from factories import (
    catalog,
    create,
    create_product,
    image_bytes,
    put,
    register,
    shop,
    upload_image,
)
from PIL import Image

from app.core.storage import media_dir
from app.services import uploads

COLORS = [
    {"color": "Yashil", "color_hex": "#2e7d32", "stock": 10},
    {"color": "Qizil", "color_hex": "#C62828", "stock": 0},
]


def media_file(media_id: int, size: str) -> Path:
    return Path(os.environ["MEDIA_ROOT"]) / "images" / str(media_id) / f"{size}.webp"


async def test_upload_image_creates_sizes(client, admin):
    files = {"file": ("katta.jpg", image_bytes("blue", (2400, 1200), "JPEG"), "image/jpeg")}
    response = await client.post(f"{API}/admin/media", files=files, headers=admin)
    assert response.status_code == 201
    body = response.json()
    assert body["type"] == "image" and body["status"] == "ready"
    assert body["urls"]["s"] == f"/media/images/{body['id']}/s.webp"
    sizes = {name: Image.open(media_file(body["id"], name)).size for name in ("s", "m", "l")}
    assert sizes == {"s": (300, 150), "m": (800, 400), "l": (1600, 800)}
    served = await client.get(body["urls"]["m"])
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"


async def test_upload_rejects_bad_files(client, admin, monkeypatch):
    files = {"file": ("x.txt", b"bu rasm emas", "text/plain")}
    response = await client.post(f"{API}/admin/media", files=files, headers=admin)
    assert response.status_code == 415 and response.json()["code"] == "unsupported_file_type"
    monkeypatch.setattr(uploads, "MAX_IMAGE_BYTES", 100)
    files = {"file": ("r.png", image_bytes(), "image/png")}
    response = await client.post(f"{API}/admin/media", files=files, headers=admin)
    assert response.status_code == 413 and response.json()["code"] == "file_too_large"


async def test_create_product_with_colors(client, admin):
    ids = await catalog(client, admin)
    product = await create_product(
        client, admin, ids["face"], ids["cosrx"], price=89000.5, old_price=99000, variants=COLORS
    )
    assert product["price"] == 89000.5 and product["old_price"] == 99000
    assert product["discount_percent"] == 10 and product["in_stock"] is True
    assert [(v["color"], v["color_hex"], v["stock"]) for v in product["variants"]] == [
        ("Yashil", "#2E7D32", 10),
        ("Qizil", "#C62828", 0),
    ]
    assert product["variants_count"] == 2 and len(product["media"]) == 1
    assert [c["name"] for c in product["category_path"]] == ["Parvarish", "Yuz uchun"]
    assert product["image"].endswith("/s.webp") and product["is_active"] is True


@pytest.mark.parametrize(
    ("changes", "fragment"),
    [
        ({"media_ids": []}, "media_ids"),
        ({"variants": [{"stock": 1}, {"color": "Qizil", "stock": 1}]}, "rang kerak"),
        (
            {"variants": [{"color": "Qizil", "stock": 1}, {"color": "qizil", "stock": 1}]},
            "takrorlanmasin",
        ),
        ({"old_price": 189000}, "old_price"),
        ({"price": 10.555}, "price"),
        ({"category_id": 999}, "category_id"),
        ({"variants": [{"color_hex": "red", "stock": 1}]}, "color_hex"),
        ({"variants": [{"color": "Qizil"}]}, "stock: Field required"),  # soni so'ralmasa — xato
    ],
)
async def test_create_product_validation(client, admin, changes, fragment):
    ids = await catalog(client, admin)
    body = {"name": "Krem", "category_id": ids["face"], "brand_id": ids["cosrx"], "price": 189000}
    body |= {
        "variants": [{"stock": 1}],
        "media_ids": [await upload_image(client, admin)],
        **changes,
    }
    response = await client.post(f"{API}/admin/products", json=body, headers=admin)
    assert response.status_code == 422, response.text
    assert fragment in response.json()["detail"]


async def test_media_cannot_be_shared(client, admin):
    ids = await catalog(client, admin)
    first = await create_product(client, admin, ids["face"], ids["cosrx"])
    taken = first["media"][0]["id"]
    body = {"name": "Boshqa", "category_id": ids["face"], "brand_id": ids["cosrx"], "price": 1}
    body |= {"variants": [{"stock": 1}], "media_ids": [taken]}
    response = await client.post(f"{API}/admin/products", json=body, headers=admin)
    assert response.status_code == 422 and response.json()["code"] == "invalid_media"


async def test_update_product_prices(client, admin):
    ids = await catalog(client, admin)
    product = await create_product(client, admin, ids["face"], ids["cosrx"], price=100000)
    url = f"{API}/admin/products/{product['id']}"
    response = await client.patch(url, json={"old_price": 125000}, headers=admin)
    assert response.status_code == 200 and response.json()["discount_percent"] == 20
    response = await client.patch(url, json={"price": 130000}, headers=admin)
    assert response.status_code == 422  # eski narx yangi narxdan kichik bo'lib qoladi
    response = await client.patch(url, json={"price": 90000, "old_price": None}, headers=admin)
    assert response.json()["discount_percent"] == 0 and response.json()["price"] == 90000


async def test_variant_rules(client, admin):
    ids = await catalog(client, admin)
    single = await create_product(client, admin, ids["face"], ids["cosrx"])
    url = f"{API}/admin/products/{single['id']}/variants"
    response = await client.post(url, json={"color": "Qizil", "stock": 2}, headers=admin)
    assert response.status_code == 422  # rangsiz variant bor — avval unga rang berish kerak

    colored = await create_product(client, admin, ids["face"], ids["cosrx"], variants=COLORS)
    url = f"{API}/admin/products/{colored['id']}/variants"
    response = await client.post(url, json={"color": "Pushti", "stock": 3}, headers=admin)
    assert response.status_code == 201 and response.json()["variants_count"] == 3
    response = await client.post(url, json={"color": "YASHIL", "stock": 1}, headers=admin)
    assert response.status_code == 422

    detail = (await client.get(f"{API}/admin/products/{colored['id']}", headers=admin)).json()
    green, red, pink = (variant["id"] for variant in detail["variants"])

    async def patch(variant_id: int, body: dict):
        return await client.patch(f"{API}/admin/variants/{variant_id}", json=body, headers=admin)

    for variant_id in (red, pink):
        assert (await patch(variant_id, {"is_active": False})).status_code == 200
    response = await patch(green, {"is_active": False})
    assert response.status_code == 409 and response.json()["code"] == "variant_required"
    response = await patch(green, {"stock": 0})
    assert response.status_code == 200 and response.json()["in_stock"] is False


async def test_gallery_and_media_delete(client, admin):
    ids = await catalog(client, admin)
    product = await create_product(client, admin, ids["face"], ids["cosrx"], variants=COLORS)
    general = product["media"][0]["id"]
    green_image = await upload_image(client, admin, "green")
    green = product["variants"][0]["id"]
    url = f"{API}/admin/products/{product['id']}/media"
    items = [{"media_id": green_image, "variant_id": green}, {"media_id": general}]
    response = await client.put(url, json={"items": items}, headers=admin)
    assert response.status_code == 200
    assert [(m["id"], m["variant_id"]) for m in response.json()["media"]] == [
        (green_image, green),
        (general, None),
    ]
    assert response.json()["image"].startswith(f"/media/images/{general}/")  # umumiy rasm oldin

    response = await client.put(
        url, json={"items": [{"media_id": general, "variant_id": 999}]}, headers=admin
    )
    assert response.status_code == 422 and response.json()["code"] == "invalid_media"

    response = await client.put(url, json={"items": [{"media_id": green_image}]}, headers=admin)
    assert [m["id"] for m in response.json()["media"]] == [green_image]
    assert not media_file(general, "s").exists()  # galereyadan chiqqan media o'chdi

    response = await client.delete(f"{API}/admin/media/{green_image}", headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "media_required"
    spare = await upload_image(client, admin)
    assert (await client.delete(f"{API}/admin/media/{spare}", headers=admin)).status_code == 204
    assert not media_file(spare, "m").exists()


async def test_admin_products_by_ids(client, admin):
    ids = await catalog(client, admin)
    first = await create_product(client, admin, ids["face"], ids["cosrx"], "Birinchi")
    await create_product(client, admin, ids["face"], ids["cosrx"], "Ikkinchi")
    third = await create_product(client, admin, ids["face"], ids["missha"], "Uchinchi")
    params = {"ids": [first["id"], third["id"]]}
    body = (await client.get(f"{API}/admin/products", params=params, headers=admin)).json()
    assert body["total"] == 2 and {p["name"] for p in body["items"]} == {"Birinchi", "Uchinchi"}
    assert [p["stock"] for p in body["items"]] == [5, 5]  # jami qoldiq ro'yxatda
    detail = (await client.get(f"{API}/admin/products/{first['id']}", headers=admin)).json()
    assert detail["stock"] == 5


async def test_delete_product(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    tint = (await client.get(f"{API}/admin/products/{v['tint_id']}", headers=admin)).json()
    image_id = tint["media"][0]["id"]
    assert media_dir("image", image_id).exists()
    await client.post(f"{API}/products/{v['tint_id']}/like", headers=headers)
    await put(client, headers, v["green"], quantity=1)
    collection = await create(client, admin, "collections", title="Aksiya")
    url = f"{API}/admin/collections/{collection['id']}/products"
    await client.put(url, json={"product_ids": [v["tint_id"]]}, headers=admin)
    banner_image = await upload_image(client, admin, "blue")
    await create(
        client, admin, "banners", image_id=banner_image, link_type="product", link_id=v["tint_id"]
    )

    assert (
        await client.delete(f"{API}/admin/products/{v['tint_id']}", headers=admin)
    ).status_code == 204
    assert (
        await client.get(f"{API}/admin/products/{v['tint_id']}", headers=admin)
    ).status_code == 404
    assert not media_dir("image", image_id).exists()  # rasm fayllari ham o'chdi
    banner = (await client.get(f"{API}/admin/banners", headers=admin)).json()[0]
    assert (banner["link_type"], banner["link_id"]) == ("none", None)
    assert (await client.get(f"{API}/admin/collections", headers=admin)).json()[0][
        "product_ids"
    ] == []
    assert (await client.get(f"{API}/cart", headers=headers)).json()["items"] == []

    await put(client, headers, v["cream"], quantity=1)
    await client.post(f"{API}/orders", json={}, headers=headers)
    response = await client.delete(f"{API}/admin/products/{v['cream_id']}", headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "has_orders"
