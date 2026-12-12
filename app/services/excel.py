"""Excel: mahsulotlar va buyurtmalar eksporti; eksport faylidan qoldiq va narx importi.

Import faqat mavjud rang variantlarini yangilaydi (yangi mahsulotga rasm kerak — paneldan).
"Yangi qoldiq" to'ldirilgan qatorda "Qoldiq" bazadagiga teng bo'lishi shart: eksportdan keyin
buyurtma tushgan bo'lsa, eski son yozilib, sotilgan mahsulot qaytib qolmasin."""

import asyncio
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.models import Order, Product, ProductVariant
from app.schemas.orders import OrderQuery
from app.schemas.products import MAX_STOCK, check_prices
from app.schemas.reports import ImportResult
from app.services.audit import audit
from app.services.backoffice import order_conditions
from app.services.catalog import load_index
from app.services.listing import with_brand
from app.services.xlsx import read_xlsx, write_xlsx

VARIANT_ID, PRICE, OLD_PRICE = "Variant ID", "Narx", "Eski narx"
STOCK, NEW_STOCK = "Qoldiq", "Yangi qoldiq"
PRODUCT_COLUMNS = [
    ("Mahsulot ID", 12), (VARIANT_ID, 11), ("Nomi", 45), ("Brend", 16), ("Kategoriya", 28),
    ("Rang", 14), ("Faol", 7), (PRICE, 12), (OLD_PRICE, 12), (STOCK, 9), (NEW_STOCK, 13),
]  # fmt: skip
ORDER_COLUMNS = [
    ("Buyurtma", 10), ("Sana", 17), ("Holat", 14), ("Mijoz", 22), ("Telefon", 15),
    ("Telefon 2", 15), ("Mahsulotlar", 50), ("Soni", 6), ("Summa", 12), ("Chegirma", 11),
    ("Jami", 12), ("To'lov", 8), ("To'langan", 12), ("Kuryer", 16), ("Lokatsiya", 30),
    ("Izoh", 30), ("Operator izohi", 30), ("Bekor qilish sababi", 24),
]  # fmt: skip
STATUS_NAMES = {
    "new": "Yangi",
    "confirmed": "Tasdiqlangan",
    "delivering": "Yo'lda",
    "delivered": "Yetkazilgan",
    "cancelled": "Bekor qilingan",
}
PAYMENT_NAMES = {"cash": "Naqd", "card": "Karta"}
IMPORT_MAX_ROWS = 5000
MAX_ERRORS = 20
MAX_MONEY = Decimal("9999999999.99")
CENT = Decimal("0.01")
_TEXT_NUMBER = re.compile(r"\d+(?:[.,]\d{1,2})?")  # "189 000", "98000,5"


def _product_row(product: Product, variant: ProductVariant, category: str) -> tuple[Any, ...]:
    return (
        product.id, variant.id, product.name, product.brand.name, category, variant.color,
        product.is_active and variant.is_active, product.price, product.old_price, variant.stock,
        None,
    )  # fmt: skip


async def products_xlsx(db: AsyncSession) -> bytes:
    """Har rang (variant) — alohida qator; nofaollari ham."""
    index = await load_index(db)
    stmt = with_brand(select(Product)).options(selectinload(Product.variants))
    rows = []
    for product in await db.scalars(stmt.order_by(Product.id)):
        category = " / ".join(c.name for c in index.path(product.category_id))
        rows.extend(_product_row(product, variant, category) for variant in product.variants)
    return await asyncio.to_thread(write_xlsx, "Mahsulotlar", PRODUCT_COLUMNS, rows)


def _order_row(order: Order) -> tuple[Any, ...]:
    goods = "; ".join(
        f"{item.product_name}{f' ({item.color})' if item.color else ''} × {item.quantity}"
        for item in order.items
    )
    return (
        order.id, order.created_at, STATUS_NAMES[order.status], order.full_name, order.phone,
        order.phone2, goods, sum(item.quantity for item in order.items), order.items_total,
        order.discount, order.total, PAYMENT_NAMES.get(order.payment_method or ""),
        order.paid_amount, order.courier_name, order.map_url, order.comment, order.staff_note,
        order.cancel_reason,
    )  # fmt: skip


async def orders_xlsx(db: AsyncSession, f: OrderQuery) -> bytes:
    stmt = select(Order).where(*order_conditions(f)).options(selectinload(Order.items))
    rows = [_order_row(order) for order in await db.scalars(stmt.order_by(Order.id.desc()))]
    return await asyncio.to_thread(write_xlsx, "Buyurtmalar", ORDER_COLUMNS, rows)


@dataclass
class _Line:
    number: int  # Excel'dagi qator raqami
    variant_id: int
    stock: int | None
    new_stock: int | None
    price: Decimal | None
    old_price: Decimal | None


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _number(value: Any, column: str) -> Decimal:
    if _empty(value):
        raise ValueError(f"«{column}» to'ldirilmagan")
    text = re.sub(r"\s", "", value) if isinstance(value, str) else ""
    if isinstance(value, int | float | Decimal) and not isinstance(value, bool):
        number = Decimal(str(value))
    elif _TEXT_NUMBER.fullmatch(text):
        number = Decimal(text.replace(",", "."))
    else:
        raise ValueError(f"«{column}» son bo'lishi kerak")
    if not number.is_finite():
        raise ValueError(f"«{column}» son bo'lishi kerak")
    return number


def _integer(value: Any, column: str, high: int = MAX_STOCK) -> int:
    number = _number(value, column)
    if not 0 <= number <= high or number != number.to_integral_value():
        raise ValueError(f"«{column}» 0..{high} oralig'idagi butun son bo'lishi kerak")
    return int(number)


def _money(value: Any, column: str) -> Decimal:
    number = _number(value, column)
    if not 0 <= number <= MAX_MONEY:
        raise ValueError(f"«{column}» 0 dan {MAX_MONEY} gacha bo'lishi kerak")
    return number.quantize(CENT, ROUND_HALF_UP)


def _optional[T](value: Any, parse: Callable[[Any, str], T], column: str) -> T | None:
    return None if _empty(value) else parse(value, column)


def _check(errors: list[str]) -> None:
    if errors:
        more = f"\n… yana {len(errors) - MAX_ERRORS} ta xato" if len(errors) > MAX_ERRORS else ""
        raise AppError(422, "validation_error", "\n".join(errors[:MAX_ERRORS]) + more)


def _parse(rows: list[tuple[Any, ...]]) -> tuple[list[_Line], set[str]]:
    header = {str(v).strip(): n for n, v in enumerate(rows[0] if rows else ()) if not _empty(v)}
    if VARIANT_ID not in header:
        _check([f"«{VARIANT_ID}» ustuni topilmadi — eksport qilingan fayldan foydalaning"])
    if NEW_STOCK in header and STOCK not in header:
        _check([f"«{STOCK}» ustunini o'chirmang: u eksportdan keyingi o'zgarishni tekshiradi"])
    lines, errors = [], []
    for number, row in enumerate(rows[1:], start=2):
        cells = {name: row[position] for name, position in header.items()}
        if _empty(cells[VARIANT_ID]):
            continue  # bo'sh qator
        try:
            lines.append(
                _Line(
                    number=number,
                    variant_id=_integer(cells[VARIANT_ID], VARIANT_ID, 2**62),
                    stock=_optional(cells.get(STOCK), _integer, STOCK),
                    new_stock=_optional(cells.get(NEW_STOCK), _integer, NEW_STOCK),
                    price=_money(cells[PRICE], PRICE) if PRICE in header else None,
                    old_price=_optional(cells.get(OLD_PRICE), _money, OLD_PRICE),
                )
            )
        except ValueError as error:
            errors.append(f"{number}-qator: {error}")
    _check(errors)
    return lines, set(header)


async def import_products(
    db: AsyncSession, staff_id: int, data: bytes, dry_run: bool
) -> ImportResult:
    """Hammasi yoki hech narsa: birorta xato bo'lsa, hech narsa o'zgarmaydi (422)."""
    lines, columns = _parse(await asyncio.to_thread(read_xlsx, data, IMPORT_MAX_ROWS))
    repeats = Counter(line.variant_id for line in lines)
    locked = select(ProductVariant).where(ProductVariant.id.in_(list(repeats)))
    variants = {
        v.id: v for v in await db.scalars(locked.order_by(ProductVariant.id).with_for_update())
    }
    product_ids = {variant.product_id for variant in variants.values()}
    products = {
        p.id: p for p in await db.scalars(select(Product).where(Product.id.in_(product_ids)))
    }
    errors: list[str] = []
    stocks: dict[int, int] = {}
    prices: dict[int, tuple[int, Decimal, Decimal | None]] = {}  # mahsulot → qator, narx, eski
    for line in lines:
        variant = variants.get(line.variant_id)
        if variant is None or repeats[line.variant_id] > 1:
            problem = "topilmadi" if variant is None else "takrorlangan"
            errors.append(f"{line.number}-qator: {VARIANT_ID} {line.variant_id} {problem}")
            continue
        if line.new_stock is not None and line.stock != variant.stock:
            was = "bo'sh" if line.stock is None else line.stock
            errors.append(
                f"{line.number}-qator: eksportdan keyin qoldiq o'zgargan ({was} → "
                f"{variant.stock}). «{STOCK}»ga {variant.stock} yozib, yangi sonni tekshiring"
            )
        elif line.new_stock is not None and line.new_stock != variant.stock:
            stocks[variant.id] = line.new_stock
        if PRICE not in columns and OLD_PRICE not in columns:
            continue
        product = products[variant.product_id]
        price = line.price if PRICE in columns else product.price
        old_price = line.old_price if OLD_PRICE in columns else product.old_price
        first = prices.setdefault(product.id, (line.number, price, old_price))
        if first[1:] != (price, old_price):
            errors.append(
                f"{line.number}-qator: narx shu mahsulotning {first[0]}-qatoridagidan farqli"
            )
    for number, price, old_price in prices.values():
        try:
            check_prices(price, old_price)
        except ValueError as error:
            errors.append(f"{number}-qator: {error}")
    _check(errors)

    for variant_id, stock in stocks.items():
        variants[variant_id].stock = stock
    repriced = []
    for product_id, (_, price, old_price) in prices.items():
        product = products[product_id]
        if (product.price, product.old_price) != (price, old_price):
            product.price, product.old_price = price, old_price
            repriced.append(product_id)
    result = ImportResult(
        rows=len(lines), stock_changed=len(stocks), price_changed=len(repriced), applied=not dry_run
    )
    if dry_run:
        await db.rollback()
        return result
    details = {"variants": sorted(stocks), "products": sorted(repriced)}
    audit(db, staff_id, "product.import", "product", None, details)
    await db.commit()
    return result
