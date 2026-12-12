"""Savat, buyurtma va admin buyurtma/mijoz sxemalari."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import OrderStatus, PaymentMethod
from app.schemas.common import Money, Pagination
from app.schemas.users import Location

Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class CartItemIn(BaseModel):
    quantity: int = Field(default=None, ge=0, le=99)
    is_selected: bool = Field(default=None)


class CartSelectIn(BaseModel):
    is_selected: bool


class CartLine(BaseModel):
    variant_id: int
    product_id: int
    name: str
    color: str | None
    image: str | None
    price: Money
    old_price: Money | None
    quantity: int
    available_qty: int
    is_selected: bool
    line_total: Money


class CartSummary(BaseModel):
    selected_qty: int
    items_total: Money
    discount: Money
    total: Money


class CartOut(BaseModel):
    items: list[CartLine]
    summary: CartSummary


class OrderIn(BaseModel):
    comment: Comment | None = None
    new_location: bool = Field(
        default=False,
        description="true — bot orqali yuborilgan yangi manzilga; false — ro'yxatdagi manzilga",
    )


class CancelIn(BaseModel):
    reason: Comment | None = None


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    variant_id: int
    product_name: str
    color: str | None
    price: Money
    old_price: Money | None
    quantity: int
    image: str | None = None


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: OrderStatus
    items: list[OrderItemOut]
    items_total: Money
    discount: Money
    total: Money
    full_name: str
    phone: str
    phone2: str | None
    location: Location | None
    comment: str | None
    payment_method: PaymentMethod | None
    paid_amount: Money | None
    cancel_reason: str | None
    created_at: datetime
    confirmed_at: datetime | None
    delivering_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None


class OrderShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: OrderStatus
    total: Money
    items_count: int
    created_at: datetime


class AdminOrderOut(OrderOut):
    user_id: int
    courier_name: str | None
    staff_note: str | None
    cancelled_by: str | None


class StatusIn(BaseModel):
    status: OrderStatus
    payment_method: PaymentMethod | None = None
    paid_amount: Money | None = None
    courier_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None
    ) = None
    reason: Comment | None = None


class OrderPatch(BaseModel):
    staff_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = (
        Field(default=None)
    )
    courier_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None
    ) = Field(default=None)


class OrderQuery(BaseModel):
    """Admin buyurtmalar filtri (ro'yxat va Excel eksport uchun umumiy)."""

    status: OrderStatus | None = None
    date_from: date | None = Field(default=None, alias="from")
    date_to: date | None = Field(default=None, alias="to")
    q: str | None = Field(default=None, max_length=32, description="buyurtma raqami yoki telefon")


class AdminOrderFilter(OrderQuery, Pagination):
    pass


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    telegram_id: int
    full_name: str
    username: str | None
    phone: str | None
    phone2: str | None
    location: Location | None
    is_registered: bool
    is_blocked: bool
    created_at: datetime
    orders_count: int = 0
    delivered_total: Money = 0


class CustomerFilter(Pagination):
    q: str | None = Field(default=None, max_length=64, description="ism, telefon yoki username")


class DashboardOut(BaseModel):
    new_orders: int
    confirmed: int
    delivering: int
    today_orders: int
    today_revenue: Money
