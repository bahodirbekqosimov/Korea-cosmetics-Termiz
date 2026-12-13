"""Media: chiqish shakli, mahsulot galereyasi va o'chirish (yuklash — services/uploads.py)."""

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.storage import image_urls, media_url, remove_media_files
from app.models import (
    Banner,
    Brand,
    Broadcast,
    Category,
    Collection,
    Media,
    MediaKind,
    MediaStatus,
    Product,
    ProductMedia,
    ProductVariant,
    ReviewPhoto,
)
from app.schemas.products import GalleryItem, MediaOut
from app.services.audit import audit

MAX_PRODUCT_VIDEOS = 3
_MEDIA_REFS = (
    Category.image_id,
    Brand.logo_id,
    Banner.image_id,
    Collection.image_id,
    Broadcast.image_id,
    ProductMedia.media_id,
    ReviewPhoto.media_id,
)


async def drop_unused_media(db: AsyncSession, media_ids: list[int | None]) -> list[Media]:
    """Hech qayerda ishlatilmayotganlarini o'chiradi (commit qilmaydi). Fayllari commit'dan keyin
    `remove_files` bilan o'chiriladi."""
    ids = {media_id for media_id in media_ids if media_id is not None}
    for column in _MEDIA_REFS:
        if ids:
            ids -= set(await db.scalars(select(column).where(column.in_(ids))))
    dropped = list(await db.scalars(select(Media).where(Media.id.in_(ids)))) if ids else []
    for media in dropped:
        await db.delete(media)
    return dropped


def remove_files(dropped: list[Media]) -> None:
    for media in dropped:
        remove_media_files(media.kind, media.id)


def media_out(media: Media, variant_id: int | None = None) -> MediaOut:
    out = MediaOut(id=media.id, type=media.kind, status=media.status, variant_id=variant_id)
    if media.kind == MediaKind.image:
        out.urls = image_urls(media.id)
    elif media.status == MediaStatus.ready:
        out.hls_url = media_url("video", media.id, "master.m3u8")
        out.poster_url = media_url("video", media.id, "poster.webp")
        out.duration_sec = media.duration_sec
    return out


def _invalid(detail: str) -> AppError:
    return AppError(422, "invalid_media", detail)


async def replace_gallery(
    db: AsyncSession, product_id: int, items: list[GalleryItem]
) -> list[Media]:
    """Galereyani `items` tartibida almashtiradi, ro'yxatda yo'q mediani o'chiradi.
    Commit qilmaydi; o'chirilgan media qaytadi (fayllarini commit'dan keyin o'chirish uchun)."""
    ids = [item.media_id for item in items]
    if len(set(ids)) != len(ids):
        raise _invalid("Bir media ikki marta berilgan")
    rows = await db.execute(
        select(Media.id, Media.kind, ProductMedia.product_id)
        .outerjoin(ProductMedia, ProductMedia.media_id == Media.id)
        .where(Media.id.in_(ids))
    )
    owners, kinds = {}, {}
    for media_id, kind, owner in rows:
        owners[media_id], kinds[media_id] = owner, kind
    if list(kinds.values()).count(MediaKind.video) > MAX_PRODUCT_VIDEOS:
        raise AppError(
            409, "video_limit", f"Mahsulotda {MAX_PRODUCT_VIDEOS} tadan ortiq video bo'lmaydi"
        )
    variant_ids = set(
        await db.scalars(select(ProductVariant.id).where(ProductVariant.product_id == product_id))
    )
    for item in items:
        if item.media_id not in owners or owners[item.media_id] not in (None, product_id):
            raise _invalid(f"Media {item.media_id} topilmadi yoki boshqa mahsulotga bog'langan")
        if item.variant_id is not None and item.variant_id not in variant_ids:
            raise _invalid(f"Variant {item.variant_id} bu mahsulotniki emas")
    removed = list(
        await db.scalars(
            select(Media)
            .join(ProductMedia, ProductMedia.media_id == Media.id)
            .where(ProductMedia.product_id == product_id, Media.id.not_in(ids))
        )
    )
    await db.execute(delete(ProductMedia).where(ProductMedia.product_id == product_id))
    for media in removed:
        await db.delete(media)
    rows = [
        {
            "media_id": i.media_id,
            "product_id": product_id,
            "variant_id": i.variant_id,
            "sort_order": n,
        }
        for n, i in enumerate(items)
    ]
    await db.execute(insert(ProductMedia), rows)
    return removed


async def set_gallery(
    db: AsyncSession, product_id: int, items: list[GalleryItem], staff_id: int
) -> None:
    if await db.get(Product, product_id) is None:
        raise not_found("Mahsulot topilmadi")
    removed = await replace_gallery(db, product_id, items)
    audit(db, staff_id, "product.gallery", "product", product_id, {"media": len(items)})
    await db.commit()
    for media in removed:
        remove_media_files(media.kind, media.id)


async def get_media(db: AsyncSession, media_id: int) -> Media:
    media = await db.get(Media, media_id)
    if media is None:
        raise not_found("Media topilmadi")
    return media


async def delete_media(db: AsyncSession, media_id: int, staff_id: int) -> None:
    media = await db.get(Media, media_id)
    if media is None:
        raise not_found("Media topilmadi")
    product_id = await db.scalar(
        select(ProductMedia.product_id).where(ProductMedia.media_id == media_id)
    )
    if product_id is not None:
        left = await db.scalar(select(func.count()).where(ProductMedia.product_id == product_id))
        if left <= 1:
            raise AppError(409, "media_required", "Mahsulotda kamida bitta rasm yoki video qolsin")
    await db.delete(media)
    audit(db, staff_id, "media.delete", "media", media_id)
    await db.commit()
    remove_media_files(media.kind, media.id)
