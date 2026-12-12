"""Buyurtma: savatdan yaratish, holatlar, bekor qilish; qoldiq va TOP ball shu yerda o'zgaradi."""

from decimal import Decimal

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError, not_found
from app.core.redis import rate_limit
from app.core.timeutil import now
from app.models import (
    CancelledBy,
    CartItem,
    Order,
    OrderItem,
    OrderStatus,
    Product,
    ProductVariant,
    User,
)
from app.schemas.orders import AdminOrderOut, OrderOut, StatusIn
from app.services.audit import audit
from app.services.cards import covers
from app.services.listing import visible_product_ids
from app.services.popularity import add_points

MAX_ACTIVE_ORDERS = 2
ACTIVE = (OrderStatus.new, OrderStatus.confirmed, OrderStatus.delivering)
TRANSITIONS = {
    OrderStatus.new: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.delivering, OrderStatus.cancelled},
    OrderStatus.delivering: {OrderStatus.delivered, OrderStatus.cancelled},
}


async def order_out[T: OrderOut](db: AsyncSession, order: Order, schema: type[T] = OrderOut) -> T:
    out = schema.model_validate(order)
    images = await covers(db, list({item.product_id for item in order.items}))
    for item in out.items:
        item.image = images.get(item.product_id)
    return out


async def place_order(
    db: AsyncSession, user: User, comment: str | None, new_location: bool = False
) -> Order:
    """Manzil: ro'yxatdagi lokatsiya yoki bot orqali yuborilgan yangi joylashuv (bir martalik)."""
    await rate_limit(f"order:{user.id}", limit=5, window=3600)
    await db.execute(select(func.pg_advisory_xact_lock(user.id)))
    active = select(func.count()).where(Order.user_id == user.id, Order.status.in_(ACTIVE))
    if await db.scalar(active) >= MAX_ACTIVE_ORDERS:
        raise AppError(
            409,
            "too_many_active_orders",
            f"{MAX_ACTIVE_ORDERS} tadan ortiq faol buyurtma bo'lmaydi",
        )
    selected = select(CartItem).where(CartItem.user_id == user.id, CartItem.is_selected)
    items = list(await db.scalars(selected))
    if not items:
        raise AppError(409, "cart_empty", "Savatda tanlangan mahsulot yo'q")
    if new_location and user.delivery_location is None:
        raise AppError(409, "location_required", "Yangi manzilni bot orqali yuboring")
    latitude, longitude = (
        (user.delivery_latitude, user.delivery_longitude)
        if new_location
        else (user.latitude, user.longitude)
    )
    locked = select(ProductVariant).where(ProductVariant.id.in_([i.variant_id for i in items]))
    variants = {
        v.id: v for v in await db.scalars(locked.order_by(ProductVariant.id).with_for_update())
    }
    products = {
        p.id: p
        for p in await db.scalars(
            select(Product).where(Product.id.in_({v.product_id for v in variants.values()}))
        )
    }
    visible = await visible_product_ids(db, list(products))
    problems = []
    for item in items:
        variant = variants[item.variant_id]
        available = variant.stock if variant.is_active and variant.product_id in visible else 0
        if available < item.quantity:
            color = f" ({variant.color})" if variant.color else ""
            problems.append(f"{products[variant.product_id].name}{color}: {available} dona")
    if problems:
        raise AppError(409, "insufficient_stock", "Omborda yetarli emas — " + "; ".join(problems))

    lines = []
    for item in items:
        variant = variants[item.variant_id]
        product = products[variant.product_id]
        variant.stock -= item.quantity
        lines.append(
            OrderItem(
                product_id=product.id,
                variant_id=variant.id,
                product_name=product.name,
                color=variant.color,
                price=product.price,
                old_price=product.old_price,
                quantity=item.quantity,
            )
        )
    items_total = sum(((i.old_price or i.price) * i.quantity for i in lines), Decimal(0))
    total = sum((i.price * i.quantity for i in lines), Decimal(0))
    order = Order(
        user_id=user.id,
        full_name=user.full_name,
        phone=user.phone,
        phone2=user.phone2,
        latitude=latitude,
        longitude=longitude,
        comment=comment,
        items_total=items_total,
        discount=items_total - total,
        total=total,
        status=OrderStatus.new,
        items=lines,
    )
    db.add(order)
    if new_location:  # yangi manzil bir marta ishlatiladi
        user.delivery_latitude = user.delivery_longitude = user.delivery_location_at = None
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id, CartItem.is_selected))
    await db.commit()
    return order


async def _locked(db: AsyncSession, order_id: int, user_id: int | None = None) -> Order:
    stmt = select(Order).where(Order.id == order_id).options(selectinload(Order.items))
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)
    order = await db.scalar(
        stmt.with_for_update(of=Order).execution_options(populate_existing=True)
    )
    if order is None:
        raise not_found("Buyurtma topilmadi")
    return order


async def _cancel(db: AsyncSession, order: Order, by: CancelledBy, reason: str | None) -> None:
    for item in order.items:  # qoldiq omborga qaytadi
        stock = ProductVariant.stock + item.quantity
        await db.execute(
            update(ProductVariant).where(ProductVariant.id == item.variant_id).values(stock=stock)
        )
    order.status, order.cancel_reason, order.cancelled_by = OrderStatus.cancelled, reason, by
    order.cancelled_at = now()


async def cancel_by_customer(
    db: AsyncSession, user: User, order_id: int, reason: str | None
) -> Order:
    order = await _locked(db, order_id, user.id)
    if order.status != OrderStatus.new:
        raise AppError(
            409,
            "invalid_transition",
            "Tasdiqlangan buyurtmani bekor qilish uchun operatorga yozing",
        )
    await _cancel(db, order, CancelledBy.customer, reason)
    await db.commit()
    return order


async def accept(db: AsyncSession, order_id: int, by: dict) -> Order:
    """Guruhdagi "Qabul qilish": yangi yoki tasdiqlangan buyurtma darhol yo'lga chiqadi."""
    order = await _locked(db, order_id)
    if order.status not in (OrderStatus.new, OrderStatus.confirmed):
        detail = f"{order.status} holatidagi buyurtma qabul qilinmaydi"
        raise AppError(409, "invalid_transition", detail)
    moment = now()
    order.confirmed_at = order.confirmed_at or moment
    order.status, order.delivering_at = OrderStatus.delivering, moment
    audit(db, None, "order.delivering", "order", order.id, by)
    await db.commit()
    return order


async def change_status(
    db: AsyncSession,
    order_id: int,
    data: StatusIn,
    staff_id: int | None = None,
    by: dict | None = None,
) -> Order:
    """Xodim (panel, `staff_id`) yoki guruhdagi tugma (`by` — Telegram foydalanuvchisi)."""
    order = await _locked(db, order_id)
    target = data.status
    if target not in TRANSITIONS.get(OrderStatus(order.status), set()):
        raise AppError(409, "invalid_transition", f"{order.status} → {target} o'tishi mumkin emas")
    if target == OrderStatus.cancelled:
        if not data.reason:
            raise AppError(422, "validation_error", "reason: bekor qilish sababi majburiy")
        await _cancel(db, order, CancelledBy.staff, data.reason)
    elif target == OrderStatus.delivered:
        if data.payment_method is None:
            raise AppError(422, "validation_error", "payment_method: naqd yoki karta tanlanmagan")
        order.payment_method = data.payment_method
        order.paid_amount = data.paid_amount if data.paid_amount is not None else order.total
        for product_id in {item.product_id for item in order.items}:
            await add_points(db, product_id, "purchases")
    if data.courier_name:
        order.courier_name = data.courier_name
    if target != OrderStatus.cancelled:
        order.status = target
        setattr(order, f"{target}_at", now())
    audit(db, staff_id, f"order.{target}", "order", order.id, by)
    await db.commit()
    return order


async def list_user_orders(
    db: AsyncSession, user: User, limit: int, offset: int
) -> tuple[list[tuple[Order, int]], int]:
    count = select(func.count(OrderItem.id)).where(OrderItem.order_id == Order.id).scalar_subquery()
    total = await db.scalar(select(func.count()).where(Order.user_id == user.id))
    rows = await db.execute(
        select(Order, count)
        .where(Order.user_id == user.id)
        .order_by(Order.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(order, items) for order, items in rows], total or 0


async def get_order(db: AsyncSession, order_id: int, user_id: int | None = None) -> Order:
    stmt = select(Order).where(Order.id == order_id).options(selectinload(Order.items))
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)
    order = await db.scalar(stmt.execution_options(populate_existing=True))
    if order is None:
        raise not_found("Buyurtma topilmadi")
    return order


async def admin_order_out(db: AsyncSession, order: Order) -> AdminOrderOut:
    return await order_out(db, order, AdminOrderOut)
