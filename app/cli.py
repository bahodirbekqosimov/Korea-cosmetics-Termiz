"""Buyruqlar. Admin yaratish:

python -m app.cli create-admin --username boss --full-name "Ali Valiyev"
"""

import argparse
import asyncio
import getpass
import sys

from pydantic import ValidationError

from app.core.db import SessionLocal, engine
from app.core.errors import AppError, format_validation_errors
from app.models import Role
from app.schemas.staff import StaffCreateIn
from app.services.staff import create_staff


async def _create_admin(data: StaffCreateIn) -> None:
    try:
        async with SessionLocal() as db:
            await create_staff(db, data, actor_id=None)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="admin rolidagi xodim yaratish")
    create.add_argument("--username", required=True)
    create.add_argument("--full-name", required=True)
    args = parser.parse_args(argv)

    password = getpass.getpass("Parol: ")
    if password != getpass.getpass("Parolni takrorlang: "):
        print("Parollar mos emas", file=sys.stderr)
        return 1
    try:
        data = StaffCreateIn(
            username=args.username, full_name=args.full_name, role=Role.admin, password=password
        )
        asyncio.run(_create_admin(data))
    except ValidationError as exc:
        print(format_validation_errors(exc.errors()), file=sys.stderr)
        return 1
    except AppError as exc:
        print(exc.detail, file=sys.stderr)
        return 1
    print(f"Admin yaratildi: {data.username}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
