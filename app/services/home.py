"""Vitrina: bannerlar, to'plamlar va home sahifasi (TOP ro'yxati — GET /products?sort=top)."""

from typing import Any

from sqlalchemy import delete, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.timeutil import now
from app.models import Banner, Brand, Category, Collection, CollectionProduct, LinkType, Product
from app.schemas.engagement import (
    AdminCollectionOut,
    BannerOut,
    CollectionIn,
    CollectionOut,
    HomeCollection,
    HomeOut,
)
from app.schemas.products import ProductFilter
from app.services.audit import audit
from app.services.catalog import require_image, unlink_banners
from app.services.listing import list_products
from app.services.media import drop_unused_media, remove_files

HOME_PRODUCTS = 10
_LINK_TARGETS = {
    LinkType.collection: Collection,
    LinkType.category: Category,
    LinkType.product: Product,
    LinkType.brand: Brand,
}


def _live(model: type[Banner] | type[Collection]) -> list:
    """Faol va vaqt oynasi ichida (`starts_at` ≤ hozir < `ends_at`)."""
    current = now()
    return [
        model.is_active,
        or_(model.starts_at.is_(None), model.starts_at <= current),
        or_(model.ends_at.is_(None), model.ends_at > current),
    ]


async def home(db: AsyncSession, user_id: int | None) -> HomeOut:
    banners = await db.scalars(
        select(Banner).where(*_live(Banner)).order_by(Banner.sort_order, Banner.id)
    )
    collections = await db.scalars(
        select(Collection)
        .where(*_live(Collection), Collection.show_on_home)
        .order_by(Collection.sort_order, Collection.id)
    )
    blocks = []
    for collection in collections:
        f = ProductFilter(collection_id=collection.id, limit=HOME_PRODUCTS)
        cards, _ = await list_products(db, f, user_id)
        if cards:
            blocks.append(
                HomeCollection(
                    id=collection.id,
                    title=collection.title,
                    image_id=collection.image_id,
                    ends_at=collection.ends_at,
                    products=cards,
                )
            )
    return HomeOut(banners=[BannerOut.model_validate(b) for b in banners], collections=blocks)


async def live_collection(db: AsyncSession, collection_id: int) -> CollectionOut:
    stmt = select(Collection).where(Collection.id == collection_id, *_live(Collection))
    collection = await db.scalar(stmt)
    if collection is None:
        raise not_found("To'plam topilmadi")
    return CollectionOut.model_validate(collection)


async def _get(db: AsyncSession, model: type, obj_id: int, label: str) -> Any:
    obj = await db.get(model, obj_id)
    if obj is None:
        raise not_found(f"{label} topilmadi")
    return obj


async def admin_collection(db: AsyncSession, collection: Collection) -> AdminCollectionOut:
    stmt = select(CollectionProduct.product_id).where(
        CollectionProduct.collection_id == collection.id
    )
    product_ids = list(await db.scalars(stmt.order_by(CollectionProduct.sort_order)))
    return AdminCollectionOut.model_validate(collection).model_copy(
        update={"product_ids": product_ids}
    )


async def list_collections(db: AsyncSession) -> list[AdminCollectionOut]:
    rows = await db.scalars(select(Collection).order_by(Collection.sort_order, Collection.id))
    return [await admin_collection(db, collection) for collection in rows]


async def save_collection(
    db: AsyncSession, collection_id: int | None, changes: dict[str, Any], staff_id: int
) -> AdminCollectionOut:
    """`collection_id = None` — yaratish, aks holda o'zgartirish."""
    if changes.get("image_id"):
        await require_image(db, changes["image_id"])
    if collection_id is None:
        collection = Collection(**CollectionIn(**changes).model_dump())
        db.add(collection)
    else:
        collection = await _get(db, Collection, collection_id, "To'plam")
        for field, value in changes.items():
            setattr(collection, field, value)
    await db.flush()
    audit(db, staff_id, "collection.save", "collection", collection.id, {"fields": sorted(changes)})
    await db.commit()
    return await admin_collection(db, collection)


async def set_collection_products(
    db: AsyncSession, collection_id: int, product_ids: list[int], staff_id: int
) -> AdminCollectionOut:
    collection = await _get(db, Collection, collection_id, "To'plam")
    unique = list(dict.fromkeys(product_ids))
    found = set(await db.scalars(select(Product.id).where(Product.id.in_(unique))))
    if missing := [pid for pid in unique if pid not in found]:
        raise AppError(422, "validation_error", f"product_ids: topilmadi {missing}")
    await db.execute(
        delete(CollectionProduct).where(CollectionProduct.collection_id == collection_id)
    )
    if unique:
        rows = [
            {"collection_id": collection_id, "product_id": pid, "sort_order": n}
            for n, pid in enumerate(unique)
        ]
        await db.execute(insert(CollectionProduct), rows)
    audit(db, staff_id, "collection.products", "collection", collection_id, {"count": len(unique)})
    await db.commit()
    return await admin_collection(db, collection)


async def delete_collection(db: AsyncSession, collection_id: int, staff_id: int) -> None:
    """Mahsulotlar o'chmaydi; rasmi (boshqa joyda ishlatilmasa) va unga ishora qilgan banner
    havolasi tozalanadi."""
    collection = await _get(db, Collection, collection_id, "To'plam")
    await db.delete(collection)
    await db.flush()
    await unlink_banners(db, LinkType.collection, collection_id)
    dropped = await drop_unused_media(db, [collection.image_id])
    audit(db, staff_id, "collection.delete", "collection", collection_id)
    await db.commit()
    remove_files(dropped)


async def _check_link(db: AsyncSession, link_type: str, link_id: int | None) -> None:
    if link_type == LinkType.none:
        return
    if link_id is None or await db.get(_LINK_TARGETS[LinkType(link_type)], link_id) is None:
        raise AppError(422, "validation_error", "link_id: havola manzili topilmadi")


async def list_banners(db: AsyncSession) -> list[Banner]:
    return list(await db.scalars(select(Banner).order_by(Banner.sort_order, Banner.id)))


async def save_banner(
    db: AsyncSession, banner_id: int | None, changes: dict[str, Any], staff_id: int
) -> Banner:
    """`banner_id = None` — yaratish. Tekshiruv o'zgartirishdan oldin (autoflush tufayli)."""
    banner = None if banner_id is None else await _get(db, Banner, banner_id, "Banner")
    merged = {
        field: changes[field] if field in changes else getattr(banner, field)
        for field in ("image_id", "link_type", "link_id")
    }  # yaratishda `changes` to'liq BannerIn
    if merged["link_type"] == LinkType.none:
        changes["link_id"] = merged["link_id"] = None
    await require_image(db, merged["image_id"])
    await _check_link(db, merged["link_type"], merged["link_id"])
    if banner is None:
        banner = Banner(**changes)
        db.add(banner)
    else:
        for field, value in changes.items():
            setattr(banner, field, value)
    await db.flush()
    audit(db, staff_id, "banner.save", "banner", banner.id, {"fields": sorted(changes)})
    await db.commit()
    return banner


async def delete_banner(db: AsyncSession, banner_id: int, staff_id: int) -> None:
    banner = await _get(db, Banner, banner_id, "Banner")
    await db.delete(banner)
    await db.flush()
    dropped = await drop_unused_media(db, [banner.image_id])
    audit(db, staff_id, "banner.delete", "banner", banner_id)
    await db.commit()
    remove_files(dropped)
