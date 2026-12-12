"""Hisobotlar, audit jurnali, Excel import natijasi va qidiruv statistikasi."""

from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.timeutil import tashkent_date
from app.schemas.common import Money, Pagination
from app.schemas.products import MAX_STOCK

MAX_PERIOD_DAYS = 366


class Period(BaseModel):
    """Sana oralig'i (Toshkent kunlari, ikkala chekka ham kiradi). Berilmasa — oxirgi 30 kun."""

    date_from: date | None = Field(default=None, alias="from")
    date_to: date | None = Field(default=None, alias="to")

    @model_validator(mode="after")
    def _defaults(self) -> "Period":
        self.date_to = self.date_to or tashkent_date()
        self.date_from = self.date_from or self.date_to - timedelta(days=29)
        if self.date_from > self.date_to:
            raise ValueError("from sanasi to sanasidan keyin bo'lmasin")
        if (self.date_to - self.date_from).days >= MAX_PERIOD_DAYS:
            raise ValueError(f"Oraliq {MAX_PERIOD_DAYS} kundan oshmasin")
        return self


class TopProductsQuery(Period):
    limit: int = Field(default=20, ge=1, le=100)


class OrderCounts(BaseModel):
    total: int
    new: int
    confirmed: int
    delivering: int
    delivered: int
    cancelled: int


class DayStat(BaseModel):
    day: date
    orders: int
    delivered: int
    revenue: Money


class SalesReport(BaseModel):
    date_from: date
    date_to: date
    orders: OrderCounts
    delivered: int
    revenue: Money
    cash: Money
    card: Money
    average_check: Money
    items_sold: int
    days: list[DayStat]


class ProductSales(BaseModel):
    product_id: int
    name: str
    quantity: int
    revenue: Money
    orders: int


class LowStockQuery(Pagination):
    max_stock: int = Field(default=3, ge=0, le=MAX_STOCK)


class StockRow(BaseModel):
    variant_id: int
    product_id: int
    name: str
    color: str | None
    stock: int


class AuditFilter(Pagination):
    staff_id: int | None = None
    entity: str | None = Field(default=None, max_length=32)
    entity_id: int | None = None
    date_from: date | None = Field(default=None, alias="from")
    date_to: date | None = Field(default=None, alias="to")


class StaffShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str


class AuditOut(BaseModel):
    id: int
    staff: StaffShort | None
    action: str
    entity: str
    entity_id: int | None
    details: dict[str, Any]
    created_at: datetime


class ImportResult(BaseModel):
    rows: int
    stock_changed: int
    price_changed: int
    applied: bool


class SearchQuery(BaseModel):
    days: int = Field(default=7, ge=1, le=30)
    limit: int = Field(default=20, ge=1, le=100)


class SearchStat(BaseModel):
    query: str
    count: int


class SearchReport(BaseModel):
    top: list[SearchStat]
    not_found: list[SearchStat]
