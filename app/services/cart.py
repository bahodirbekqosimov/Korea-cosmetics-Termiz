"""Savat: qator = rang (variant) + miqdor. Narx doim joriy, miqdor ≤ qoldiq."""

from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models import CartItem, Product, ProductVariant, User
from app.schemas.orders import CartLine, CartOut, CartSummary
from app.services.cards import covers
from app.services.listing import visible_product_ids


def summarize(lines: list[CartLine]) -> CartSummary:
    """Faqat tanlangan va omborda yetarli bo'lgan qatorlar hisoblanadi."""
    counted = [line for line in lines if line.is_selected and line.quantity <= line.available_qty]
    items_total = sum(
        ((line.old_price or line.price) * line.quantity for line in counted), Decimal(0)
    )
    total = sum((line.line_total for line in counted), Decimal(0))
    return CartSummary(
        selected_qty=sum(line.quantity for line in counted),
        items_total=items_total,
        discount=items_total - total,
        total=total,
    )


async def get_cart(db: AsyncSession, user: User) -> CartOut:
    rows = (
        await db.execute(
            select(CartItem, ProductVariant, Product)
            .join(ProductVariant, ProductVariant.id == CartItem.variant_id)
            .join(Product, Product.id == ProductVariant.product_id)
            .where(CartItem.user_id == user.id)
            .order_by(CartItem.created_at, CartItem.variant_id)
        )
    ).all()
    product_ids = list({product.id for _, _, product in rows})
    visible = await visible_product_ids(db, product_ids)
    images = await covers(db, product_ids)
    lines = [
        CartLine(
            variant_id=variant.id,
            product_id=product.id,
            name=product.name,
            color=variant.color,
            image=images.get(product.id),
            price=product.price,
            old_price=product.old_price,
            quantity=item.quantity,
            available_qty=variant.stock if variant.is_active and product.id in visible else 0,
            is_selected=item.is_selected,
            line_total=product.price * item.quantity,
        )
        for item, variant, product in rows
    ]
    return CartOut(items=lines, summary=summarize(lines))


async def set_item(
    db: AsyncSession, user: User, variant_id: int, quantity: int | None, is_selected: bool | None
) -> CartOut:
    """Qo'shadi yoki o'zgartiradi; `quantity = 0` — o'chiradi (mavjud bo'lmasa ham)."""
    item = await db.get(CartItem, (user.id, variant_id))
    if quantity == 0:
        if item is not None:
            await db.delete(item)
        await db.commit()
        return await get_cart(db, user)
    variant = await db.get(ProductVariant, variant_id)
    if (
        variant is None
        or not variant.is_active
        or not await visible_product_ids(db, [variant.product_id])
    ):
        raise not_found("Mahsulot topilmadi")
    wanted = quantity if quantity is not None else (item.quantity if item else 1)
    if wanted > variant.stock:
        raise AppError(409, "insufficient_stock", f"Omborda faqat {variant.stock} dona bor")
    if item is None:
        item = CartItem(user_id=user.id, variant_id=variant_id, quantity=wanted, is_selected=True)
        db.add(item)
    item.quantity = wanted
    if is_selected is not None:
        item.is_selected = is_selected
    await db.commit()
    return await get_cart(db, user)


async def remove_items(db: AsyncSession, user: User, variant_ids: list[int]) -> CartOut:
    stmt = delete(CartItem).where(CartItem.user_id == user.id, CartItem.variant_id.in_(variant_ids))
    await db.execute(stmt)
    await db.commit()
    return await get_cart(db, user)


async def select_all(db: AsyncSession, user: User, is_selected: bool) -> CartOut:
    stmt = update(CartItem).where(CartItem.user_id == user.id).values(is_selected=is_selected)
    await db.execute(stmt)
    await db.commit()
    return await get_cart(db, user)
