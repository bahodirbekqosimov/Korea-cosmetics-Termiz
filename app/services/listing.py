"""Mijoz katalogi: ro'yxat, filtr paneli, mahsulot sahifasi va o'xshashlar."""

from collections.abc import Sequence

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, selectinload

from app.core.errors import not_found
from app.core.text import search_key
from app.models import Brand, CollectionProduct, Product, ProductMedia
from app.schemas.products import (
    BrandShort,
    FiltersOut,
    ProductCard,
    ProductDetail,
    ProductFilter,
    Sort,
    VariantOut,
)
from app.services.cards import build_cards, detail_parts, liked_ids
from app.services.catalog import CategoryIndex, load_index
from app.services.popularity import record_view

SIMILAR_LIMIT = 10
_ORDER = {
    Sort.top: (Product.popularity_score.desc(), Product.id.desc()),
    Sort.new: (Product.id.desc(),),
    Sort.price_asc: (Product.price.asc(), Product.id.desc()),
    Sort.price_desc: (Product.price.desc(), Product.id.desc()),
    Sort.name_asc: (func.lower(Product.name).asc(), Product.id),
    Sort.name_desc: (func.lower(Product.name).desc(), Product.id),
    Sort.discount: (Product.discount_percent.desc(), Product.id.desc()),
    Sort.rating: (Product.rating_avg.desc(), Product.rating_count.desc(), Product.id.desc()),
}


def with_brand(stmt: Select) -> Select:
    return stmt.join(Product.brand).options(contains_eager(Product.brand))


def with_relations(stmt: Select) -> Select:
    return stmt.options(
        selectinload(Product.variants),
        selectinload(Product.gallery).selectinload(ProductMedia.media),
    )


def _in_collection(collection_id: int) -> ColumnElement[bool]:
    members = select(CollectionProduct.product_id).where(
        CollectionProduct.collection_id == collection_id
    )
    return Product.id.in_(members)


def product_conditions(
    index: CategoryIndex, f: ProductFilter, price_and_brand: bool = True
) -> list[ColumnElement[bool]]:
    """Mijozga ko'rinadigan mahsulotlar + filtrlar (filtr panelida narx va brendsiz)."""
    conditions = [Product.is_active, Brand.is_active, Product.category_id.in_(index.visible_ids())]
    if f.category_id is not None:
        conditions.append(Product.category_id.in_(index.subtree(f.category_id)))
    if f.collection_id is not None:
        conditions.append(_in_collection(f.collection_id))
    if f.q:
        key = search_key(f.q)
        conditions.append(
            or_(
                Product.search_text.contains(key, autoescape=True),
                func.word_similarity(key, Product.search_text) >= 0.4,
            )
        )
    if f.in_stock:
        conditions.append(Product.in_stock)
    if f.discount_min:
        conditions.append(Product.discount_percent >= f.discount_min)
    if price_and_brand:
        if f.brand_ids:
            conditions.append(Product.brand_id.in_(f.brand_ids))
        if f.price_min is not None:
            conditions.append(Product.price >= f.price_min)
        if f.price_max is not None:
            conditions.append(Product.price <= f.price_max)
    return conditions


def _order(f: ProductFilter) -> Sequence[ColumnElement]:
    if f.sort is None and f.q:
        relevance = func.word_similarity(search_key(f.q), Product.search_text)
        return (Product.in_stock.desc(), relevance.desc(), Product.id.desc())
    if f.sort is None and f.collection_id is not None:  # to'plam admin tartibida
        position = (
            select(CollectionProduct.sort_order)
            .where(
                CollectionProduct.collection_id == f.collection_id,
                CollectionProduct.product_id == Product.id,
            )
            .scalar_subquery()
        )
        return (Product.in_stock.desc(), position, Product.id.desc())
    return (Product.in_stock.desc(), *_ORDER[f.sort or Sort.top])


async def list_products(
    db: AsyncSession, f: ProductFilter, user_id: int | None = None
) -> tuple[list[ProductCard], int]:
    conditions = product_conditions(await load_index(db), f)
    stmt = with_brand(select(Product)).where(*conditions)
    total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    products = await db.scalars(stmt.order_by(*_order(f)).limit(f.limit).offset(f.offset))
    return await build_cards(db, list(products), user_id), total or 0


async def product_filters(db: AsyncSession, f: ProductFilter) -> FiltersOut:
    conditions = product_conditions(await load_index(db), f, price_and_brand=False)
    base = select(Product).join(Product.brand).where(*conditions).subquery()
    prices = select(func.min(base.c.price), func.max(base.c.price))
    price_min, price_max = (await db.execute(prices)).one()
    brands = await db.scalars(
        select(Brand).where(Brand.id.in_(select(base.c.brand_id))).order_by(func.lower(Brand.name))
    )
    return FiltersOut(
        price_min=price_min,
        price_max=price_max,
        brands=[BrandShort.model_validate(brand) for brand in brands],
    )


async def visible_product(db: AsyncSession, index: CategoryIndex, product_id: int) -> Product:
    conditions = product_conditions(index, ProductFilter())
    stmt = with_relations(with_brand(select(Product)).where(Product.id == product_id, *conditions))
    product = await db.scalar(stmt)
    if product is None:
        raise not_found("Mahsulot topilmadi")
    return product


async def product_detail(
    db: AsyncSession, product_id: int, user_id: int | None = None
) -> ProductDetail:
    index = await load_index(db)
    product = await visible_product(db, index, product_id)
    liked = product_id in await liked_ids(db, user_id, [product_id])
    parts = detail_parts(product, index, only_visible=True, liked=liked)
    parts["variants"] = [VariantOut.model_validate(v) for v in parts["variants"]]
    if user_id is not None:
        await record_view(db, user_id, product_id)
    return ProductDetail(**parts)


async def similar_products(
    db: AsyncSession, product_id: int, user_id: int | None = None
) -> list[ProductCard]:
    index = await load_index(db)
    product = await visible_product(db, index, product_id)
    conditions = product_conditions(index, ProductFilter())
    stmt = (
        with_brand(select(Product))
        .where(*conditions, Product.category_id == product.category_id, Product.id != product_id)
        .order_by(Product.in_stock.desc(), *_ORDER[Sort.top])
        .limit(SIMILAR_LIMIT)
    )
    return await build_cards(db, list(await db.scalars(stmt)), user_id)


async def visible_product_ids(db: AsyncSession, product_ids: list[int]) -> set[int]:
    """Berilganlardan mijozga ko'rinadiganlari (savat va buyurtma uchun)."""
    if not product_ids:
        return set()
    conditions = product_conditions(await load_index(db), ProductFilter())
    stmt = select(Product.id).join(Product.brand).where(Product.id.in_(product_ids), *conditions)
    return set(await db.scalars(stmt))
