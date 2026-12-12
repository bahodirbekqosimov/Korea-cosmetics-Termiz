"""Admin: kategoriyalar va brendlar (faqat admin)."""

from fastapi import APIRouter

from app.api.deps import AdminStaff, DbSession
from app.schemas.catalog import (
    AdminBrandOut,
    BrandIn,
    BrandPatch,
    CategoryIn,
    CategoryOut,
    CategoryPatch,
)
from app.services import catalog

router = APIRouter(tags=["Admin: katalog"])


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(_: AdminStaff, db: DbSession) -> list[CategoryOut]:
    return [CategoryOut.model_validate(c) for c in await catalog.list_categories(db)]


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def create_category(body: CategoryIn, admin: AdminStaff, db: DbSession) -> CategoryOut:
    return CategoryOut.model_validate(await catalog.create_category(db, body, admin.id))


@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int, body: CategoryPatch, admin: AdminStaff, db: DbSession
) -> CategoryOut:
    changes = body.model_dump(exclude_unset=True)
    category = await catalog.update_category(db, category_id, changes, admin.id)
    return CategoryOut.model_validate(category)


@router.delete("/categories/{category_id}", status_code=204)
async def delete_category(category_id: int, admin: AdminStaff, db: DbSession) -> None:
    await catalog.delete_category(db, category_id, admin.id)


@router.get("/brands", response_model=list[AdminBrandOut])
async def list_brands(_: AdminStaff, db: DbSession) -> list[AdminBrandOut]:
    return [AdminBrandOut.model_validate(b) for b in await catalog.list_brands(db, False)]


@router.post("/brands", response_model=AdminBrandOut, status_code=201)
async def create_brand(body: BrandIn, admin: AdminStaff, db: DbSession) -> AdminBrandOut:
    return AdminBrandOut.model_validate(await catalog.create_brand(db, body, admin.id))


@router.patch("/brands/{brand_id}", response_model=AdminBrandOut)
async def update_brand(
    brand_id: int, body: BrandPatch, admin: AdminStaff, db: DbSession
) -> AdminBrandOut:
    changes = body.model_dump(exclude_unset=True)
    return AdminBrandOut.model_validate(await catalog.update_brand(db, brand_id, changes, admin.id))


@router.delete("/brands/{brand_id}", status_code=204)
async def delete_brand(brand_id: int, admin: AdminStaff, db: DbSession) -> None:
    await catalog.delete_brand(db, brand_id, admin.id)
