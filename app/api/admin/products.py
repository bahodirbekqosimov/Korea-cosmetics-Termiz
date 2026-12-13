"""Admin: media yuklash, mahsulotlar, rang variantlari va galereya (faqat admin)."""

from typing import Annotated

from fastapi import APIRouter, Query, UploadFile

from app.api.deps import AdminStaff, DbSession
from app.schemas.common import Page
from app.schemas.products import (
    AdminProduct,
    AdminProductFilter,
    AdminProductRow,
    GalleryIn,
    MediaOut,
    ProductIn,
    ProductPatch,
    VariantIn,
    VariantPatch,
)
from app.services import media, products, uploads

router = APIRouter(tags=["Admin: mahsulotlar"])


@router.post("/media", response_model=MediaOut, status_code=201)
async def upload_media(file: UploadFile, admin: AdminStaff, db: DbSession) -> MediaOut:
    """Rasm (darhol tayyor) yoki video (navbatga; holati — GET /admin/media/{id})."""
    return media.media_out(await uploads.upload(db, file, admin.id, allow_video=True))


@router.get("/media/{media_id}", response_model=MediaOut)
async def get_media(media_id: int, _: AdminStaff, db: DbSession) -> MediaOut:
    """Video holatini kuzatish: pending → processing → ready (yoki failed)."""
    return media.media_out(await media.get_media(db, media_id))


@router.delete("/media/{media_id}", status_code=204)
async def delete_media(media_id: int, admin: AdminStaff, db: DbSession) -> None:
    await media.delete_media(db, media_id, admin.id)


@router.get("/products", response_model=Page[AdminProductRow])
async def list_products(
    filters: Annotated[AdminProductFilter, Query()], _: AdminStaff, db: DbSession
) -> Page[AdminProductRow]:
    items, total = await products.list_admin_products(db, filters)
    return Page(items=items, total=total)


@router.post("/products", response_model=AdminProduct, status_code=201)
async def create_product(body: ProductIn, admin: AdminStaff, db: DbSession) -> AdminProduct:
    product_id = await products.create_product(db, body, admin.id)
    return await products.get_admin_product(db, product_id)


@router.get("/products/{product_id}", response_model=AdminProduct)
async def get_product(product_id: int, _: AdminStaff, db: DbSession) -> AdminProduct:
    return await products.get_admin_product(db, product_id)


@router.patch("/products/{product_id}", response_model=AdminProduct)
async def update_product(
    product_id: int, body: ProductPatch, admin: AdminStaff, db: DbSession
) -> AdminProduct:
    await products.update_product(db, product_id, body.model_dump(exclude_unset=True), admin.id)
    return await products.get_admin_product(db, product_id)


@router.delete("/products/{product_id}", status_code=204)
async def delete_product(product_id: int, admin: AdminStaff, db: DbSession) -> None:
    """Faqat buyurtma qilinmagan mahsulot (rasm va video fayllari bilan); aks holda 409
    `has_orders` — unda `is_active: false` qiling."""
    await products.delete_product(db, product_id, admin.id)


@router.post("/products/{product_id}/variants", response_model=AdminProduct, status_code=201)
async def add_variant(
    product_id: int, body: VariantIn, admin: AdminStaff, db: DbSession
) -> AdminProduct:
    await products.add_variant(db, product_id, body, admin.id)
    return await products.get_admin_product(db, product_id)


@router.patch("/variants/{variant_id}", response_model=AdminProduct)
async def update_variant(
    variant_id: int, body: VariantPatch, admin: AdminStaff, db: DbSession
) -> AdminProduct:
    changes = body.model_dump(exclude_unset=True)
    product_id = await products.update_variant(db, variant_id, changes, admin.id)
    return await products.get_admin_product(db, product_id)


@router.put("/products/{product_id}/media", response_model=AdminProduct)
async def set_gallery(
    product_id: int, body: GalleryIn, admin: AdminStaff, db: DbSession
) -> AdminProduct:
    await media.set_gallery(db, product_id, body.items, admin.id)
    return await products.get_admin_product(db, product_id)
