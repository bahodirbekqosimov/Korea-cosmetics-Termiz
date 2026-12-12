"""TOP ball: ko'rish +1, like +2, sotib olish +5. Har ball 15 kun yashaydi va
16-kuni soat 00:00 da (Toshkent) tushadi — `recompute_scores` har kecha qayta hisoblaydi."""

from datetime import date, timedelta

from redis.exceptions import RedisError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import redis
from app.core.timeutil import tashkent_date
from app.models import Product, ProductDailyStat

POINTS = {"views": 1, "likes": 2, "purchases": 5}
SCORE_WINDOW_DAYS = 15


def window_start(today: date | None = None) -> date:
    return (today or tashkent_date()) - timedelta(days=SCORE_WINDOW_DAYS - 1)


async def add_points(
    db: AsyncSession, product_id: int, column: str, delta: int = 1, day: date | None = None
) -> None:
    """Hodisani o'z kuniga yozadi; kun 15 kunlik oynada bo'lsa, ball darhol o'zgaradi.
    Commit qilmaydi."""
    day = day or tashkent_date()
    counter = getattr(ProductDailyStat, column)
    stmt = insert(ProductDailyStat).values(product_id=product_id, day=day, **{column: delta})
    stmt = stmt.on_conflict_do_update(
        index_elements=[ProductDailyStat.product_id, ProductDailyStat.day],
        set_={column: counter + delta},
    )
    await db.execute(stmt)
    if day >= window_start():
        score = Product.popularity_score + POINTS[column] * delta
        await db.execute(
            update(Product).where(Product.id == product_id).values(popularity_score=score)
        )


async def record_view(db: AsyncSession, user_id: int, product_id: int) -> None:
    """Mahsulot sahifasi ochildi: mijoz × mahsulot × kun — bitta ball."""
    try:
        fresh = await redis.set(
            f"pv:{tashkent_date()}:{product_id}:{user_id}", 1, nx=True, ex=90_000
        )
    except RedisError:
        return
    if fresh:
        await add_points(db, product_id, "views")
        await db.commit()


async def recompute_scores(db: AsyncSession) -> None:
    """Oxirgi 15 kunlik ball: eskirgan kun o'z-o'zidan chiqadi, hisobdagi farqlar tuzaladi."""
    weighted = sum(getattr(ProductDailyStat, column) * weight for column, weight in POINTS.items())
    score = (
        select(func.coalesce(func.sum(weighted), 0))
        .where(ProductDailyStat.product_id == Product.id, ProductDailyStat.day >= window_start())
        .correlate(Product)
        .scalar_subquery()
    )
    await db.execute(
        update(Product).values(popularity_score=score).execution_options(synchronize_session=False)
    )
    await db.commit()
