"""Admin: mahsulotlar va rang variantlari (galereya — services/media.py)."""

from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.text import search_key
from app.models import (
    Brand,
    CartItem,
    Category,
    CollectionProduct,
    Like,
    LinkType,
    OrderItem,
    Product,
    ProductDailyStat,
    ProductMedia,
    ProductVariant,
    Review,
    ReviewPhoto,
)
from app.schemas.products import (
    AdminProduct,
    AdminProductFilter,
    AdminProductRow,
    AdminVariantOut,
    GalleryItem,
    ProductIn,
    VariantIn,
    check_colors,
    check_prices,
)
from app.services.audit import audit
from app.services.cards import build_card, covers, detail_parts
from app.services.catalog import load_index, unlink_banners
from app.services.listing import with_brand, with_relations
from app.services.media import drop_unused_media, remove_files, replace_gallery


def _invalid(error: ValueError | str) -> AppError:
    return AppError(422, "validation_error", str(error))


async def _require_category(db: AsyncSession, category_id: int) -> None:
    if await db.get(Category, category_id) is None:
        raise _invalid("category_id: kategoriya topilmadi")


async def _require_brand(db: AsyncSession, brand_id: int) -> Brand:
    brand = await db.get(Brand, brand_id)
    if brand is None:
        raise _invalid("brand_id: brend topilmadi")
    return brand


async def _variants(db: AsyncSession, product_id: int) -> list[ProductVariant]:
    stmt = select(ProductVariant).where(ProductVariant.product_id == product_id)
    return list(await db.scalars(stmt.order_by(ProductVariant.sort_order, ProductVariant.id)))


def _check_active_variants(variants: list[ProductVariant]) -> None:
    active = [v for v in variants if v.is_active]
    if not active:
        raise AppError(409, "variant_required", "Mahsulotda kamida bitta faol variant qolsin")
    try:
        check_colors(v.color for v in active)
    except ValueError as error:
        raise _invalid(error) from None


async def create_product(db: AsyncSession, data: ProductIn, staff_id: int) -> int:
    await _require_category(db, data.category_id)
    brand = await _require_brand(db, data.brand_id)
    fields = data.model_dump(exclude={"variants", "media_ids"})
    product = Product(**fields, search_text=search_key(data.name, brand.name))
    db.add(product)
    await db.flush()
    db.add_all(
        ProductVariant(product_id=product.id, sort_order=n, **variant.model_dump())
        for n, variant in enumerate(data.variants)
    )
    await db.flush()
    await replace_gallery(db, product.id, [GalleryItem(media_id=m) for m in data.media_ids])
    audit(db, staff_id, "product.create", "product", product.id)
    await db.commit()
    return product.id


async def update_product(
    db: AsyncSession, product_id: int, changes: dict[str, Any], staff_id: int
) -> None:
    product = await db.get(Product, product_id)
    if product is None:
        raise not_found("Mahsulot topilmadi")
    try:
        check_prices(
            changes.get("price", product.price), changes.get("old_price", product.old_price)
        )
    except ValueError as error:
        raise _invalid(error) from None
    if "category_id" in changes:
        await _require_category(db, changes["category_id"])
    brand = await _require_brand(db, changes.get("brand_id", product.brand_id))
    for field, value in changes.items():
        setattr(product, field, value)
    product.search_text = search_key(product.name, brand.name)
    audit(db, staff_id, "product.update", "product", product_id, {"fields": sorted(changes)})
    await db.commit()


async def add_variant(db: AsyncSession, product_id: int, data: VariantIn, staff_id: int) -> None:
    if await db.get(Product, product_id) is None:
        raise not_found("Mahsulot topilmadi")
    variants = await _variants(db, product_id)
    variant = ProductVariant(
        product_id=product_id, sort_order=len(variants), is_active=True, **data.model_dump()
    )
    _check_active_variants([*variants, variant])
    db.add(variant)
    await db.flush()
    audit(db, staff_id, "variant.create", "variant", variant.id)
    await db.commit()


async def update_variant(
    db: AsyncSession, variant_id: int, changes: dict[str, Any], staff_id: int
) -> int:
    variant = await db.get(ProductVariant, variant_id)
    if variant is None:
        raise not_found("Variant topilmadi")
    for field, value in changes.items():
        setattr(variant, field, value)
    _check_active_variants(await _variants(db, variant.product_id))
    audit(db, staff_id, "variant.update", "variant", variant_id, {"fields": sorted(changes)})
    await db.commit()
    return variant.product_id


async def get_admin_product(db: AsyncSession, product_id: int) -> AdminProduct:
    stmt = with_relations(with_brand(select(Product)).where(Product.id == product_id))
    product = await db.scalar(stmt.execution_options(populate_existing=True))
    if product is None:
        raise not_found("Mahsulot topilmadi")
    parts = detail_parts(product, await load_index(db), only_visible=False)
    parts["variants"] = [AdminVariantOut.model_validate(v) for v in parts["variants"]]
    return AdminProduct(
        **parts,
        category_id=product.category_id,
        brand_id=product.brand_id,
        is_active=product.is_active,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


async def list_admin_products(
    db: AsyncSession, f: AdminProductFilter
) -> tuple[list[AdminProductRow], int]:
    conditions = [Product.id.in_(f.ids)] if f.ids else []
    if f.q:
        conditions.append(Product.search_text.contains(search_key(f.q), autoescape=True))
    if f.category_id is not None:
        conditions.append(Product.category_id == f.category_id)
    if f.brand_id is not None:
        conditions.append(Product.brand_id == f.brand_id)
    if f.is_active is not None:
        conditions.append(Product.is_active == f.is_active)
    stmt = with_brand(select(Product)).where(*conditions)
    total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    products = list(
        await db.scalars(stmt.order_by(Product.id.desc()).limit(f.limit).offset(f.offset))
    )
    found = await covers(db, [p.id for p in products])
    rows = [
        AdminProductRow(
            **build_card(p, found.get(p.id)).model_dump(),
            category_id=p.category_id,
            is_active=p.is_active,
        )
        for p in products
    ]
    return rows, total or 0


async def delete_product(db: AsyncSession, product_id: int, staff_id: int) -> None:
    """Buyurtma qilinmagan mahsulot butunlay o'chadi: ranglari, galereyasi va sharh rasmlari
    (fayllari bilan), like, sharh, savat, to'plam qatorlari. Buyurtmada bo'lsa — 409."""
    if await db.get(Product, product_id) is None:
        raise not_found("Mahsulot topilmadi")
    if await db.scalar(select(OrderItem.id).where(OrderItem.product_id == product_id).limit(1)):
        raise AppError(409, "has_orders", "Mahsulot buyurtmalarda bor — o'chirmasdan nofaol qiling")
    reviews = select(Review.id).where(Review.product_id == product_id)
    gallery = select(ProductMedia.media_id).where(ProductMedia.product_id == product_id)
    photos = select(ReviewPhoto.media_id).where(ReviewPhoto.review_id.in_(reviews))
    media_ids = [*await db.scalars(gallery), *await db.scalars(photos)]
    variants = select(ProductVariant.id).where(ProductVariant.product_id == product_id)
    for stmt in (
        delete(CartItem).where(CartItem.variant_id.in_(variants)),
        delete(Like).where(Like.product_id == product_id),
        delete(ProductDailyStat).where(ProductDailyStat.product_id == product_id),
        delete(CollectionProduct).where(CollectionProduct.product_id == product_id),
        delete(ProductMedia).where(ProductMedia.product_id == product_id),
        delete(Review).where(Review.product_id == product_id),  # rasmlari CASCADE bilan
        delete(ProductVariant).where(ProductVariant.product_id == product_id),
        delete(Product).where(Product.id == product_id),
    ):
        await db.execute(stmt.execution_options(synchronize_session=False))
    await unlink_banners(db, LinkType.product, product_id)
    dropped = await drop_unused_media(db, media_ids)
    audit(db, staff_id, "product.delete", "product", product_id)
    await db.commit()
    remove_files(dropped)
