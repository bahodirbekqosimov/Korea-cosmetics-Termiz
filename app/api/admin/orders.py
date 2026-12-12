"""Admin: buyurtmalar, holatlar, mijozlar va bosh sahifa (admin va operator)."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query

from app.api.deps import CurrentStaff, DbSession
from app.bot import sender
from app.models.orders import CANCEL_REASONS
from app.schemas.common import Page
from app.schemas.orders import (
    AdminOrderFilter,
    AdminOrderOut,
    CustomerFilter,
    CustomerOut,
    DashboardOut,
    OrderPatch,
    StatusIn,
)
from app.services import backoffice, orders

router = APIRouter(tags=["Admin: buyurtmalar va mijozlar"])


@router.get("/cancel-reasons", response_model=list[str])
async def cancel_reasons(_: CurrentStaff) -> list[str]:
    """Tayyor bekor qilish sabablari — Telegram guruhidagi tugmalar bilan bir xil."""
    return list(CANCEL_REASONS)


@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(_: CurrentStaff, db: DbSession) -> DashboardOut:
    return await backoffice.dashboard(db)


@router.get("/orders", response_model=Page[AdminOrderOut])
async def list_orders(
    filters: Annotated[AdminOrderFilter, Query()], _: CurrentStaff, db: DbSession
) -> Page[AdminOrderOut]:
    items, total = await backoffice.admin_orders(db, filters)
    return Page(items=items, total=total)


@router.get("/orders/{order_id}", response_model=AdminOrderOut)
async def get_order(order_id: int, _: CurrentStaff, db: DbSession) -> AdminOrderOut:
    return await orders.admin_order_out(db, await orders.get_order(db, order_id))


@router.post("/orders/{order_id}/status", response_model=AdminOrderOut)
async def change_status(
    order_id: int, body: StatusIn, staff: CurrentStaff, db: DbSession, tasks: BackgroundTasks
) -> AdminOrderOut:
    """new → confirmed → delivering → delivered; faol holatdan → cancelled (sabab bilan)."""
    order = await orders.change_status(db, order_id, body, staff.id)
    tasks.add_task(sender.order_status_changed, order.id)
    tasks.add_task(sender.refresh_order_message, order.id, staff.full_name)
    return await orders.admin_order_out(db, order)


@router.patch("/orders/{order_id}", response_model=AdminOrderOut)
async def update_order(
    order_id: int, body: OrderPatch, staff: CurrentStaff, db: DbSession
) -> AdminOrderOut:
    return await backoffice.update_order(db, staff, order_id, body.model_dump(exclude_unset=True))


@router.get("/users", response_model=Page[CustomerOut])
async def list_users(
    filters: Annotated[CustomerFilter, Query()], _: CurrentStaff, db: DbSession
) -> Page[CustomerOut]:
    items, total = await backoffice.customers(db, filters)
    return Page(items=items, total=total)


@router.get("/users/{user_id}", response_model=CustomerOut)
async def get_user(user_id: int, _: CurrentStaff, db: DbSession) -> CustomerOut:
    return await backoffice.customer(db, user_id)


@router.post("/users/{user_id}/block", response_model=CustomerOut)
async def block_user(user_id: int, staff: CurrentStaff, db: DbSession) -> CustomerOut:
    return await backoffice.set_blocked(db, staff, user_id, True)


@router.post("/users/{user_id}/unblock", response_model=CustomerOut)
async def unblock_user(user_id: int, staff: CurrentStaff, db: DbSession) -> CustomerOut:
    return await backoffice.set_blocked(db, staff, user_id, False)
