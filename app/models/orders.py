"""Savat va buyurtmalar: to'lov yetkazilganda (naqd yoki karta), holatni operator o'zgartiradi."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import BigInteger, Double, ForeignKey, Identity, Index, String, Text, true
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, CreatedAt, IntPK, enum_check
from app.models.catalog import MONEY


class OrderStatus(StrEnum):
    new = "new"
    confirmed = "confirmed"
    delivering = "delivering"
    delivered = "delivered"
    cancelled = "cancelled"


class PaymentMethod(StrEnum):
    cash = "cash"
    card = "card"


# Tayyor bekor qilish sabablari: guruh tugmalari va panel (GET /admin/cancel-reasons).
# Tartibi tugma raqami bilan bog'liq — yangisini oxiriga qo'shing.
CANCEL_REASONS = (
    "Masofa uzoq",
    "Mahsulot tugagan",
    "Buyurtmada xatolik bor",
    "Mijoz javob bermadi",
    "Mijoz rad etdi",
)


class CancelledBy(StrEnum):
    customer = "customer"
    staff = "staff"


class CartItem(Base):
    __tablename__ = "cart_items"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"), primary_key=True)
    quantity: Mapped[int]
    is_selected: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[CreatedAt]


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        enum_check("status", OrderStatus),
        enum_check("payment_method", PaymentMethod),
        enum_check("cancelled_by", CancelledBy),
        Index("ix_orders_user_created", "user_id", "created_at"),
        Index("ix_orders_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(start=1001), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(12), server_default=OrderStatus.new.value)
    full_name: Mapped[str] = mapped_column(String(128))
    phone: Mapped[str] = mapped_column(String(16))
    phone2: Mapped[str | None] = mapped_column(String(16))
    latitude: Mapped[float | None] = mapped_column(Double)
    longitude: Mapped[float | None] = mapped_column(Double)
    comment: Mapped[str | None] = mapped_column(Text)
    items_total: Mapped[Decimal] = mapped_column(MONEY)
    discount: Mapped[Decimal] = mapped_column(MONEY)
    total: Mapped[Decimal] = mapped_column(MONEY)
    payment_method: Mapped[str | None] = mapped_column(String(8))
    paid_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    courier_name: Mapped[str | None] = mapped_column(String(100))
    staff_note: Mapped[str | None] = mapped_column(Text)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_by: Mapped[str | None] = mapped_column(String(8))
    admin_message_id: Mapped[int | None] = mapped_column(BigInteger)  # guruhdagi xabar
    created_at: Mapped[CreatedAt]
    confirmed_at: Mapped[datetime | None]
    delivering_at: Mapped[datetime | None]
    delivered_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]

    items: Mapped[list["OrderItem"]] = relationship(lazy="raise", order_by="OrderItem.id")

    @property
    def location(self) -> dict[str, float] | None:
        if self.latitude is None or self.longitude is None:
            return None
        return {"latitude": self.latitude, "longitude": self.longitude}

    @property
    def map_url(self) -> str | None:
        if self.latitude is None or self.longitude is None:
            return None
        return f"https://maps.google.com/?q={self.latitude},{self.longitude}"


class OrderItem(Base):
    """Buyurtma paytidagi nom va narx nusxasi (keyin mahsulot o'zgarsa ham saqlanadi)."""

    __tablename__ = "order_items"

    id: Mapped[IntPK]
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    product_name: Mapped[str] = mapped_column(String(250))
    color: Mapped[str | None] = mapped_column(String(64))
    price: Mapped[Decimal] = mapped_column(MONEY)
    old_price: Mapped[Decimal | None] = mapped_column(MONEY)
    quantity: Mapped[int] = mapped_column(server_default=sql_text("1"))
