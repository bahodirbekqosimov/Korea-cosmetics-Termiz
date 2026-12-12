"""Test muhiti: alohida baza (`<nom>_test`), soxta Redis va soxta bot tokeni.

Sozlamalar app import qilinishidan oldin o'rnatiladi.
"""

import asyncio
import hashlib
import hmac
import json
import os
import shutil
import tempfile
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from unittest.mock import AsyncMock
from urllib.parse import urlencode

BOT_TOKEN = "123456:TEST-TOKEN"
os.environ.update(
    ENVIRONMENT="test",
    REDIS_URL="memory://",
    BOT_TOKEN=BOT_TOKEN,
    JWT_SECRET="test-secret-" + "x" * 40,
    WEBAPP_URL="https://shop.example.uz",
    ADMIN_PANEL_URL="https://admin.example.uz",
    MEDIA_ROOT=tempfile.mkdtemp(prefix="kct-media-"),
    MEDIA_BASE_URL="/media",
)

from sqlalchemy.engine import make_url

from app.core.config import ROOT, get_settings

_base_url = make_url(get_settings().database_url)
TEST_DB = f"{_base_url.database}_test"
os.environ["DATABASE_URL"] = _base_url.set(database=TEST_DB).render_as_string(False)
get_settings.cache_clear()

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.bot import sender
from app.core.db import Base, SessionLocal, engine
from app.core.redis import redis
from app.main import app
from app.models import Role, Staff
from app.schemas.staff import StaffCreateIn
from app.services.staff import create_staff

API = "/api/v1"
PASSWORD = "parol-12345"


async def _recreate_database() -> None:
    conn = await asyncpg.connect(
        user=_base_url.username,
        password=_base_url.password,
        host=_base_url.host,
        port=_base_url.port or 5432,
        database="postgres",
    )
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    asyncio.run(_recreate_database())
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    yield
    shutil.rmtree(os.environ["MEDIA_ROOT"], ignore_errors=True)


@pytest.fixture(autouse=True)
async def clean() -> AsyncIterator[None]:
    yield
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    await redis.flushall()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sign_init_data(fields: dict[str, str], token: str = BOT_TOKEN) -> str:
    """Telegram qoidasi bo'yicha imzolangan `initData` qatori."""
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    signed = {**fields, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()}
    return urlencode(signed)


@pytest.fixture
def init_data() -> Callable[..., str]:
    def make(
        user_id: int = 1001, auth_date: int | None = None, token: str = BOT_TOKEN, **user: str
    ) -> str:
        profile = {"id": user_id, "first_name": "Ali", "username": "ali", "language_code": "uz"}
        fields = {
            "auth_date": str(auth_date or int(time.time())),
            "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
            "user": json.dumps({**profile, **user}, separators=(",", ":")),
        }
        return sign_init_data(fields, token)

    return make


@pytest.fixture
def user_login(
    client: AsyncClient, init_data: Callable[..., str]
) -> Callable[..., Awaitable[dict]]:
    """Mijoz sifatida kiradi va javobni qaytaradi (`access_token`, `user`)."""

    async def login(**kwargs: str) -> dict:
        body = {"init_data": init_data(**kwargs)}
        response = await client.post(f"{API}/auth/telegram", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    return login


@pytest.fixture
def make_staff() -> Callable[..., Awaitable[Staff]]:
    async def make(username: str = "boss", role: Role = Role.admin) -> Staff:
        data = StaffCreateIn(username=username, full_name="Xodim", role=role, password=PASSWORD)
        async with SessionLocal() as db:
            return await create_staff(db, data, actor_id=None)

    return make


@pytest.fixture
def staff_token(client: AsyncClient, make_staff: Callable) -> Callable[..., Awaitable[str]]:
    async def login(username: str = "boss", role: Role = Role.admin) -> str:
        await make_staff(username, role)
        body = {"username": username, "password": PASSWORD}
        response = await client.post(f"{API}/admin/auth/login", json=body)
        assert response.status_code == 200, response.text
        return response.json()["access_token"]

    return login


@pytest.fixture
async def admin(staff_token: Callable) -> dict[str, str]:
    """Admin tokeni bilan sarlavha."""
    return bearer(await staff_token("boss"))


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Telegram'ga ketadigan xabarlar (chat_id, matn, tugmalar); admin guruhi — -100.
    Tahrirlangan xabarlar — `messages.edits` (chat_id, message_id, matn, tugmalar)."""
    send = AsyncMock(return_value=555)  # yuborilgan xabar raqami
    send.edits = AsyncMock()
    monkeypatch.setattr(sender, "send", send)
    monkeypatch.setattr(sender, "edit", send.edits)
    monkeypatch.setattr(get_settings(), "admin_chat_id", -100)
    return send
