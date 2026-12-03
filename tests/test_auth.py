import time
import uuid

import jwt
import pytest

from scheduler.cli import CLIError, create_user, set_active
from scheduler.config import get_settings
from tests.conftest import PASSWORD


async def login(client, email="emin@example.com", password=PASSWORD, device_name="Emin's iPhone"):
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password, "device_name": device_name})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


async def test_login_and_me(client, emin):
    r = await login(client, email="  EMIN@example.com ")  # case + whitespace insensitive
    assert r.status_code == 200
    body = r.json()
    assert body["user"] == {"id": str(emin.id), "name": "Emin", "email": "emin@example.com", "color_hex": "1F6FEB"}

    me = await client.get("/api/v1/auth/me", headers=bearer(body["token"]))
    assert me.status_code == 200
    assert me.json()["name"] == "Emin"


@pytest.mark.parametrize("email,password", [("emin@example.com", "wrong-password"), ("nobody@example.com", PASSWORD)])
async def test_bad_credentials(client, emin, email, password):
    r = await login(client, email=email, password=password)
    assert r.status_code == 401
    assert r.json()["detail"] == "Wrong email or password"  # same message either way


async def test_inactive_user_cannot_login_or_use_token(client, emin):
    token = (await login(client)).json()["token"]
    await set_active("emin@example.com", False)
    assert (await login(client)).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=bearer(token))).status_code == 401


async def test_logout_revokes_only_that_phone(client, emin):
    phone_a = (await login(client, device_name="A")).json()["token"]
    phone_b = (await login(client, device_name="B")).json()["token"]

    assert (await client.post("/api/v1/auth/logout", headers=bearer(phone_a))).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=bearer(phone_a))).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=bearer(phone_b))).status_code == 200


async def test_missing_and_bad_tokens(client, emin):
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=bearer("garbage"))).status_code == 401

    token = (await login(client)).json()["token"]
    payload = jwt.decode(token, options={"verify_signature": False})

    forged = jwt.encode(payload, "some-other-secret", algorithm="HS256")  # e.g. a NanoPost token
    assert (await client.get("/api/v1/auth/me", headers=bearer(forged))).status_code == 401

    secret = get_settings().SCHEDULER_JWT_SECRET
    unknown_device = jwt.encode({**payload, "tid": str(uuid.uuid4())}, secret, algorithm="HS256")
    assert (await client.get("/api/v1/auth/me", headers=bearer(unknown_device))).status_code == 401

    expired = jwt.encode({**payload, "exp": int(time.time()) - 10}, secret, algorithm="HS256")
    assert (await client.get("/api/v1/auth/me", headers=bearer(expired))).status_code == 401


async def test_login_rate_limit(client, emin):
    for _ in range(get_settings().LOGIN_MAX_ATTEMPTS):
        assert (await login(client, password="wrong-password")).status_code == 401
    assert (await login(client)).status_code == 429  # even the right password is blocked for now


async def test_duplicate_email_rejected(emin):
    with pytest.raises(CLIError):
        await create_user("Emin 2", "EMIN@example.com", "D9560B", PASSWORD)


async def test_invalid_input_rejected():
    with pytest.raises(CLIError):
        await create_user("X", "not-an-email", "1F6FEB", PASSWORD)
    with pytest.raises(CLIError):
        await create_user("X", "x@example.com", "blue", PASSWORD)
