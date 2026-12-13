"""Kategoriyalar va brendlar: admin boshqaruvi va mijoz uchun daraxt."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.storage import image_url
from app.core.text import search_key
from app.models import Banner, Brand, Category, LinkType, Media, MediaKind, MediaStatus, Product
from app.schemas.catalog import BrandIn, CategoryIn, CategoryNode
from app.services.audit import audit
from app.services.media import drop_unused_media, remove_files


@dataclass
class CategoryIndex:
    """Barcha kategoriyalar xotirada: daraxt, ko'rinadiganlar, ichki kategoriyalar, yo'l."""

    rows: dict[int, Category]

    def children(self, parent_id: int | None) -> list[Category]:
        items = [c for c in self.rows.values() if c.parent_id == parent_id]
        return sorted(items, key=lambda c: (c.sort_order, c.name.lower()))

    def path(self, category_id: int) -> list[Category]:
        chain: list[Category] = []
        current = self.rows.get(category_id)
        while current is not None and current not in chain:
            chain.insert(0, current)
            current = self.rows.get(current.parent_id) if current.parent_id else None
        return chain

    def visible_ids(self) -> set[int]:
        """O'zi va barcha ota kategoriyalari faol bo'lganlar."""
        return {cid for cid in self.rows if all(c.is_active for c in self.path(cid))}

    def subtree(self, category_id: int) -> set[int]:
        ids, stack = set(), [category_id]
        while stack:
            current = stack.pop()
            if current not in ids:
                ids.add(current)
                stack.extend(c.id for c in self.children(current))
        return ids

    def tree(self, parent_id: int | None = None) -> list[CategoryNode]:
        return [
            CategoryNode(
                id=c.id, name=c.name, image=image_url(c.image_id), children=self.tree(c.id)
            )
            for c in self.children(parent_id)
            if c.is_active
        ]


async def load_index(db: AsyncSession) -> CategoryIndex:
    return CategoryIndex({c.id: c for c in await db.scalars(select(Category))})


async def require_image(db: AsyncSession, media_id: int | None) -> None:
    """Kategoriya rasmi yoki brend logosi — tayyor rasm bo'lishi kerak."""
    if media_id is None:
        return
    media = await db.get(Media, media_id)
    if media is None or media.kind != MediaKind.image or media.status != MediaStatus.ready:
        raise AppError(422, "invalid_media", "Rasm topilmadi")


async def _get(db: AsyncSession, model: type, obj_id: int, label: str) -> Any:
    obj = await db.get(model, obj_id)
    if obj is None:
        raise not_found(f"{label} topilmadi")
    return obj


async def list_categories(db: AsyncSession) -> list[Category]:
    return list(await db.scalars(select(Category).order_by(Category.sort_order, Category.id)))


async def _check_parent(db: AsyncSession, category_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    index = await load_index(db)
    if parent_id not in index.rows:
        raise AppError(422, "validation_error", "parent_id: kategoriya topilmadi")
    if category_id is not None and parent_id in index.subtree(category_id):
        raise AppError(422, "validation_error", "parent_id: kategoriya o'z ichiga ko'chmaydi")


async def create_category(db: AsyncSession, data: CategoryIn, staff_id: int) -> Category:
    await _check_parent(db, None, data.parent_id)
    await require_image(db, data.image_id)
    category = Category(**data.model_dump())
    db.add(category)
    await db.flush()
    audit(db, staff_id, "category.create", "category", category.id)
    await db.commit()
    return category


async def update_category(
    db: AsyncSession, category_id: int, changes: dict[str, Any], staff_id: int
) -> Category:
    category = await _get(db, Category, category_id, "Kategoriya")
    if "parent_id" in changes:
        await _check_parent(db, category_id, changes["parent_id"])
    if changes.get("image_id"):
        await require_image(db, changes["image_id"])
    for field, value in changes.items():
        setattr(category, field, value)
    audit(db, staff_id, "category.update", "category", category_id, {"fields": sorted(changes)})
    await db.commit()
    return category


async def unlink_banners(db: AsyncSession, link_type: LinkType, link_id: int) -> None:
    """O'chirilgan obyektga ishora qilgan bannerlar havolasiz qoladi (commit qilmaydi)."""
    stmt = update(Banner).where(Banner.link_type == link_type, Banner.link_id == link_id)
    await db.execute(stmt.values(link_type=LinkType.none, link_id=None))


async def delete_category(db: AsyncSession, category_id: int, staff_id: int) -> None:
    category = await _get(db, Category, category_id, "Kategoriya")
    busy = await db.scalar(
        select(
            exists().where(Category.parent_id == category_id)
            | exists().where(Product.category_id == category_id)
        )
    )
    if busy:
        raise AppError(409, "not_empty", "Kategoriyada mahsulot yoki ichki kategoriya bor")
    await db.delete(category)
    await db.flush()
    await unlink_banners(db, LinkType.category, category_id)
    dropped = await drop_unused_media(db, [category.image_id])
    audit(db, staff_id, "category.delete", "category", category_id)
    await db.commit()
    remove_files(dropped)


async def list_brands(db: AsyncSession, only_active: bool) -> list[Brand]:
    stmt = select(Brand).order_by(Brand.name)
    if only_active:
        stmt = stmt.where(Brand.is_active)
    return list(await db.scalars(stmt))


async def create_brand(db: AsyncSession, data: BrandIn, staff_id: int) -> Brand:
    await require_image(db, data.logo_id)
    brand = Brand(**data.model_dump())
    db.add(brand)
    await db.flush()
    audit(db, staff_id, "brand.create", "brand", brand.id)
    await db.commit()
    return brand


async def update_brand(
    db: AsyncSession, brand_id: int, changes: dict[str, Any], staff_id: int
) -> Brand:
    brand = await _get(db, Brand, brand_id, "Brend")
    if changes.get("logo_id"):
        await require_image(db, changes["logo_id"])
    for field, value in changes.items():
        setattr(brand, field, value)
    if "name" in changes:  # qidiruv matni brend nomini ham o'z ichiga oladi
        for product in await db.scalars(select(Product).where(Product.brand_id == brand_id)):
            product.search_text = search_key(product.name, brand.name)
    audit(db, staff_id, "brand.update", "brand", brand_id, {"fields": sorted(changes)})
    await db.commit()
    return brand


async def delete_brand(db: AsyncSession, brand_id: int, staff_id: int) -> None:
    brand = await _get(db, Brand, brand_id, "Brend")
    if await db.scalar(select(exists().where(Product.brand_id == brand_id))):
        raise AppError(409, "not_empty", "Brendda mahsulotlar bor")
    await db.delete(brand)
    await db.flush()
    await unlink_banners(db, LinkType.brand, brand_id)
    dropped = await drop_unused_media(db, [brand.logo_id])
    audit(db, staff_id, "brand.delete", "brand", brand_id)
    await db.commit()
    remove_files(dropped)
