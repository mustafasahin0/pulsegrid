"""MFA enrollment / status / disable / backup-code regeneration tests."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.core.totp import totp_code
from app.models import AuditLog, User, UserMfaBackupCode, UserTotpSecret
from tests.conftest import REGISTER_PAYLOAD

PASSWORD = REGISTER_PAYLOAD["password"]
MFA = "/api/v1/auth/mfa"


async def _enroll(auth_client):
    resp = await auth_client.post(f"{MFA}/enroll")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _confirm(auth_client, secret, code=None):
    return await auth_client.post(
        f"{MFA}/confirm", json={"code": code or totp_code(secret)}
    )


async def _enable(auth_client):
    data = await _enroll(auth_client)
    resp = await _confirm(auth_client, data["secret"])
    assert resp.status_code == 200, resp.text
    return data, resp.json()


def _next_step_code(secret: str) -> str:
    """Next-step code: confirm consumed the current step as
    ``last_verified_step``, so a same-window code is a replay."""
    return totp_code(secret, at=datetime.now(UTC) + timedelta(seconds=30))


async def _owner_id():
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        return user.id


async def test_enroll_returns_secret_and_stores_only_ciphertext(auth_client):
    data = await _enroll(auth_client)
    assert data["secret"] and "otpauth://totp/PulseGrid:" in data["otpauth_uri"]
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(UserTotpSecret).where(UserTotpSecret.user_id == await _owner_id())
        )
        assert row is not None
        assert row.confirmed_at is None
        assert data["secret"] not in row.secret_encrypted
        assert row.failed_attempts == 0


async def test_enroll_again_replaces_pending_enrollment(auth_client):
    first = await _enroll(auth_client)
    second = await _enroll(auth_client)
    assert second["secret"] != first["secret"]
    assert (await _confirm(auth_client, first["secret"])).status_code == 401
    assert (await _confirm(auth_client, second["secret"])).status_code == 200


async def test_confirm_success_enables_mfa_and_returns_10_backup_codes(auth_client):
    await _enable(auth_client)
    status = await auth_client.get(f"{MFA}/status")
    assert status.status_code == 200
    body = status.json()
    assert body["mfa_enabled"] is True
    assert body["confirmed_at"] is not None
    assert body["backup_codes_remaining"] == 10
    # Status must never leak the secret or backup codes.
    assert "secret" not in body and "backup_codes" not in body


async def test_confirm_bad_code_401_and_pending_survives(auth_client):
    data = await _enroll(auth_client)
    assert (await _confirm(auth_client, data["secret"], code="000000")).status_code == 401
    assert (await _confirm(auth_client, data["secret"])).status_code == 200


async def test_confirm_malformed_code_is_422(auth_client):
    await _enroll(auth_client)
    assert (await _confirm(auth_client, "x", code="123")).status_code == 422


async def test_confirm_without_pending_enrollment_is_409(auth_client):
    assert (await _confirm(auth_client, "x", code="123456")).status_code == 409


async def test_confirm_attempt_cap_forces_re_enrollment(auth_client):
    data = await _enroll(auth_client)
    for _ in range(5):
        assert (await _confirm(auth_client, data["secret"], code="000000")).status_code == 401
    # Cap hit: even the correct code is refused and the pending row is gone.
    assert (await _confirm(auth_client, data["secret"])).status_code == 401
    assert (await _confirm(auth_client, data["secret"])).status_code == 409
    # Re-enrollment works.
    await _enroll(auth_client)


async def test_enroll_when_already_enabled_is_409(auth_client):
    await _enable(auth_client)
    assert (await auth_client.post(f"{MFA}/enroll")).status_code == 409


async def test_status_reports_disabled_for_fresh_user(auth_client):
    body = (await auth_client.get(f"{MFA}/status")).json()
    assert body == {"mfa_enabled": False, "confirmed_at": None, "backup_codes_remaining": 0}


async def test_disable_requires_password_and_code(auth_client):
    await _enable(auth_client)
    # Re-enroll is blocked once enabled (409), so compute the code from
    # the stored row instead.
    async with AsyncSessionLocal() as db:
        from app.core.totp import decrypt_secret

        row = await db.scalar(
            select(UserTotpSecret).where(UserTotpSecret.user_id == await _owner_id())
        )
        secret = decrypt_secret(row.secret_encrypted)
    # Wrong password.
    assert (
        await auth_client.post(
            f"{MFA}/disable", json={"password": "wrong-password", "code": _next_step_code(secret)}
        )
    ).status_code == 401
    # Wrong code.
    assert (
        await auth_client.post(
            f"{MFA}/disable", json={"password": PASSWORD, "code": "000000"}
        )
    ).status_code == 401
    # Correct step-up deletes secret + codes.
    resp = await auth_client.post(
        f"{MFA}/disable", json={"password": PASSWORD, "code": _next_step_code(secret)}
    )
    assert resp.status_code == 200 and resp.json() == {"mfa_enabled": False}
    assert (await auth_client.get(f"{MFA}/status")).json()["mfa_enabled"] is False
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(UserTotpSecret)) is None
        assert await db.scalar(select(func.count()).select_from(UserMfaBackupCode)) == 0


async def test_disable_without_mfa_is_409(auth_client):
    assert (
        await auth_client.post(
            f"{MFA}/disable", json={"password": PASSWORD, "code": "123456"}
        )
    ).status_code == 409


async def test_disable_with_backup_code_works(auth_client):
    _, confirmed = await _enable(auth_client)
    resp = await auth_client.post(
        f"{MFA}/disable",
        json={"password": PASSWORD, "code": confirmed["backup_codes"][0]},
    )
    assert resp.status_code == 200


async def test_regenerate_requires_step_up_and_invalidates_old_codes(auth_client):
    _, confirmed = await _enable(auth_client)
    async with AsyncSessionLocal() as db:
        from app.core.totp import decrypt_secret

        row = await db.scalar(
            select(UserTotpSecret).where(UserTotpSecret.user_id == await _owner_id())
        )
        secret = decrypt_secret(row.secret_encrypted)
    assert (
        await auth_client.post(
            f"{MFA}/backup-codes/regenerate",
            json={"password": "wrong-password", "code": _next_step_code(secret)},
        )
    ).status_code == 401
    resp = await auth_client.post(
        f"{MFA}/backup-codes/regenerate",
        json={"password": PASSWORD, "code": _next_step_code(secret)},
    )
    assert resp.status_code == 200, resp.text
    new_codes = resp.json()["backup_codes"]
    assert len(new_codes) == 10 and set(new_codes).isdisjoint(confirmed["backup_codes"])
    assert (await auth_client.get(f"{MFA}/status")).json()["backup_codes_remaining"] == 10


async def test_mfa_endpoints_are_human_only(client, auth_client):
    """An API-key principal gets 403 on every MFA management endpoint."""
    key_resp = await auth_client.post(
        "/api/v1/api-keys", json={"name": "mfa-test", "scopes": ["write"]}
    )
    assert key_resp.status_code in (200, 201), key_resp.text
    api_key = key_resp.json()["key"]
    headers = {"X-API-Key": api_key}
    assert (await client.get(f"{MFA}/status", headers=headers)).status_code == 403
    assert (await client.post(f"{MFA}/enroll", headers=headers)).status_code == 403
    assert (
        await client.post(f"{MFA}/confirm", headers=headers, json={"code": "123456"})
    ).status_code == 403
    assert (
        await client.post(
            f"{MFA}/disable",
            headers=headers,
            json={"password": PASSWORD, "code": "123456"},
        )
    ).status_code == 403


async def test_other_users_session_sees_only_own_state(client, auth_client):
    await _enable(auth_client)
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "second@test.io",
            "password": "supersecret1",
            "full_name": "Second",
            "org_name": "Second Org",
        },
    )
    assert resp.status_code == 201, resp.text
    client.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    assert (await client.get(f"{MFA}/status")).json()["mfa_enabled"] is False
    assert (await client.post(f"{MFA}/enroll")).status_code == 200


async def test_mfa_events_are_audited(auth_client):
    await _enable(auth_client)
    async with AsyncSessionLocal() as db:
        actions = (
            await db.scalars(
                select(AuditLog.action).where(AuditLog.action.like("mfa.%"))
            )
        ).all()
    assert "mfa.enrollment_started" in actions
    assert "mfa.enrolled" in actions


async def test_pending_enrollment_does_not_gate_login(client, auth_client):
    await _enroll(auth_client)  # never confirmed
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@test.io", "password": PASSWORD},
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json() and "mfa_required" not in resp.json()
