"""Sevimlilar (like): +2 TOP ball; olib tashlansa — like qo'yilgan kunning hisobidan −2.
Shu yerda "Xaridlarim" ham: yetkazilgan buyurtmalardagi mahsulotlar."""

from sqlalchemy import Select, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import tashkent_date
from app.models import Like, Order, OrderItem, OrderStatus, Product, User
from app.schemas.common import Pagination
from app.schemas.products import ProductCard, ProductFilter
from app.services.cards import build_cards
from app.services.catalog import load_index
from app.services.listing import product_conditions, visible_product, with_brand
from app.services.popularity import add_points


async def like(db: AsyncSession, user: User, product_id: int) -> None:
    await visible_product(db, await load_index(db), product_id)
    stmt = insert(Like).values(user_id=user.id, product_id=product_id)
    added = await db.scalar(stmt.on_conflict_do_nothing().returning(Like.product_id))
    if added:
        await add_points(db, product_id, "likes")
    await db.commit()


async def unlike(db: AsyncSession, user: User, product_id: int) -> None:
    stmt = delete(Like).where(Like.user_id == user.id, Like.product_id == product_id)
    liked_at = await db.scalar(stmt.returning(Like.created_at))
    if liked_at is not None:
        await add_points(db, product_id, "likes", -1, tashkent_date(liked_at))
    await db.commit()


async def _cards_page(
    db: AsyncSession, stmt: Select, order: tuple, page: Pagination, user: User
) -> tuple[list[ProductCard], int]:
    """Mijozga ko'rinadigan mahsulotlar sahifasi (kartochkalar va jami soni)."""
    stmt = stmt.where(*product_conditions(await load_index(db), ProductFilter()))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await db.scalars(stmt.order_by(*order).limit(page.limit).offset(page.offset))
    return await build_cards(db, list(rows), user.id), total or 0


async def list_likes(
    db: AsyncSession, user: User, page: Pagination
) -> tuple[list[ProductCard], int]:
    liked = (Like.product_id == Product.id) & (Like.user_id == user.id)
    stmt = with_brand(select(Product)).join(Like, liked)
    return await _cards_page(db, stmt, (Like.created_at.desc(),), page, user)


async def list_purchased(
    db: AsyncSession, user: User, page: Pagination
) -> tuple[list[ProductCard], int]:
    """Yetkazilgan buyurtmalardagi mahsulotlar — oxirgi xariddan boshlab, takrorsiz."""
    bought = (
        select(OrderItem.product_id, func.max(Order.delivered_at).label("bought_at"))
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == user.id, Order.status == OrderStatus.delivered)
        .group_by(OrderItem.product_id)
        .subquery()
    )
    stmt = with_brand(select(Product)).join(bought, bought.c.product_id == Product.id)
    return await _cards_page(db, stmt, (bought.c.bought_at.desc(), Product.id.desc()), page, user)
