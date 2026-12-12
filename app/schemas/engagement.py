"""Sharhlar, to'plamlar, bannerlar va home sahifasi."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, computed_field

from app.core.storage import image_url
from app.models import LinkType
from app.schemas.common import Pagination
from app.schemas.products import ProductCard

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ReviewText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: ReviewText | None = None
    photo_ids: list[int] = Field(default_factory=list, max_length=3)


class ReviewPhotoOut(BaseModel):
    id: int  # tahrirlashda `photo_ids` ga qaytariladi
    url: str


class ReviewOut(BaseModel):
    id: int
    rating: int
    text: str | None
    photos: list[ReviewPhotoOut]
    author: str
    created_at: datetime
    is_mine: bool = False


class AdminReviewOut(ReviewOut):
    product_id: int
    user_id: int
    is_hidden: bool


class AdminReviewFilter(Pagination):
    product_id: int | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    is_hidden: bool | None = None


class CollectionIn(BaseModel):
    title: Title
    image_id: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    show_on_home: bool = True
    sort_order: int = 0
    is_active: bool = True


class CollectionPatch(BaseModel):
    title: Title = Field(default=None)
    image_id: int | None = Field(default=None)
    starts_at: datetime | None = Field(default=None)
    ends_at: datetime | None = Field(default=None)
    show_on_home: bool = Field(default=None)
    sort_order: int = Field(default=None)
    is_active: bool = Field(default=None)


class CollectionProductsIn(BaseModel):
    product_ids: list[int] = Field(max_length=500)


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    image_id: int | None = Field(default=None, exclude=True)
    ends_at: datetime | None

    @computed_field
    @property
    def image(self) -> str | None:
        return image_url(self.image_id)


class AdminCollectionOut(CollectionOut):
    image_id: int | None
    starts_at: datetime | None
    show_on_home: bool
    sort_order: int
    is_active: bool
    product_ids: list[int] = []


class HomeCollection(CollectionOut):
    products: list[ProductCard]


class BannerIn(BaseModel):
    image_id: int
    link_type: LinkType = LinkType.none
    link_id: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    sort_order: int = 0
    is_active: bool = True


class BannerPatch(BaseModel):
    image_id: int = Field(default=None)
    link_type: LinkType = Field(default=None)
    link_id: int | None = Field(default=None)
    starts_at: datetime | None = Field(default=None)
    ends_at: datetime | None = Field(default=None)
    sort_order: int = Field(default=None)
    is_active: bool = Field(default=None)


class BannerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    image_id: int = Field(exclude=True)
    link_type: LinkType
    link_id: int | None

    @computed_field
    @property
    def image(self) -> str | None:
        return image_url(self.image_id, "l")


class AdminBannerOut(BannerOut):
    image_id: int
    starts_at: datetime | None
    ends_at: datetime | None
    sort_order: int
    is_active: bool


class HomeOut(BaseModel):
    banners: list[BannerOut]
    collections: list[HomeCollection]
