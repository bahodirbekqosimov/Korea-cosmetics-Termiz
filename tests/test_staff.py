"""Xodim: kirish, parol, xodimlar boshqaruvi va audit."""

from conftest import API, PASSWORD, bearer
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, Role


async def _login(client, username: str, password: str = PASSWORD):
    body = {"username": username, "password": password}
    return await client.post(f"{API}/admin/auth/login", json=body)


async def test_login_success_and_me(client, make_staff):
    await make_staff("boss")
    response = await _login(client, " BOSS ")  # login registrga va bo'shliqqa sezgir emas
    assert response.status_code == 200
    body = response.json()
    assert body["expires_in"] == 12 * 3600 and body["staff"]["role"] == "admin"
    me = await client.get(f"{API}/admin/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200 and me.json()["username"] == "boss"


async def test_login_failures(client, make_staff):
    await make_staff("boss")
    for username, password in [("boss", "notogri-parol"), ("yoq", PASSWORD)]:
        response = await _login(client, username, password)
        assert response.status_code == 401 and response.json()["code"] == "invalid_credentials"


async def test_login_rate_limit(client, make_staff):
    await make_staff("boss")
    for _ in range(5):
        await _login(client, "boss", "notogri-parol")
    response = await _login(client, "boss")
    assert response.status_code == 429 and "Retry-After" in response.headers


async def test_user_token_not_accepted_in_admin(client, user_login):
    token = (await user_login())["access_token"]
    response = await client.get(f"{API}/admin/me", headers=bearer(token))
    assert response.status_code == 403 and response.json()["code"] == "forbidden"


async def test_change_password_revokes_old_tokens(client, staff_token):
    old_token = await staff_token("boss")
    wrong = {"old_password": "notogri", "new_password": "yangi-parol-1"}
    response = await client.post(f"{API}/admin/me/password", json=wrong, headers=bearer(old_token))
    assert response.status_code == 400 and response.json()["code"] == "wrong_password"

    body = {"old_password": PASSWORD, "new_password": "yangi-parol-1"}
    response = await client.post(f"{API}/admin/me/password", json=body, headers=bearer(old_token))
    assert response.status_code == 200
    new_token = response.json()["access_token"]
    assert (await client.get(f"{API}/admin/me", headers=bearer(old_token))).status_code == 401
    assert (await client.get(f"{API}/admin/me", headers=bearer(new_token))).status_code == 200
    assert (await _login(client, "boss", "yangi-parol-1")).status_code == 200


async def test_admin_manages_staff(client, staff_token):
    admin = bearer(await staff_token("boss"))
    new = {"username": "Operator_1", "full_name": "Vali", "role": "operator", "password": "p" * 8}
    response = await client.post(f"{API}/admin/staff", json=new, headers=admin)
    assert response.status_code == 201
    operator = response.json()
    assert operator["username"] == "operator_1" and operator["is_active"] is True

    response = await client.post(f"{API}/admin/staff", json=new, headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "conflict"

    staff_list = (await client.get(f"{API}/admin/staff", headers=admin)).json()
    assert [item["username"] for item in staff_list] == ["boss", "operator_1"]

    operator_token = (await _login(client, "operator_1", "p" * 8)).json()["access_token"]
    response = await client.get(f"{API}/admin/staff", headers=bearer(operator_token))
    assert response.status_code == 403 and response.json()["code"] == "forbidden"

    url = f"{API}/admin/staff/{operator['id']}"
    response = await client.patch(url, json={"is_active": False}, headers=admin)
    assert response.status_code == 200 and response.json()["is_active"] is False
    response = await client.get(f"{API}/admin/me", headers=bearer(operator_token))
    assert response.status_code == 401 and response.json()["code"] == "invalid_token"
    assert (await _login(client, "operator_1", "p" * 8)).status_code == 401

    async with SessionLocal() as db:
        actions = list(await db.scalars(select(AuditLog.action).order_by(AuditLog.id)))
    assert actions == ["staff.create", "staff.create", "staff.update"]


async def test_admin_cannot_lock_out_self(client, staff_token):
    admin = bearer(await staff_token("boss"))
    me = (await client.get(f"{API}/admin/me", headers=admin)).json()
    for changes in [{"is_active": False}, {"role": Role.operator.value}]:
        response = await client.patch(f"{API}/admin/staff/{me['id']}", json=changes, headers=admin)
        assert response.status_code == 409 and response.json()["code"] == "self_action"


async def test_update_unknown_staff_and_null_field(client, staff_token):
    admin = bearer(await staff_token("boss"))
    response = await client.patch(f"{API}/admin/staff/999", json={"full_name": "X"}, headers=admin)
    assert response.status_code == 404 and response.json()["code"] == "not_found"
    response = await client.patch(f"{API}/admin/staff/1", json={"role": None}, headers=admin)
    assert response.status_code == 422 and response.json()["code"] == "validation_error"
