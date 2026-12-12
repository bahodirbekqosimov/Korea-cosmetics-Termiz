"""Ilova va bot faqat o'zbekcha: barcha mijozlar tili `uz`, boshqa til qabul qilinmaydi.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE users SET language = 'uz' WHERE language <> 'uz'")
    op.drop_constraint(op.f("ck_users_language"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_language"), "users", "language IN ('uz')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_language"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_language"), "users", "language IN ('uz', 'ru')")
