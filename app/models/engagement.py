"""Mijoz faolligi va vitrina: sevimlilar, kunlik ball, sharhlar, to'plamlar, bannerlar."""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy import true as sql_true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, CreatedAt, IntPK, enum_check


class Like(Base):
    __tablename__ = "likes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True, index=True)
    created_at: Mapped[CreatedAt]


class ProductDailyStat(Base):
    """TOP ball manbai: mahsulotning kunlik ko'rish, like va sotilish soni (Toshkent kuni)."""

    __tablename__ = "product_daily_stats"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True, index=True)
    views: Mapped[int] = mapped_column(server_default=sql_text("0"))
    likes: Mapped[int] = mapped_column(server_default=sql_text("0"))
    purchases: Mapped[int] = mapped_column(server_default=sql_text("0"))


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        UniqueConstraint("product_id", "user_id"),  # mijoz mahsulotga bitta sharh yozadi
    )

    id: Mapped[IntPK]
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int] = mapped_column(SmallInteger)
    text: Mapped[str | None] = mapped_column(Text)
    is_hidden: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    photos: Mapped[list["ReviewPhoto"]] = relationship(
        lazy="raise", order_by="ReviewPhoto.sort_order", cascade="all, delete-orphan"
    )


class ReviewPhoto(Base):
    __tablename__ = "review_photos"

    media_id: Mapped[int] = mapped_column(
        ForeignKey("media.id", ondelete="CASCADE"), primary_key=True
    )
    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"))
    sort_order: Mapped[int] = mapped_column(server_default=sql_text("0"))


class Collection(Base):
    """Vitrina to'plami ("Yangi kelganlar", "Chegirmalar"...); `ends_at` — taymer uchun."""

    __tablename__ = "collections"

    id: Mapped[IntPK]
    title: Mapped[str] = mapped_column(String(100))
    image_id: Mapped[int | None] = mapped_column(ForeignKey("media.id"))
    starts_at: Mapped[datetime | None]
    ends_at: Mapped[datetime | None]
    show_on_home: Mapped[bool] = mapped_column(server_default=sql_true())
    sort_order: Mapped[int] = mapped_column(server_default=sql_text("0"))
    is_active: Mapped[bool] = mapped_column(server_default=sql_true())


class CollectionProduct(Base):
    __tablename__ = "collection_products"

    collection_id: Mapped[int] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), primary_key=True)
    sort_order: Mapped[int] = mapped_column(server_default=sql_text("0"))


class LinkType(StrEnum):
    collection = "collection"
    category = "category"
    product = "product"
    brand = "brand"
    none = "none"


class Banner(Base):
    __tablename__ = "banners"
    __table_args__ = (enum_check("link_type", LinkType),)

    id: Mapped[IntPK]
    image_id: Mapped[int] = mapped_column(ForeignKey("media.id"))
    link_type: Mapped[str] = mapped_column(String(16), server_default=LinkType.none.value)
    link_id: Mapped[int | None]
    starts_at: Mapped[datetime | None]
    ends_at: Mapped[datetime | None]
    sort_order: Mapped[int] = mapped_column(server_default=sql_text("0"))
    is_active: Mapped[bool] = mapped_column(server_default=sql_true())
