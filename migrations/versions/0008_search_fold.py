"""Qidiruv matni qayta hisoblanadi: c → k, x → ks ("косркс" ham COSRX'ni topadi).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.text import search_key

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT p.id, p.name, b.name FROM products p JOIN brands b ON b.id = p.brand_id")
    ).all()
    update = sa.text("UPDATE products SET search_text = :key WHERE id = :id")
    for product_id, name, brand in rows:
        conn.execute(update, {"key": search_key(name, brand), "id": product_id})


def downgrade() -> None:
    pass  # eski kalitlar qidiruvda ham ishlaydi; qaytarish shart emas
