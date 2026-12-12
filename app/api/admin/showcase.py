"""Admin: to'plamlar, bannerlar (faqat admin) va sharhlar moderatsiyasi (admin, operator)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminStaff, CurrentStaff, DbSession
from app.schemas.common import Page
from app.schemas.engagement import (
    AdminBannerOut,
    AdminCollectionOut,
    AdminReviewFilter,
    AdminReviewOut,
    BannerIn,
    BannerPatch,
    CollectionIn,
    CollectionPatch,
    CollectionProductsIn,
)
from app.services import home, reviews

router = APIRouter(tags=["Admin: vitrina va sharhlar"])


@router.get("/collections", response_model=list[AdminCollectionOut])
async def list_collections(_: AdminStaff, db: DbSession) -> list[AdminCollectionOut]:
    return await home.list_collections(db)


@router.post("/collections", response_model=AdminCollectionOut, status_code=201)
async def create_collection(
    body: CollectionIn, admin: AdminStaff, db: DbSession
) -> AdminCollectionOut:
    return await home.save_collection(db, None, body.model_dump(), admin.id)


@router.patch("/collections/{collection_id}", response_model=AdminCollectionOut)
async def update_collection(
    collection_id: int, body: CollectionPatch, admin: AdminStaff, db: DbSession
) -> AdminCollectionOut:
    changes = body.model_dump(exclude_unset=True)
    return await home.save_collection(db, collection_id, changes, admin.id)


@router.put("/collections/{collection_id}/products", response_model=AdminCollectionOut)
async def set_collection_products(
    collection_id: int, body: CollectionProductsIn, admin: AdminStaff, db: DbSession
) -> AdminCollectionOut:
    return await home.set_collection_products(db, collection_id, body.product_ids, admin.id)


@router.delete("/collections/{collection_id}", status_code=204)
async def delete_collection(collection_id: int, admin: AdminStaff, db: DbSession) -> None:
    await home.delete_collection(db, collection_id, admin.id)


@router.get("/banners", response_model=list[AdminBannerOut])
async def list_banners(_: AdminStaff, db: DbSession) -> list[AdminBannerOut]:
    return [AdminBannerOut.model_validate(b) for b in await home.list_banners(db)]


@router.post("/banners", response_model=AdminBannerOut, status_code=201)
async def create_banner(body: BannerIn, admin: AdminStaff, db: DbSession) -> AdminBannerOut:
    return AdminBannerOut.model_validate(
        await home.save_banner(db, None, body.model_dump(), admin.id)
    )


@router.patch("/banners/{banner_id}", response_model=AdminBannerOut)
async def update_banner(
    banner_id: int, body: BannerPatch, admin: AdminStaff, db: DbSession
) -> AdminBannerOut:
    changes = body.model_dump(exclude_unset=True)
    return AdminBannerOut.model_validate(await home.save_banner(db, banner_id, changes, admin.id))


@router.delete("/banners/{banner_id}", status_code=204)
async def delete_banner(banner_id: int, admin: AdminStaff, db: DbSession) -> None:
    await home.delete_banner(db, banner_id, admin.id)


@router.get("/reviews", response_model=Page[AdminReviewOut])
async def list_reviews(
    filters: Annotated[AdminReviewFilter, Query()], _: CurrentStaff, db: DbSession
) -> Page[AdminReviewOut]:
    items, total = await reviews.admin_reviews(db, filters)
    return Page(items=items, total=total)


@router.post("/reviews/{review_id}/hide", status_code=204)
async def hide_review(review_id: int, staff: CurrentStaff, db: DbSession) -> None:
    await reviews.moderate(db, review_id, True, staff.id)


@router.post("/reviews/{review_id}/unhide", status_code=204)
async def unhide_review(review_id: int, staff: CurrentStaff, db: DbSession) -> None:
    await reviews.moderate(db, review_id, False, staff.id)


@router.delete("/reviews/{review_id}", status_code=204)
async def delete_review(review_id: int, staff: CurrentStaff, db: DbSession) -> None:
    await reviews.moderate(db, review_id, None, staff.id)
