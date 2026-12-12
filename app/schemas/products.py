"""Mahsulot, rang variantlari, media va ro'yxat filtrlari."""

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.catalog import CategoryShort
from app.schemas.common import Money, Pagination

ProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=250)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]
ColorName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
ColorHex = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$", to_upper=True)]
MAX_STOCK = 1_000_000
Stock = Annotated[int, Field(ge=0, le=MAX_STOCK)]


def check_prices(price: Decimal, old_price: Decimal | None) -> None:
    if old_price is not None and old_price <= price:
        raise ValueError("old_price narxdan katta bo'lishi kerak (chegirmagacha narx)")


def check_colors(colors: Iterable[str | None]) -> None:
    """Bitta variant rangsiz bo'lishi mumkin; bir nechta bo'lsa — hammasida rang, takrorsiz."""
    colors = list(colors)
    if len(colors) > 1 and None in colors:
        raise ValueError("Bir nechta variant bo'lsa, har biriga rang kerak")
    named = [color.lower() for color in colors if color]
    if len(named) != len(set(named)):
        raise ValueError("Rang nomlari takrorlanmasin")


class VariantIn(BaseModel):
    color: ColorName | None = None
    color_hex: ColorHex | None = None
    stock: Stock = Field(description="Omborda nechta bor — majburiy")


class VariantPatch(BaseModel):
    color: ColorName | None = Field(default=None)
    color_hex: ColorHex | None = Field(default=None)
    stock: Stock = Field(default=None)
    is_active: bool = Field(default=None)


class ProductIn(BaseModel):
    name: ProductName
    description: Description = ""
    category_id: int
    brand_id: int
    price: Money
    old_price: Money | None = None
    is_active: bool = True
    variants: list[VariantIn] = Field(min_length=1, max_length=50)
    media_ids: list[int] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _check(self) -> "ProductIn":
        check_prices(self.price, self.old_price)
        check_colors(variant.color for variant in self.variants)
        if len(set(self.media_ids)) != len(self.media_ids):
            raise ValueError("media_ids takrorlanmasin")
        return self


class ProductPatch(BaseModel):
    name: ProductName = Field(default=None)
    description: Description = Field(default=None)
    category_id: int = Field(default=None)
    brand_id: int = Field(default=None)
    price: Money = Field(default=None)
    old_price: Money | None = Field(default=None)
    is_active: bool = Field(default=None)


class GalleryItem(BaseModel):
    media_id: int
    variant_id: int | None = None


class GalleryIn(BaseModel):
    items: list[GalleryItem] = Field(min_length=1, max_length=20)


class Sort(StrEnum):
    top = "top"
    new = "new"
    price_asc = "price_asc"
    price_desc = "price_desc"
    name_asc = "name_asc"
    name_desc = "name_desc"
    discount = "discount"
    rating = "rating"


class ProductFilter(Pagination):
    q: str | None = Field(default=None, max_length=100)
    category_id: int | None = None
    collection_id: int | None = None
    brand_ids: list[int] = Field(default_factory=list)
    price_min: Money | None = None
    price_max: Money | None = None
    discount_min: int | None = Field(default=None, ge=1, le=99)
    in_stock: bool = False
    sort: Sort | None = None


class AdminProductFilter(Pagination):
    ids: list[int] = Field(default_factory=list, max_length=100, description="ids=1&ids=2")
    q: str | None = Field(default=None, max_length=100)
    category_id: int | None = None
    brand_id: int | None = None
    is_active: bool | None = None


class BrandShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MediaOut(BaseModel):
    id: int
    type: str
    status: str
    variant_id: int | None = None
    urls: dict[str, str] | None = None
    hls_url: str | None = None
    poster_url: str | None = None
    duration_sec: int | None = None


class VariantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    color: str | None
    color_hex: str | None
    stock: int


class AdminVariantOut(VariantOut):
    sort_order: int
    is_active: bool


class ProductCard(BaseModel):
    id: int
    name: str
    brand: BrandShort
    image: str | None
    price: Money
    old_price: Money | None
    discount_percent: int
    in_stock: bool
    stock: int  # faol ranglar qoldig'i jami (rangniki — mahsulot sahifasida variants[].stock)
    variants_count: int
    rating_avg: float
    rating_count: int
    is_new: bool
    is_liked: bool = False
    colors: list[str] = Field(default_factory=list, description="4 tagacha rang kodi (#RRGGBB)")
    default_variant_id: int | None = Field(
        default=None, description="Bir bosishda savatga: birinchi mavjud rang; tugagan bo'lsa null"
    )


class ProductDetail(ProductCard):
    description: str
    category_path: list[CategoryShort]
    variants: list[VariantOut]
    media: list[MediaOut]


class AdminProductRow(ProductCard):
    category_id: int
    is_active: bool


class AdminProduct(ProductDetail):
    category_id: int
    brand_id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    variants: list[AdminVariantOut]


class FiltersOut(BaseModel):
    price_min: Money | None
    price_max: Money | None
    brands: list[BrandShort]
