"""Ro'yxatdan o'tish: bot orqali telefon, keyin 2-raqam va lokatsiya."""

from types import SimpleNamespace

import pytest
from conftest import API, bearer

from app.api.deps import require_registered
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.services.users import save_phone

LOCATION = {"latitude": 37.2242, "longitude": 67.2783}


def tg(user_id: int = 1001) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id, first_name="Ali", last_name=None, username="ali", language_code="uz"
    )


async def test_full_registration_flow(client, user_login):
    token = (await user_login())["access_token"]
    async with SessionLocal() as db:
        await save_phone(db, tg(), "+998901234567")  # bot kontaktni qabul qildi

    body = {"phone2": "91 111 22 33", "location": LOCATION, "full_name": "Ali Valiyev"}
    response = await client.patch(f"{API}/me", json=body, headers=bearer(token))
    assert response.status_code == 200
    me = response.json()
    assert me["phone"] == "+998901234567" and me["phone2"] == "+998911112233"
    assert me["location"] == LOCATION and me["is_registered"] is True


async def test_second_phone_must_differ(client, user_login):
    token = (await user_login())["access_token"]
    async with SessionLocal() as db:
        await save_phone(db, tg(), "+998901234567")
    body = {"phone2": "+998 90 123 45 67"}
    response = await client.patch(f"{API}/me", json=body, headers=bearer(token))
    assert response.status_code == 422 and response.json()["code"] == "same_phone"


async def test_new_main_phone_equal_to_second_clears_it(client, user_login):
    token = (await user_login())["access_token"]
    await client.patch(f"{API}/me", json={"phone2": "+998911112233"}, headers=bearer(token))
    async with SessionLocal() as db:
        user = await save_phone(db, tg(), "+998911112233")
    assert user.phone == "+998911112233" and user.phone2 is None


async def test_registration_required_guard(client, user_login):
    await user_login()
    async with SessionLocal() as db:
        user = await save_phone(db, tg(), "+998901234567")
        with pytest.raises(AppError) as error:
            await require_registered(user)
        assert error.value.code == "registration_required"
        user.phone2, user.latitude, user.longitude = "+998911112233", 37.2, 67.2
        assert await require_registered(user) is user
