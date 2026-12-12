"""`python -m app.cli create-admin` buyrug'i."""

import asyncio

from sqlalchemy import select

from app import cli
from app.core.db import SessionLocal
from app.models import Staff


async def _usernames() -> list[str]:
    async with SessionLocal() as db:
        return list(await db.scalars(select(Staff.username)))


def _run(monkeypatch, passwords: list[str], username: str = "boss") -> int:
    answers = iter(passwords)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(answers))
    return cli.main(["create-admin", "--username", username, "--full-name", "Bosh Admin"])


def test_create_admin(monkeypatch, capsys):
    assert _run(monkeypatch, ["parol-12345", "parol-12345"]) == 0
    assert asyncio.run(_usernames()) == ["boss"]
    assert _run(monkeypatch, ["parol-12345", "parol-12345"]) == 1
    assert "band" in capsys.readouterr().err


def test_create_admin_rejects_bad_input(monkeypatch, capsys):
    assert _run(monkeypatch, ["parol-12345", "boshqa-parol"]) == 1
    assert _run(monkeypatch, ["qisqa", "qisqa"]) == 1
    error = capsys.readouterr().err
    assert "mos emas" in error and "password:" in error and "qisqa" not in error
    assert asyncio.run(_usernames()) == []
