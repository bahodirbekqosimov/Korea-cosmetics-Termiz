"""Katalog: media, kategoriya, brend, mahsulot, rang variantlari va galereya."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Computed,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    exists,
    func,
    select,
    text,
    true,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.core.db import Base, CreatedAt, IntPK, enum_check

MONEY = Numeric(12, 2)


class MediaKind(StrEnum):
    image = "image"
    video = "video"


class MediaStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class Media(Base):
    __tablename__ = "media"
    __table_args__ = (enum_check("kind", MediaKind), enum_check("status", MediaStatus))

    id: Mapped[IntPK]
    kind: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(12))
    width: Mapped[int | None]
    height: Mapped[int | None]
    duration_sec: Mapped[int | None]
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[IntPK]
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(100))
    image_id: Mapped[int | None] = mapped_column(ForeignKey("media.id"))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(server_default=true())


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[IntPK]
    name: Mapped[str] = mapped_column(String(100))
    logo_id: Mapped[int | None] = mapped_column(ForeignKey("media.id"))
    is_active: Mapped[bool] = mapped_column(server_default=true())


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price >= 0", name="price"),
        CheckConstraint("old_price IS NULL OR old_price > price", name="old_price"),
    )

    id: Mapped[IntPK]
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"), index=True)
    name: Mapped[str] = mapped_column(String(250))
    description: Mapped[str] = mapped_column(Text, server_default="")
    price: Mapped[Decimal] = mapped_column(MONEY)
    old_price: Mapped[Decimal | None] = mapped_column(MONEY)
    discount_percent: Mapped[int] = mapped_column(
        Computed(
            "CASE WHEN old_price > price "
            "THEN floor((old_price - price) * 100 / old_price)::int ELSE 0 END",
            persisted=True,
        )
    )
    search_text: Mapped[str] = mapped_column(Text, server_default="")
    popularity_score: Mapped[int] = mapped_column(server_default=text("0"))
    rating_avg: Mapped[Decimal] = mapped_column(Numeric(3, 2), server_default=text("0"))
    rating_count: Mapped[int] = mapped_column(server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    sold_out_at: Mapped[datetime | None]  # tugagan payti (worker belgilaydi, qaytsa — xabar)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    brand: Mapped[Brand] = relationship(lazy="raise")
    variants: Mapped[list["ProductVariant"]] = relationship(
        lazy="raise", order_by="(ProductVariant.sort_order, ProductVariant.id)"
    )
    gallery: Mapped[list["ProductMedia"]] = relationship(
        lazy="raise", order_by="ProductMedia.sort_order"
    )


class ProductVariant(Base):
    """Rang (yoki rangsiz yagona variant): o'z qoldig'i va rasmlari bor, narxi mahsulotniki."""

    __tablename__ = "product_variants"
    __table_args__ = (CheckConstraint("stock >= 0", name="stock"),)

    id: Mapped[IntPK]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    color: Mapped[str | None] = mapped_column(String(64))
    color_hex: Mapped[str | None] = mapped_column(String(7))
    stock: Mapped[int] = mapped_column(server_default=text("0"))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(server_default=true())


class ProductMedia(Base):
    """Galereya: media qaysi mahsulotga (va qaysi rangga) tegishli, qaysi tartibda."""

    __tablename__ = "product_media"

    media_id: Mapped[int] = mapped_column(
        ForeignKey("media.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    variant_id: Mapped[int | None] = mapped_column(ForeignKey("product_variants.id"))
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))

    media: Mapped[Media] = relationship(lazy="raise")


_active_variant = (ProductVariant.product_id == Product.id) & ProductVariant.is_active
Product.in_stock = column_property(
    exists().where(_active_variant, ProductVariant.stock > 0).correlate_except(ProductVariant)
)
Product.stock_total = column_property(
    select(func.coalesce(func.sum(ProductVariant.stock), 0))
    .where(_active_variant)
    .correlate_except(ProductVariant)
    .scalar_subquery()
)
Product.variants_count = column_property(
    select(func.count(ProductVariant.id))
    .where(_active_variant)
    .correlate_except(ProductVariant)
    .scalar_subquery()
)

Index("uq_brands_name", func.lower(Brand.name), unique=True)
Index(
    "uq_product_variants_color",
    ProductVariant.product_id,
    func.lower(ProductVariant.color),
    unique=True,
)
Index("ix_products_popularity", Product.popularity_score.desc(), Product.id.desc())
Index(
    "ix_products_search_text",
    Product.search_text,
    postgresql_using="gin",
    postgresql_ops={"search_text": "gin_trgm_ops"},
)
