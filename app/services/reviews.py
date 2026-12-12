"""Sharhlar: ro'yxatdan o'tgan mijoz yozadi (tasdiqsiz), xodim yashiradi yoki o'chiradi."""

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.core.storage import image_url
from app.models import Media, MediaKind, Product, ProductMedia, Review, ReviewPhoto, User
from app.schemas.common import Pagination
from app.schemas.engagement import (
    AdminReviewFilter,
    AdminReviewOut,
    ReviewIn,
    ReviewOut,
    ReviewPhotoOut,
)
from app.services.audit import audit
from app.services.catalog import load_index
from app.services.listing import visible_product


def author_name(full_name: str) -> str:
    """ "Ali Valiyev" → "Ali V." — to'liq familiya ko'rsatilmaydi."""
    first, *rest = full_name.split() or ["Mijoz"]
    return f"{first} {rest[0][0]}." if rest else first


def review_out(review: Review, author: User, viewer_id: int | None = None) -> ReviewOut:
    return ReviewOut(
        id=review.id,
        rating=review.rating,
        text=review.text,
        photos=[
            ReviewPhotoOut(id=photo.media_id, url=image_url(photo.media_id))
            for photo in review.photos
        ],
        author=author_name(author.full_name),
        created_at=review.created_at,
        is_mine=author.id == viewer_id,
    )


async def refresh_rating(db: AsyncSession, product_id: int) -> None:
    """Mahsulot reytingi faqat ko'rinadigan sharhlardan. Commit qilmaydi."""
    visible = (Review.product_id == product_id) & Review.is_hidden.is_(False)
    avg, count = (
        await db.execute(select(func.avg(Review.rating), func.count()).where(visible))
    ).one()
    values = {"rating_avg": round(avg or 0, 2), "rating_count": count}
    await db.execute(update(Product).where(Product.id == product_id).values(**values))


async def _check_photos(db: AsyncSession, photo_ids: list[int], review_id: int | None) -> None:
    if len(set(photo_ids)) != len(photo_ids):
        raise AppError(422, "invalid_media", "Rasm ikki marta berilgan")
    rows = await db.execute(
        select(Media.id, Media.kind, ProductMedia.product_id, ReviewPhoto.review_id)
        .outerjoin(ProductMedia, ProductMedia.media_id == Media.id)
        .outerjoin(ReviewPhoto, ReviewPhoto.media_id == Media.id)
        .where(Media.id.in_(photo_ids))
    )
    found = {media_id: (kind, product, review) for media_id, kind, product, review in rows}
    for media_id in photo_ids:
        kind, product, review = found.get(media_id, (None, None, None))
        if kind != MediaKind.image or product is not None or review not in (None, review_id):
            raise AppError(422, "invalid_media", f"Rasm {media_id} topilmadi yoki band")


async def save_review(db: AsyncSession, user: User, product_id: int, data: ReviewIn) -> ReviewOut:
    await rate_limit(f"review:{user.id}", limit=20, window=24 * 3600)
    await visible_product(db, await load_index(db), product_id)
    stmt = select(Review).where(Review.product_id == product_id, Review.user_id == user.id)
    review = await db.scalar(stmt.options(selectinload(Review.photos)))
    await _check_photos(db, data.photo_ids, review and review.id)
    if review is None:
        review = Review(product_id=product_id, user_id=user.id, photos=[])
        db.add(review)
    review.rating, review.text = data.rating, data.text or None
    existing = {photo.media_id: photo for photo in review.photos}
    review.photos = [existing.get(m) or ReviewPhoto(media_id=m) for m in data.photo_ids]
    for position, photo in enumerate(review.photos):
        photo.sort_order = position
    await db.flush()
    await refresh_rating(db, product_id)
    await db.commit()
    await db.refresh(review, ["created_at", "photos"])
    return review_out(review, user, user.id)


async def delete_review(db: AsyncSession, user: User, product_id: int) -> None:
    stmt = select(Review).where(Review.product_id == product_id, Review.user_id == user.id)
    review = await db.scalar(stmt)
    if review is None:
        raise not_found("Sharh topilmadi")
    await db.delete(review)
    await db.flush()
    await refresh_rating(db, product_id)
    await db.commit()


async def list_reviews(
    db: AsyncSession, product_id: int, page: Pagination, viewer_id: int | None
) -> tuple[list[ReviewOut], int]:
    await visible_product(db, await load_index(db), product_id)
    visible = (Review.product_id == product_id) & Review.is_hidden.is_(False)
    total = await db.scalar(select(func.count()).where(visible))
    rows = await db.execute(
        select(Review, User)
        .join(User, User.id == Review.user_id)
        .where(visible)
        .options(selectinload(Review.photos))
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return [review_out(review, author, viewer_id) for review, author in rows], total or 0


async def admin_reviews(db: AsyncSession, f: AdminReviewFilter) -> tuple[list[AdminReviewOut], int]:
    conditions = []
    if f.product_id is not None:
        conditions.append(Review.product_id == f.product_id)
    if f.rating is not None:
        conditions.append(Review.rating == f.rating)
    if f.is_hidden is not None:
        conditions.append(Review.is_hidden.is_(f.is_hidden))
    total = await db.scalar(select(func.count(Review.id)).where(*conditions))
    rows = await db.execute(
        select(Review, User)
        .join(User, User.id == Review.user_id)
        .where(*conditions)
        .options(selectinload(Review.photos))
        .order_by(Review.id.desc())
        .limit(f.limit)
        .offset(f.offset)
    )
    items = [
        AdminReviewOut(
            **review_out(review, author).model_dump(),
            product_id=review.product_id,
            user_id=review.user_id,
            is_hidden=review.is_hidden,
        )
        for review, author in rows
    ]
    return items, total or 0


async def moderate(db: AsyncSession, review_id: int, hidden: bool | None, staff_id: int) -> None:
    """`hidden` True/False — yashirish/ko'rsatish, None — o'chirish."""
    review = await db.get(Review, review_id)
    if review is None:
        raise not_found("Sharh topilmadi")
    if hidden is None:
        await db.delete(review)
    else:
        review.is_hidden = hidden
    await db.flush()
    await refresh_rating(db, review.product_id)
    action = "review.delete" if hidden is None else f"review.{'hide' if hidden else 'show'}"
    audit(db, staff_id, action, "review", review_id)
    await db.commit()
