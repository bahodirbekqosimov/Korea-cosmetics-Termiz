"""Mijoz: katalog — kategoriyalar, brendlar, mahsulotlar (token shart emas)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbSession, OptionalUser
from app.schemas.catalog import BrandOut, CategoryNode
from app.schemas.common import Page
from app.schemas.products import FiltersOut, ProductCard, ProductDetail, ProductFilter
from app.services import catalog, listing, searches

router = APIRouter(tags=["Mijoz: katalog"])
Filters = Annotated[ProductFilter, Query()]


@router.get("/categories", response_model=list[CategoryNode])
async def categories(db: DbSession) -> list[CategoryNode]:
    return (await catalog.load_index(db)).tree()


@router.get("/brands", response_model=list[BrandOut])
async def brands(db: DbSession) -> list[BrandOut]:
    return [BrandOut.model_validate(b) for b in await catalog.list_brands(db, only_active=True)]


@router.get("/products", response_model=Page[ProductCard])
async def products(filters: Filters, user: OptionalUser, db: DbSession) -> Page[ProductCard]:
    """Token bilan qidirilsa (`q`), so'rov mijozning qidiruv tarixiga yoziladi."""
    items, total = await listing.list_products(db, filters, user and user.id)
    await searches.record(user and user.id, filters, total)
    return Page(items=items, total=total)


@router.get("/products/filters", response_model=FiltersOut)
async def product_filters(filters: Filters, db: DbSession) -> FiltersOut:
    return await listing.product_filters(db, filters)


@router.get("/products/{product_id}", response_model=ProductDetail)
async def product(product_id: int, user: OptionalUser, db: DbSession) -> ProductDetail:
    """Token bilan ochilsa, mahsulot TOP balliga +1 (mijoz × mahsulot × kun — bir marta)."""
    return await listing.product_detail(db, product_id, user and user.id)


@router.get("/products/{product_id}/similar", response_model=list[ProductCard])
async def similar(product_id: int, user: OptionalUser, db: DbSession) -> list[ProductCard]:
    return await listing.similar_products(db, product_id, user and user.id)
