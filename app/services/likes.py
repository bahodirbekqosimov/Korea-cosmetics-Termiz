"""Sevimlilar (like): +2 TOP ball; olib tashlansa — like qo'yilgan kunning hisobidan −2."""

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import tashkent_date
from app.models import Like, Product, User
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


async def list_likes(
    db: AsyncSession, user: User, page: Pagination
) -> tuple[list[ProductCard], int]:
    conditions = product_conditions(await load_index(db), ProductFilter())
    stmt = (
        with_brand(select(Product))
        .join(Like, (Like.product_id == Product.id) & (Like.user_id == user.id))
        .where(*conditions)
    )
    total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    ordered = stmt.order_by(Like.created_at.desc()).limit(page.limit).offset(page.offset)
    return await build_cards(db, list(await db.scalars(ordered)), user.id), total or 0
