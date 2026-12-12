"""Umumiy sxemalar: sahifalangan ro'yxat va pul."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, PlainSerializer

# So'm, 2 xona kasr; JSON'da son bo'lib chiqadi
Money = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]


class Page[T](BaseModel):
    items: list[T]
    total: int


class Pagination(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
