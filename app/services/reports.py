"""Admin hisobotlari: sotuv, eng ko'p sotilganlar, tugayotgan qoldiq va audit jurnali."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Date, cast, distinct, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import day_start
from app.models import AuditLog, Order, OrderItem, OrderStatus, Product, ProductVariant, Staff
from app.schemas.reports import (
    AuditFilter,
    AuditOut,
    DayStat,
    LowStockQuery,
    OrderCounts,
    Period,
    ProductSales,
    SalesReport,
    StaffShort,
    StockRow,
    TopProductsQuery,
)

CENT = Decimal("0.01")


def in_days(column: Any, start: date | None, end: date | None) -> list[ColumnElement[bool]]:
    """`column` Toshkent kunlari bo'yicha [start, end] ichida (chekka berilmasa — cheklanmaydi)."""
    conditions = []
    if start is not None:
        conditions.append(column >= day_start(start))
    if end is not None:
        conditions.append(column < day_start(end + timedelta(days=1)))
    return conditions


def _local_day(column: Any) -> ColumnElement[date]:
    return cast(func.timezone(text("INTERVAL '+05:00'"), column), Date)


def _delivered(period: Period) -> list[ColumnElement[bool]]:
    return [
        Order.status == OrderStatus.delivered,
        *in_days(Order.delivered_at, period.date_from, period.date_to),
    ]


async def sales(db: AsyncSession, period: Period) -> SalesReport:
    """Buyurtmalar — oraliqda yaratilganlar (joriy holati bilan);
    tushum, sotilgan dona — oraliqda yetkazilganlar bo'yicha."""
    created = in_days(Order.created_at, period.date_from, period.date_to)
    delivered = _delivered(period)
    by_status = select(Order.status, func.count()).where(*created).group_by(Order.status)
    statuses = dict((await db.execute(by_status)).all())
    payments = {
        method: amount
        for method, amount in await db.execute(
            select(Order.payment_method, func.coalesce(func.sum(Order.paid_amount), 0))
            .where(*delivered)
            .group_by(Order.payment_method)
        )
    }
    items_sold = await db.scalar(
        select(func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .where(*delivered)
    )
    created_day = _local_day(Order.created_at)
    by_day = select(created_day, func.count()).where(*created).group_by(created_day)
    created_by_day = dict((await db.execute(by_day)).all())
    delivered_day = _local_day(Order.delivered_at)
    delivered_by_day = {
        day: (count, amount)
        for day, count, amount in await db.execute(
            select(delivered_day, func.count(), func.coalesce(func.sum(Order.paid_amount), 0))
            .where(*delivered)
            .group_by(delivered_day)
        )
    }
    days = []
    for offset in range((period.date_to - period.date_from).days + 1):
        day = period.date_from + timedelta(days=offset)
        count, amount = delivered_by_day.get(day, (0, Decimal(0)))
        days.append(
            DayStat(day=day, orders=created_by_day.get(day, 0), delivered=count, revenue=amount)
        )
    revenue = sum(payments.values(), Decimal(0))
    delivered_count = sum(count for count, _ in delivered_by_day.values())
    average = (revenue / delivered_count).quantize(CENT) if delivered_count else Decimal(0)
    return SalesReport(
        date_from=period.date_from,
        date_to=period.date_to,
        orders=OrderCounts(
            total=sum(statuses.values()), **{s.value: statuses.get(s, 0) for s in OrderStatus}
        ),
        delivered=delivered_count,
        revenue=revenue,
        cash=payments.get("cash", Decimal(0)),
        card=payments.get("card", Decimal(0)),
        average_check=average,
        items_sold=items_sold or 0,
        days=days,
    )


async def top_products(db: AsyncSession, query: TopProductsQuery) -> list[ProductSales]:
    """Oraliqda yetkazilgan buyurtmalardagi mahsulotlar: soni va summasi (sotilgan narxda)."""
    quantity = func.sum(OrderItem.quantity)
    revenue = func.sum(OrderItem.price * OrderItem.quantity)
    rows = await db.execute(
        select(
            Product.id.label("product_id"),
            Product.name,
            quantity.label("quantity"),
            revenue.label("revenue"),
            func.count(distinct(OrderItem.order_id)).label("orders"),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(*_delivered(query))
        .group_by(Product.id)
        .order_by(quantity.desc(), revenue.desc(), Product.id)
        .limit(query.limit)
    )
    return [ProductSales(**row._mapping) for row in rows]


async def low_stock(db: AsyncSession, query: LowStockQuery) -> tuple[list[StockRow], int]:
    """Sotuvdagi mahsulotlarning qoldig'i `max_stock` dan oshmagan ranglari — kamidan boshlab."""
    stmt = (
        select(
            ProductVariant.id.label("variant_id"),
            ProductVariant.product_id,
            Product.name,
            ProductVariant.color,
            ProductVariant.stock,
        )
        .join(Product, Product.id == ProductVariant.product_id)
        .where(Product.is_active, ProductVariant.is_active, ProductVariant.stock <= query.max_stock)
    )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await db.execute(
        stmt.order_by(ProductVariant.stock, Product.name, ProductVariant.id)
        .limit(query.limit)
        .offset(query.offset)
    )
    return [StockRow(**row._mapping) for row in rows], total or 0


async def audit_entries(db: AsyncSession, f: AuditFilter) -> tuple[list[AuditOut], int]:
    conditions = in_days(AuditLog.created_at, f.date_from, f.date_to)
    if f.staff_id is not None:
        conditions.append(AuditLog.staff_id == f.staff_id)
    if f.entity:
        conditions.append(AuditLog.entity == f.entity)
    if f.entity_id is not None:
        conditions.append(AuditLog.entity_id == f.entity_id)
    total = await db.scalar(select(func.count(AuditLog.id)).where(*conditions))
    rows = await db.execute(
        select(AuditLog, Staff)
        .outerjoin(Staff, Staff.id == AuditLog.staff_id)
        .where(*conditions)
        .order_by(AuditLog.id.desc())
        .limit(f.limit)
        .offset(f.offset)
    )
    items = [
        AuditOut(
            id=log.id,
            staff=staff and StaffShort.model_validate(staff),
            action=log.action,
            entity=log.entity,
            entity_id=log.entity_id,
            details=log.details,
            created_at=log.created_at,
        )
        for log, staff in rows
    ]
    return items, total or 0
