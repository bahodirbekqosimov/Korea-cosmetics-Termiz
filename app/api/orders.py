"""Mijoz: savat va buyurtmalar (ro'yxatdan o'tish shart)."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query

from app.api.deps import DbSession, RegisteredUser
from app.bot import sender
from app.schemas.common import Page, Pagination
from app.schemas.orders import (
    CancelIn,
    CartItemIn,
    CartOut,
    CartSelectIn,
    OrderIn,
    OrderOut,
    OrderShort,
)
from app.services import cart, orders

router = APIRouter(tags=["Mijoz: savat va buyurtma"])


@router.get("/cart", response_model=CartOut)
async def get_cart(user: RegisteredUser, db: DbSession) -> CartOut:
    return await cart.get_cart(db, user)


@router.put("/cart/items/{variant_id}", response_model=CartOut)
async def set_cart_item(
    variant_id: int, body: CartItemIn, user: RegisteredUser, db: DbSession
) -> CartOut:
    """Rang (variant) qo'shish yoki miqdorni o'zgartirish; `quantity: 0` — o'chirish."""
    return await cart.set_item(db, user, variant_id, body.quantity, body.is_selected)


@router.delete("/cart/items", response_model=CartOut)
async def remove_cart_items(
    variant_ids: Annotated[list[int], Query(max_length=100)], user: RegisteredUser, db: DbSession
) -> CartOut:
    return await cart.remove_items(db, user, variant_ids)


@router.post("/cart/select", response_model=CartOut)
async def select_cart(body: CartSelectIn, user: RegisteredUser, db: DbSession) -> CartOut:
    return await cart.select_all(db, user, body.is_selected)


@router.post("/orders", response_model=OrderOut, status_code=201)
async def place_order(
    body: OrderIn, user: RegisteredUser, db: DbSession, tasks: BackgroundTasks
) -> OrderOut:
    """Savatdagi tanlangan qatorlardan; ism va raqamlar profildan. Manzil — ro'yxatdagi
    lokatsiya yoki (`new_location: true`) bot orqali yuborilgan yangi joylashuv."""
    order = await orders.place_order(db, user, body.comment, body.new_location)
    tasks.add_task(sender.new_order, order.id)
    return await orders.order_out(db, order)


@router.get("/orders", response_model=Page[OrderShort])
async def my_orders(
    page: Annotated[Pagination, Query()], user: RegisteredUser, db: DbSession
) -> Page[OrderShort]:
    rows, total = await orders.list_user_orders(db, user, page.limit, page.offset)
    items = [
        OrderShort(
            id=order.id,
            status=order.status,
            total=order.total,
            items_count=count,
            created_at=order.created_at,
        )
        for order, count in rows
    ]
    return Page(items=items, total=total)


@router.get("/orders/{order_id}", response_model=OrderOut)
async def my_order(order_id: int, user: RegisteredUser, db: DbSession) -> OrderOut:
    return await orders.order_out(db, await orders.get_order(db, order_id, user.id))


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(
    order_id: int, body: CancelIn, user: RegisteredUser, db: DbSession, tasks: BackgroundTasks
) -> OrderOut:
    order = await orders.cancel_by_customer(db, user, order_id, body.reason)
    tasks.add_task(sender.cancelled_by_customer, order.id)
    tasks.add_task(sender.refresh_order_message, order.id, "mijoz")
    return await orders.order_out(db, order)
