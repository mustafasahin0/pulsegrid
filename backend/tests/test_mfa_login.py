"""MFA-gated login: challenge issuance, verify, replay, expiry, caps."""
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.totp import decrypt_secret, totp_code
from app.models import MfaLoginChallenge, User, UserTotpSecret
from tests.conftest import REGISTER_PAYLOAD

PASSWORD = REGISTER_PAYLOAD["password"]
EMAIL = REGISTER_PAYLOAD["email"]
MFA = "/api/v1/auth/mfa"


async def _enable_mfa(auth_client):
    """Enroll + confirm via the API; return (secret, backup_codes)."""
    enroll = await auth_client.post(f"{MFA}/enroll")
    assert enroll.status_code == 200, enroll.text
    secret = enroll.json()["secret"]
    confirm = await auth_client.post(
        f"{MFA}/confirm", json={"code": totp_code(secret)}
    )
    assert confirm.status_code == 200, confirm.text
    return secret, confirm.json()["backup_codes"]


async def _login(client, email=EMAIL, password=PASSWORD):
    return await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )


async def _challenge(client):
    resp = await _login(client)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("mfa_required") is True
    assert "challenge_token" in body and "access_token" not in body
    assert body["expires_in"] == settings.mfa_challenge_expire_minutes * 60
    return body["challenge_token"]


async def _owner_id():
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == EMAIL))


async def _stored_secret():
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(UserTotpSecret).where(UserTotpSecret.user_id == await _owner_id())
        )
        return decrypt_secret(row.secret_encrypted)


async def _verify(client, token, code):
    return await client.post(f"{MFA}/verify", json={"challenge_token": token, "code": code})


def _next_step_code(secret: str) -> str:
    """Code for the *next* 30s step: confirm already consumed the current
    step as ``last_verified_step``, so a same-window code is a replay."""
    return totp_code(secret, at=datetime.now(UTC) + timedelta(seconds=30))


async def test_login_with_confirmed_mfa_returns_challenge_not_tokens(client, auth_client):
    await _enable_mfa(auth_client)
    await _challenge(client)


async def test_wrong_password_for_mfa_user_does_not_leak_mfa(client, auth_client):
    await _enable_mfa(auth_client)
    resp = await _login(client, password="not-the-password")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid email or password"


async def test_verify_with_valid_code_issues_working_token_pair(client, auth_client):
    await _enable_mfa(auth_client)
    token = await _challenge(client)
    secret = await _stored_secret()
    resp = await _verify(client, token, _next_step_code(secret))
    assert resp.status_code == 200, resp.text
    assert "access_token" in resp.json() and "refresh_token" in resp.json()
    client.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["mfa_enabled"] is True


async def test_verify_with_bad_code_is_401_and_challenge_survives(client, auth_client):
    await _enable_mfa(auth_client)
    token = await _challenge(client)
    assert (await _verify(client, token, "000000")).status_code == 401
    assert (await _verify(client, token, _next_step_code(await _stored_secret()))).status_code == 200


async def test_challenge_replay_second_use_is_401(client, auth_client):
    await _enable_mfa(auth_client)
    token = await _challenge(client)
    assert (await _verify(client, token, _next_step_code(await _stored_secret()))).status_code == 200
    # Same token again (same step would also trip the replay guard).
    assert (await _verify(client, token, _next_step_code(await _stored_secret()))).status_code == 401


async def test_backup_code_login_works_once(client, auth_client):
    _, codes = await _enable_mfa(auth_client)
    token = await _challenge(client)
    assert (await _verify(client, token, codes[0])).status_code == 200
    token2 = await _challenge(client)
    assert (await _verify(client, token2, codes[0])).status_code == 401
    # A different, unused backup code still works.
    assert (await _verify(client, token2, codes[1])).status_code == 200


async def test_expired_challenge_is_401(client, auth_client):
    await _enable_mfa(auth_client)
    token = await _challenge(client)
    jti = jwt.decode(token, settings.secret_key, algorithms=["HS256"])["jti"]
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(MfaLoginChallenge).where(MfaLoginChallenge.jti == jti)
        )
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
    assert (await _verify(client, token, _next_step_code(await _stored_secret()))).status_code == 401


async def test_five_failed_attempts_invalidate_challenge(client, auth_client):
    await _enable_mfa(auth_client)
    token = await _challenge(client)
    for _ in range(5):
        assert (await _verify(client, token, "000000")).status_code == 401
    # Even the correct code is now refused.
    assert (await _verify(client, token, _next_step_code(await _stored_secret()))).status_code == 401


async def test_challenge_for_other_user_is_401(client, auth_client):
    await _enable_mfa(auth_client)
    token = await _challenge(client)
    # Forge a challenge for user 2 reusing user 1's jti: sub mismatch.
    payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    forged = jwt.encode(
        {**payload, "sub": "999999"}, settings.secret_key, algorithm="HS256"
    )
    assert (await _verify(client, forged, totp_code(await _stored_secret()))).status_code == 401


async def test_login_without_mfa_still_returns_token_pair(client, auth_client):
    resp = await _login(client)
    assert resp.status_code == 200
    assert "access_token" in resp.json() and "mfa_required" not in resp.json()
    assert resp.json()["token_type"] == "bearer"


async def test_verify_with_garbage_token_is_401_not_500(client):
    assert (await _verify(client, "not-a-jwt", "123456")).status_code == 401


async def test_login_failed_audit_written_on_bad_code(client, auth_client):
    from app.models import AuditLog

    await _enable_mfa(auth_client)
    token = await _challenge(client)
    await _verify(client, token, "000000")
    async with AsyncSessionLocal() as db:
        actions = (
            await db.scalars(
                select(AuditLog.action).where(AuditLog.action == "mfa.login_failed")
            )
        ).all()
    assert actions
