"""Mijoz: home, to'plamlar, sevimlilar, sharhlar va sharh rasmi."""

from typing import Annotated

from fastapi import APIRouter, Query, UploadFile

from app.api.deps import CurrentUser, DbSession, OptionalUser, RegisteredUser
from app.core.redis import rate_limit
from app.schemas.common import Page, Pagination
from app.schemas.engagement import CollectionOut, HomeOut, ReviewIn, ReviewOut
from app.schemas.products import MediaOut, ProductCard
from app.services import home, likes, media, reviews, uploads

router = APIRouter(tags=["Mijoz: home, sevimlilar, sharhlar"])
Paging = Annotated[Pagination, Query()]


@router.get("/home", response_model=HomeOut)
async def get_home(user: OptionalUser, db: DbSession) -> HomeOut:
    """Bannerlar va to'plamlar. TOP ro'yxati — `GET /products?sort=top`."""
    return await home.home(db, user and user.id)


@router.get("/collections/{collection_id}", response_model=CollectionOut)
async def collection(collection_id: int, db: DbSession) -> CollectionOut:
    """Mahsulotlari — `GET /products?collection_id=...`."""
    return await home.live_collection(db, collection_id)


@router.post("/products/{product_id}/like", status_code=204)
async def like(product_id: int, user: RegisteredUser, db: DbSession) -> None:
    await likes.like(db, user, product_id)


@router.delete("/products/{product_id}/like", status_code=204)
async def unlike(product_id: int, user: RegisteredUser, db: DbSession) -> None:
    await likes.unlike(db, user, product_id)


@router.get("/me/likes", response_model=Page[ProductCard])
async def my_likes(page: Paging, user: RegisteredUser, db: DbSession) -> Page[ProductCard]:
    items, total = await likes.list_likes(db, user, page)
    return Page(items=items, total=total)


@router.get("/me/purchased", response_model=Page[ProductCard])
async def my_purchases(page: Paging, user: CurrentUser, db: DbSession) -> Page[ProductCard]:
    """ "Xaridlarim": yetkazilgan buyurtmalardagi mahsulotlar, oxirgisi birinchi."""
    items, total = await likes.list_purchased(db, user, page)
    return Page(items=items, total=total)


@router.get("/products/{product_id}/reviews", response_model=Page[ReviewOut])
async def product_reviews(
    product_id: int, page: Paging, user: OptionalUser, db: DbSession
) -> Page[ReviewOut]:
    items, total = await reviews.list_reviews(db, product_id, page, user and user.id)
    return Page(items=items, total=total)


@router.put("/products/{product_id}/review", response_model=ReviewOut)
async def save_review(
    product_id: int, body: ReviewIn, user: RegisteredUser, db: DbSession
) -> ReviewOut:
    """Yaratadi yoki yangilaydi: mijoz mahsulotga bitta sharh yozadi."""
    return await reviews.save_review(db, user, product_id, body)


@router.delete("/products/{product_id}/review", status_code=204)
async def delete_review(product_id: int, user: RegisteredUser, db: DbSession) -> None:
    await reviews.delete_review(db, user, product_id)


@router.post("/uploads/images", response_model=MediaOut, status_code=201)
async def upload_review_image(file: UploadFile, user: RegisteredUser, db: DbSession) -> MediaOut:
    """Sharh rasmi: avval yuklanadi, keyin `photo_ids` da beriladi."""
    await rate_limit(f"user-upload:{user.id}", limit=20, window=24 * 3600)
    return media.media_out(await uploads.upload(db, file, staff_id=None))
