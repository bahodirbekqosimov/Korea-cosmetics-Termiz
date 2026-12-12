"""Testlar uchun katalog ma'lumotlarini admin API orqali yaratish."""

import io
from types import SimpleNamespace
from typing import Any

from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import ProductVariant
from app.services.users import save_phone

API = "/api/v1"


def image_bytes(color: str = "red", size: tuple[int, int] = (640, 480), fmt: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, fmt)
    return buffer.getvalue()


async def upload_image(client: AsyncClient, admin: dict, color: str = "red") -> int:
    files = {"file": ("rasm.png", image_bytes(color), "image/png")}
    response = await client.post(f"{API}/admin/media", files=files, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create(client: AsyncClient, admin: dict, path: str, **body: Any) -> dict:
    response = await client.post(f"{API}/admin/{path}", json=body, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()


async def create_product(
    client: AsyncClient,
    admin: dict,
    category_id: int,
    brand_id: int,
    name: str = "Snail Mucin Essence",
    price: float = 189000,
    **extra: Any,
) -> dict:
    body = {
        "name": name,
        "category_id": category_id,
        "brand_id": brand_id,
        "price": price,
        "variants": extra.pop("variants", [{"stock": 5}]),
        "media_ids": extra.pop("media_ids", None) or [await upload_image(client, admin)],
        **extra,
    }
    return await create(client, admin, "products", **body)


async def catalog(client: AsyncClient, admin: dict) -> dict[str, int]:
    """Parvarish → Yuz uchun daraxti va ikki brend."""
    care = await create(client, admin, "categories", name="Parvarish")
    face = await create(client, admin, "categories", name="Yuz uchun", parent_id=care["id"])
    makeup = await create(client, admin, "categories", name="Makiyaj")
    cosrx = await create(client, admin, "brands", name="COSRX")
    missha = await create(client, admin, "brands", name="Missha")
    return {
        "care": care["id"],
        "face": face["id"],
        "makeup": makeup["id"],
        "cosrx": cosrx["id"],
        "missha": missha["id"],
    }


async def register(client: AsyncClient, user_login: Any, user_id: int = 1001) -> dict[str, str]:
    """Mijoz: Mini App orqali kiradi, botga raqam yuboradi, 2-raqam va lokatsiyani to'ldiradi."""
    token = (await user_login(user_id=user_id))["access_token"]
    profile = SimpleNamespace(
        id=user_id, first_name="Ali", last_name="Valiyev", username=None, language_code="uz"
    )
    async with SessionLocal() as db:
        await save_phone(db, profile, f"+99890{user_id:07d}")
    headers = {"Authorization": f"Bearer {token}"}
    body = {
        "full_name": "Ali Valiyev",
        "phone2": f"+99891{user_id:07d}",
        "location": {"latitude": 37.22, "longitude": 67.27},
    }
    response = await client.patch(f"{API}/me", json=body, headers=headers)
    assert response.json()["is_registered"] is True, response.text
    return headers


async def shop(client: AsyncClient, admin: dict) -> dict[str, int]:
    """Lip Tint (Yashil 3 dona, Qizil 1 dona; 50 000, chegirmagacha 60 000) va Krem (5 dona)."""
    ids = await catalog(client, admin)
    tint = await create_product(
        client, admin, ids["makeup"], ids["cosrx"], "Lip Tint", 50000, old_price=60000,
        variants=[{"color": "Yashil", "stock": 3}, {"color": "Qizil", "stock": 1}],
    )  # fmt: skip
    cream = await create_product(client, admin, ids["face"], ids["missha"], "Krem", 100000.5)
    return {
        "green": tint["variants"][0]["id"],
        "red": tint["variants"][1]["id"],
        "cream": cream["variants"][0]["id"],
        "tint_id": tint["id"],
        "cream_id": cream["id"],
    }


async def put(client: AsyncClient, headers: dict, variant_id: int, **body: Any) -> Any:
    return await client.put(f"{API}/cart/items/{variant_id}", json=body, headers=headers)


async def stock(product_id: int) -> int:
    """Mahsulotning birinchi variantidagi qoldiq."""
    stmt = select(ProductVariant.stock).where(ProductVariant.product_id == product_id)
    async with SessionLocal() as db:
        return (await db.scalars(stmt.order_by(ProductVariant.id))).first()
