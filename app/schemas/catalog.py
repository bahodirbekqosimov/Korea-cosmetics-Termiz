"""Kategoriya va brend sxemalari (mijoz va admin)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, computed_field

from app.core.storage import image_url

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class CategoryIn(BaseModel):
    name: Name
    parent_id: int | None = None
    image_id: int | None = None
    sort_order: int = 0
    is_active: bool = True


class CategoryPatch(BaseModel):
    """Faqat yuborilgan maydonlar o'zgaradi; `parent_id: null` — ildizga ko'chirish."""

    name: Name = Field(default=None)
    parent_id: int | None = Field(default=None)
    image_id: int | None = Field(default=None)
    sort_order: int = Field(default=None)
    is_active: bool = Field(default=None)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None
    name: str
    image_id: int | None
    sort_order: int
    is_active: bool

    @computed_field
    @property
    def image(self) -> str | None:
        return image_url(self.image_id)


class CategoryNode(BaseModel):
    id: int
    name: str
    image: str | None
    children: list["CategoryNode"] = []


class CategoryShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class BrandIn(BaseModel):
    name: Name
    logo_id: int | None = None
    is_active: bool = True


class BrandPatch(BaseModel):
    name: Name = Field(default=None)
    logo_id: int | None = Field(default=None)
    is_active: bool = Field(default=None)


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    logo_id: int | None = Field(default=None, exclude=True)

    @computed_field
    @property
    def logo(self) -> str | None:
        return image_url(self.logo_id)


class AdminBrandOut(BrandOut):
    logo_id: int | None
    is_active: bool
