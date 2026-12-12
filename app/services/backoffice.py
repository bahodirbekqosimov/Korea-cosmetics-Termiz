"""Admin panel: buyurtmalar ro'yxati, mijozlar, bloklash va bosh sahifa raqamlari."""

from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import not_found
from app.core.timeutil import day_start, tashkent_date
from app.models import Order, OrderStatus, Staff, User
from app.schemas.orders import (
    AdminOrderFilter,
    AdminOrderOut,
    CustomerFilter,
    CustomerOut,
    DashboardOut,
    OrderQuery,
)
from app.services.audit import audit
from app.services.orders import admin_order_out, get_order
from app.services.reports import in_days


def order_conditions(f: OrderQuery) -> list[ColumnElement[bool]]:
    conditions = in_days(Order.created_at, f.date_from, f.date_to)
    if f.status is not None:
        conditions.append(Order.status == f.status)
    if f.q:
        query = f.q.strip().lstrip("#")
        matches = [Order.phone.contains(query), Order.phone2.contains(query)]
        if query.isdigit() and len(query) <= 10:
            matches.append(Order.id == int(query))
        conditions.append(or_(*matches))
    return conditions


async def admin_orders(db: AsyncSession, f: AdminOrderFilter) -> tuple[list[AdminOrderOut], int]:
    conditions = order_conditions(f)
    total = await db.scalar(select(func.count(Order.id)).where(*conditions))
    orders = await db.scalars(
        select(Order)
        .where(*conditions)
        .options(selectinload(Order.items))
        .order_by(Order.id.desc())
        .limit(f.limit)
        .offset(f.offset)
    )
    return [await admin_order_out(db, order) for order in orders], total or 0


async def update_order(
    db: AsyncSession, staff: Staff, order_id: int, changes: dict[str, Any]
) -> AdminOrderOut:
    order = await get_order(db, order_id)
    for field, value in changes.items():
        setattr(order, field, value or None)
    audit(db, staff.id, "order.note", "order", order_id, {"fields": sorted(changes)})
    await db.commit()
    return await admin_order_out(db, order)


async def dashboard(db: AsyncSession) -> DashboardOut:
    counts = dict(
        (await db.execute(select(Order.status, func.count()).group_by(Order.status))).all()
    )
    today = day_start(tashkent_date())
    today_orders = await db.scalar(select(func.count()).where(Order.created_at >= today))
    revenue = await db.scalar(
        select(func.coalesce(func.sum(Order.paid_amount), 0)).where(
            Order.status == OrderStatus.delivered, Order.delivered_at >= today
        )
    )
    return DashboardOut(
        new_orders=counts.get(OrderStatus.new, 0),
        confirmed=counts.get(OrderStatus.confirmed, 0),
        delivering=counts.get(OrderStatus.delivering, 0),
        today_orders=today_orders or 0,
        today_revenue=revenue or Decimal(0),
    )


def _customer_stats():
    orders_count = select(func.count(Order.id)).where(Order.user_id == User.id).scalar_subquery()
    delivered = (
        select(func.coalesce(func.sum(Order.paid_amount), 0))
        .where(Order.user_id == User.id, Order.status == OrderStatus.delivered)
        .scalar_subquery()
    )
    return orders_count, delivered


def _customer_out(user: User, orders_count: int, delivered: Decimal) -> CustomerOut:
    out = CustomerOut.model_validate(user)
    return out.model_copy(update={"orders_count": orders_count, "delivered_total": delivered})


async def customers(db: AsyncSession, f: CustomerFilter) -> tuple[list[CustomerOut], int]:
    conditions = []
    if f.q:
        query = f.q.strip()
        conditions.append(
            or_(
                User.full_name.ilike(f"%{query}%"),
                User.phone.contains(query),
                User.phone2.contains(query),
                User.username.ilike(f"%{query.lstrip('@')}%"),
            )
        )
    total = await db.scalar(select(func.count(User.id)).where(*conditions))
    orders_count, delivered = _customer_stats()
    rows = await db.execute(
        select(User, orders_count, delivered)
        .where(*conditions)
        .order_by(User.id.desc())
        .limit(f.limit)
        .offset(f.offset)
    )
    return [_customer_out(*row) for row in rows], total or 0


async def customer(db: AsyncSession, user_id: int) -> CustomerOut:
    orders_count, delivered = _customer_stats()
    row = (
        await db.execute(select(User, orders_count, delivered).where(User.id == user_id))
    ).first()
    if row is None:
        raise not_found("Mijoz topilmadi")
    return _customer_out(*row)


async def set_blocked(db: AsyncSession, staff: Staff, user_id: int, blocked: bool) -> CustomerOut:
    user = await db.get(User, user_id)
    if user is None:
        raise not_found("Mijoz topilmadi")
    user.is_blocked = blocked
    audit(db, staff.id, "user.block" if blocked else "user.unblock", "user", user_id)
    await db.commit()
    return await customer(db, user_id)
