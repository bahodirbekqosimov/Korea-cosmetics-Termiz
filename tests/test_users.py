"""Mijoz: Telegram orqali kirish, profil va xato formati."""

import time

import pytest
from conftest import API, bearer, sign_init_data
from sqlalchemy import update

from app.core.db import SessionLocal
from app.models import User


async def test_login_creates_user_and_keeps_profile_edits(client, user_login):
    first = await user_login(username="ali", last_name="Valiyev", photo_url="https://t.me/i/a.jpg")
    assert first["token_type"] == "bearer" and first["expires_in"] == 24 * 3600
    assert first["user"] == {
        "id": 1,
        "full_name": "Ali Valiyev",
        "username": "ali",
        "phone": None,
        "phone2": None,
        "location": None,
        "delivery_location": None,
        "photo_url": "https://t.me/i/a.jpg",
        "language": "uz",
        "is_registered": False,
    }
    token = first["access_token"]
    changes = {"full_name": " Alisher Valiyev ", "language": "ru"}
    response = await client.patch(f"{API}/me", json=changes, headers=bearer(token))
    assert response.status_code == 200 and response.json()["full_name"] == "Alisher Valiyev"

    again = (await user_login(username="ali_new", first_name="Boshqa"))["user"]
    assert again["id"] == 1 and again["username"] == "ali_new"
    assert again["full_name"] == "Alisher Valiyev" and again["language"] == "ru"
    assert again["photo_url"] == "https://t.me/i/a.jpg"  # rasm berilmasa eskisi qoladi


@pytest.mark.parametrize(("code", "language"), [("ru", "ru"), ("ru-RU", "ru"), ("en", "uz")])
async def test_language_taken_from_telegram(user_login, code, language):
    assert (await user_login(language_code=code))["user"]["language"] == language


async def test_get_me(client, user_login):
    token = (await user_login())["access_token"]
    response = await client.get(f"{API}/me", headers=bearer(token))
    assert response.status_code == 200 and response.json()["full_name"] == "Ali"


def _tampered(init_data) -> str:
    return init_data().replace("Ali", "Vali")


@pytest.mark.parametrize(
    "make_payload",
    [
        _tampered,
        lambda init_data: init_data(token="999:OTHER"),
        lambda init_data: init_data(auth_date=int(time.time()) - 25 * 3600),
        lambda init_data: sign_init_data({"auth_date": str(int(time.time()))}),
        lambda init_data: "query_id=1&auth_date=1",
        lambda init_data: "bu-qator-emas",
    ],
    ids=["tampered", "other_bot", "expired", "no_user", "no_hash", "garbage"],
)
async def test_invalid_init_data(client, init_data, make_payload):
    body = {"init_data": make_payload(init_data)}
    response = await client.post(f"{API}/auth/telegram", json=body)
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_init_data"


async def test_blocked_user_cannot_login_or_use_token(client, user_login, init_data):
    token = (await user_login())["access_token"]
    async with SessionLocal() as db:
        await db.execute(update(User).values(is_blocked=True))
        await db.commit()
    response = await client.get(f"{API}/me", headers=bearer(token))
    assert response.status_code == 403 and response.json()["code"] == "user_blocked"
    response = await client.post(f"{API}/auth/telegram", json={"init_data": init_data()})
    assert response.status_code == 403 and response.json()["code"] == "user_blocked"


async def test_me_requires_user_token(client, staff_token):
    response = await client.get(f"{API}/me")
    assert response.status_code == 401 and response.json()["code"] == "not_authenticated"
    response = await client.get(f"{API}/me", headers=bearer("buzilgan.token"))
    assert response.status_code == 401 and response.json()["code"] == "invalid_token"
    response = await client.get(f"{API}/me", headers=bearer(await staff_token()))
    assert response.status_code == 403 and response.json()["code"] == "forbidden"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"full_name": None}, "full_name"),
        ({"full_name": " "}, "full_name"),
        ({"phone2": "123"}, "phone2"),
        ({"location": {"latitude": 91, "longitude": 67}}, "location.latitude"),
        ({"language": "en"}, "language"),
    ],
)
async def test_patch_me_validation(client, user_login, changes, field):
    token = (await user_login())["access_token"]
    response = await client.patch(f"{API}/me", json=changes, headers=bearer(token))
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error" and body["detail"].startswith(f"{field}:")


async def test_telegram_login_rate_limit(client, init_data):
    payload = {"init_data": init_data()}
    for _ in range(30):
        assert (await client.post(f"{API}/auth/telegram", json=payload)).status_code == 200
    response = await client.post(f"{API}/auth/telegram", json=payload)
    assert response.status_code == 429 and response.json()["code"] == "rate_limited"
    assert int(response.headers["Retry-After"]) > 0


async def test_health_and_unknown_route(client):
    assert (await client.get("/healthz")).json() == {"status": "ok"}
    response = await client.get(f"{API}/yoq-sahifa")
    assert response.status_code == 404 and response.json()["code"] == "not_found"
