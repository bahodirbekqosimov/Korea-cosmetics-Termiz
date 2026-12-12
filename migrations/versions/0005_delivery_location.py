"""Mijozning bot orqali yuborgan yangi yetkazish manzili.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("delivery_latitude", sa.Double(), nullable=True))
    op.add_column("users", sa.Column("delivery_longitude", sa.Double(), nullable=True))
    op.add_column(
        "users", sa.Column("delivery_location_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "delivery_location_at")
    op.drop_column("users", "delivery_longitude")
    op.drop_column("users", "delivery_latitude")
