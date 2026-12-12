"""Admin: hisobotlar, audit jurnali, qidiruv statistikasi, Excel eksport va import (faqat admin)."""

from typing import Annotated

from fastapi import APIRouter, Query, UploadFile
from fastapi.responses import Response

from app.api.deps import AdminStaff, DbSession
from app.core.timeutil import tashkent_date
from app.schemas.common import Page
from app.schemas.orders import OrderQuery
from app.schemas.reports import (
    AuditFilter,
    AuditOut,
    ImportResult,
    LowStockQuery,
    Period,
    ProductSales,
    SalesReport,
    SearchQuery,
    SearchReport,
    StockRow,
    TopProductsQuery,
)
from app.services import excel, reports, searches, xlsx

router = APIRouter(tags=["Admin: hisobot, Excel, audit"])
EXCEL_FILE = {200: {"content": {xlsx.MIME: {}}, "description": "Excel (.xlsx) fayl"}}


def _download(content: bytes, name: str) -> Response:
    filename = f"{name}-{tashkent_date().isoformat()}.xlsx"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(content, media_type=xlsx.MIME, headers=headers)


@router.get("/reports/sales", response_model=SalesReport)
async def sales(period: Annotated[Period, Query()], _: AdminStaff, db: DbSession) -> SalesReport:
    """`from`, `to` berilmasa — oxirgi 30 kun; `days` — har kun uchun (grafik)."""
    return await reports.sales(db, period)


@router.get("/reports/products", response_model=list[ProductSales])
async def top_products(
    query: Annotated[TopProductsQuery, Query()], _: AdminStaff, db: DbSession
) -> list[ProductSales]:
    """Eng ko'p sotilgan mahsulotlar (oraliqda yetkazilgan buyurtmalar bo'yicha)."""
    return await reports.top_products(db, query)


@router.get("/reports/stock", response_model=Page[StockRow])
async def low_stock(
    query: Annotated[LowStockQuery, Query()], _: AdminStaff, db: DbSession
) -> Page[StockRow]:
    """Tugayotgan ranglar: qoldig'i `max_stock` dan oshmaganlar."""
    items, total = await reports.low_stock(db, query)
    return Page(items=items, total=total)


@router.get("/reports/searches", response_model=SearchReport)
async def search_report(query: Annotated[SearchQuery, Query()], _: AdminStaff) -> SearchReport:
    """Mijozlar nimani qidirdi va nima topilmadi (oxirgi `days` kun)."""
    return await searches.report(query)


@router.get("/audit", response_model=Page[AuditOut])
async def audit_log(
    filters: Annotated[AuditFilter, Query()], _: AdminStaff, db: DbSession
) -> Page[AuditOut]:
    items, total = await reports.audit_entries(db, filters)
    return Page(items=items, total=total)


@router.get("/export/products", response_class=Response, responses=EXCEL_FILE)
async def export_products(_: AdminStaff, db: DbSession) -> Response:
    return _download(await excel.products_xlsx(db), "mahsulotlar")


@router.get("/export/orders", response_class=Response, responses=EXCEL_FILE)
async def export_orders(
    filters: Annotated[OrderQuery, Query()], _: AdminStaff, db: DbSession
) -> Response:
    return _download(await excel.orders_xlsx(db, filters), "buyurtmalar")


@router.post("/import/products", response_model=ImportResult)
async def import_products(
    file: UploadFile, admin: AdminStaff, db: DbSession, dry_run: bool = False
) -> ImportResult:
    """Eksport faylidan: «Narx», «Eski narx» va to'ldirilgan «Yangi qoldiq» yoziladi.
    Xato bo'lsa hech narsa o'zgarmaydi (422). `dry_run=true` — faqat tekshiradi."""
    return await excel.import_products(db, admin.id, await xlsx.read_upload(file), dry_run)
