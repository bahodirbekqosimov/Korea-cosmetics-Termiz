"""Sevimli mahsulot yana sotuvda: worker vaqti-vaqti bilan tekshiradi. Tugagan mahsulotga
`sold_out_at` qo'yiladi; qayta paydo bo'lsa, uni yoqtirganlarga xabar ro'yxati qaytadi."""

from typing import NamedTuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import now
from app.models import Like, Product, User
from app.schemas.products import ProductFilter
from app.services.catalog import load_index
from app.services.listing import product_conditions


class RestockAlert(NamedTuple):
    telegram_id: int
    language: str
    product_id: int
    name: str


async def restock_alerts(db: AsyncSession) -> list[RestockAlert]:
    visible = product_conditions(await load_index(db), ProductFilter())
    back = select(Product.id, Product.name).join(Product.brand)
    back = back.where(*visible, Product.sold_out_at.is_not(None), Product.in_stock)
    names = dict((await db.execute(back)).all())
    alerts: list[RestockAlert] = []
    if names:
        likers = (
            select(User.telegram_id, User.language, Like.product_id)
            .join(Like, Like.user_id == User.id)
            .where(Like.product_id.in_(names), ~User.is_blocked)
            .order_by(Like.product_id, User.id)
        )
        alerts = [RestockAlert(*row, names[row[2]]) for row in await db.execute(likers)]
        reset = update(Product).where(Product.id.in_(names)).values(sold_out_at=None)
        await db.execute(reset.execution_options(synchronize_session=False))
    sold_out = update(Product).where(Product.sold_out_at.is_(None), ~Product.in_stock)
    sold_out = sold_out.values(sold_out_at=now()).execution_options(synchronize_session=False)
    await db.execute(sold_out)
    await db.commit()
    return alerts
