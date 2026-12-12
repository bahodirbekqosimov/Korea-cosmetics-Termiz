"""Mahsulot kartochkasi va sahifasi: muqova rasmi, reyting, "yoqtirgan" belgisi."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import image_url, media_url
from app.core.timeutil import now
from app.models import Like, Media, MediaKind, MediaStatus, Product, ProductMedia, ProductVariant
from app.schemas.catalog import CategoryShort
from app.schemas.products import BrandShort, ProductCard
from app.services.catalog import CategoryIndex
from app.services.media import media_out

NEW_DAYS = 30
CARD_COLORS = 4


def _cover_key(kind: str, variant_id: int | None, sort_order: int) -> tuple:
    """Muqova: avval umumiy rasm, keyin rang rasmi, oxirida video posteri."""
    return kind != MediaKind.image, variant_id is not None, sort_order


def _cover_url(kind: str, media_id: int) -> str | None:
    if kind == MediaKind.image:
        return image_url(media_id, "s")
    return media_url("video", media_id, "poster.webp")


async def covers(db: AsyncSession, product_ids: list[int]) -> dict[int, str | None]:
    rows = await db.execute(
        select(
            ProductMedia.product_id,
            Media.kind,
            Media.id,
            ProductMedia.variant_id,
            ProductMedia.sort_order,
        )
        .join(Media, Media.id == ProductMedia.media_id)
        .where(ProductMedia.product_id.in_(product_ids), Media.status == MediaStatus.ready)
    )
    best: dict[int, tuple] = {}
    for product_id, kind, media_id, variant_id, sort_order in rows:
        key = _cover_key(kind, variant_id, sort_order)
        if product_id not in best or key < best[product_id][0]:
            best[product_id] = (key, _cover_url(kind, media_id))
    return {product_id: item[1] for product_id, item in best.items()}


async def liked_ids(db: AsyncSession, user_id: int | None, product_ids: list[int]) -> set[int]:
    if user_id is None or not product_ids:
        return set()
    stmt = select(Like.product_id).where(Like.user_id == user_id, Like.product_id.in_(product_ids))
    return set(await db.scalars(stmt))


async def active_variants(db: AsyncSession, product_ids: list[int]) -> dict[int, list]:
    """Faol ranglar (id, color_hex, stock) mahsulot bo'yicha, tartibi bilan."""
    rows = await db.execute(
        select(
            ProductVariant.product_id,
            ProductVariant.id,
            ProductVariant.color_hex,
            ProductVariant.stock,
        )
        .where(ProductVariant.product_id.in_(product_ids), ProductVariant.is_active)
        .order_by(ProductVariant.product_id, ProductVariant.sort_order, ProductVariant.id)
    )
    grouped: dict[int, list] = {}
    for row in rows:
        grouped.setdefault(row.product_id, []).append(row)
    return grouped


def variant_summary(variants: list) -> dict:
    """Kartochka uchun: rang doirachalari va bir bosishda savatga qo'shiladigan rang."""
    return {
        "colors": [v.color_hex for v in variants if v.color_hex][:CARD_COLORS],
        "default_variant_id": next((v.id for v in variants if v.stock > 0), None),
    }


def build_card(
    product: Product, cover: str | None, liked: bool = False, summary: dict | None = None
) -> ProductCard:
    return ProductCard(
        id=product.id,
        name=product.name,
        brand=BrandShort.model_validate(product.brand),
        image=cover,
        price=product.price,
        old_price=product.old_price,
        discount_percent=product.discount_percent,
        in_stock=product.in_stock,
        stock=product.stock_total,
        variants_count=product.variants_count,
        rating_avg=float(product.rating_avg),
        rating_count=product.rating_count,
        is_new=product.created_at >= now() - timedelta(days=NEW_DAYS),
        is_liked=liked,
        **(summary or {}),
    )


async def build_cards(
    db: AsyncSession, products: list[Product], user_id: int | None = None
) -> list[ProductCard]:
    ids = [product.id for product in products]
    found, liked = await covers(db, ids), await liked_ids(db, user_id, ids)
    variants = await active_variants(db, ids)
    return [
        build_card(p, found.get(p.id), p.id in liked, variant_summary(variants.get(p.id, [])))
        for p in products
    ]


def detail_parts(
    product: Product, index: CategoryIndex, only_visible: bool, liked: bool = False
) -> dict:
    """Mahsulot sahifasi maydonlari; mijozga faqat faol variant va tayyor media."""
    variants = [v for v in product.variants if v.is_active or not only_visible]
    variant_ids = {v.id for v in variants}
    gallery = [
        g
        for g in product.gallery
        if not only_visible
        or (g.media.status == MediaStatus.ready and g.variant_id in (None, *variant_ids))
    ]
    ready = [g for g in gallery if g.media.status == MediaStatus.ready]
    cover = min(
        ready, key=lambda g: _cover_key(g.media.kind, g.variant_id, g.sort_order), default=None
    )
    summary = variant_summary([v for v in variants if v.is_active])
    card = build_card(
        product, cover and _cover_url(cover.media.kind, cover.media_id), liked, summary
    )
    return {
        **card.model_dump(),
        "description": product.description,
        "category_path": [CategoryShort.model_validate(c) for c in index.path(product.category_id)],
        "variants": variants,
        "media": [media_out(g.media, g.variant_id) for g in gallery],
    }
