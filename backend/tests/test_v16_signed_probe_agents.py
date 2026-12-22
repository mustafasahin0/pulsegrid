"""Signed probe agents: signed enrollment + HMAC-signed data plane.

Covers create-signed (pending, RBAC, hash-only enrollment token),
one-time enrollment exchange (happy path, replay 410, wrong token
401, id mismatch 404, expired 410), signed heartbeat/jobs/results
happy path through the worker apply path, legacy/signed auth
isolation both directions, bad signature / tampered body / missing
headers / unknown / inactive / expired-grace 401s, the +/-skew
timestamp window, nonce replay (409) with failed attempts not
burning nonces, unchanged result-ingestion semantics (#183
monotonicity included), key rotation (grace, 422/404/403, audit
without secrets), cross-tenant isolation, and settings bounds.
"""
import json
import secrets
import time

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.core.agent_signing import (
    canonical_request_string,
    decrypt_signing_secret,
    hash_enrollment_token,
    sign_request,
)
from app.core.config import Settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_probe_agent_token
from app.main import app
from app.models import CheckResult, ProbeAgent, ProbeAgentNonce

AGENTS = "/api/v1/probe-agents"
ENROLL = f"{AGENTS}/enroll"
HEARTBEAT = f"{AGENTS}/me/heartbeat"
JOBS = f"{AGENTS}/me/jobs"
RESULTS = f"{AGENTS}/me/results"
MONITORS = "/api/v1/monitors"


# --- Helpers ---------------------------------------------------------------------


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = _anon_client()
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = _anon_client()
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _create_signed_agent(auth_client, name: str = "Signed runner") -> dict:
    resp = await auth_client.post(
        AGENTS, json={"name": name, "auth_mode": "signed"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _do_enroll(agent_id: int, enrollment_token: str):
    async with _anon_client() as ac:
        return await ac.post(
            ENROLL, json={"agent_id": agent_id, "enrollment_token": enrollment_token}
        )


async def _enrolled_signed_agent(auth_client, name: str = "Signed runner") -> dict:
    """Create + enroll; returns the enrollment response body."""
    created = await _create_signed_agent(auth_client, name)
    resp = await _do_enroll(created["id"], created["enrollment_token"])
    assert resp.status_code == 201, resp.text
    enrolled = resp.json()
    assert enrolled["agent_id"] == created["id"]
    assert enrolled["key_id"]
    assert enrolled["signing_secret"]
    assert enrolled["signing_secret_prefix"] == enrolled["signing_secret"][:12]
    return enrolled


async def _signed_request(
    agent_id: int,
    key_id: str,
    secret: str,
    method: str,
    path: str,
    body=None,
    *,
    raw_body: bytes | None = None,
    timestamp: int | None = None,
    nonce: str | None = None,
    signature: str | None = None,
    sign_body: bytes | None = None,
    drop_headers: tuple[str, ...] = (),
):
    """Send a signed request; body bytes are signed exactly as sent.

    ``sign_body`` overrides what gets signed (tamper tests). ``signature``
    overrides the computed signature (bad-signature tests).
    """
    data = raw_body
    if data is None and body is not None:
        data = json.dumps(body).encode("utf-8")
    ts = str(int(time.time()) if timestamp is None else timestamp)
    nonce_value = nonce if nonce is not None else secrets.token_urlsafe(16)
    signed_over = sign_body if sign_body is not None else (data or b"")
    sig = (
        signature
        if signature is not None
        else sign_request(
            secret,
            canonical_request_string(method, path, ts, nonce_value, signed_over),
        )
    )
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Agent-Id": str(agent_id),
        "X-Agent-Key-Id": key_id,
        "X-Agent-Timestamp": ts,
        "X-Agent-Nonce": nonce_value,
        "X-Agent-Signature": sig,
    }
    for name in drop_headers:
        headers.pop(name, None)
    async with _anon_client() as ac:
        return await ac.request(method, path, content=data, headers=headers)


async def _heartbeat(agent_id: int, key_id: str, secret: str, **kwargs):
    return await _signed_request(
        agent_id, key_id, secret, "POST", HEARTBEAT, {}, **kwargs
    )


_monitor_counter = 0


async def _create_monitor(auth_client, agent_id: int | None = None, **overrides) -> dict:
    global _monitor_counter
    _monitor_counter += 1
    payload = {
        "name": f"API-{_monitor_counter}",
        "url": "https://api.example.com/health",
    }
    if agent_id is not None:
        payload["probe_agent_id"] = agent_id
    payload.update(overrides)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _listed(auth_client, agent_id: int) -> dict:
    resp = await auth_client.get(AGENTS)
    assert resp.status_code == 200, resp.text
    return next(a for a in resp.json() if a["id"] == agent_id)


def _at(**kwargs) -> str:
    from datetime import UTC, datetime, timedelta

    return (datetime.now(UTC) + timedelta(**kwargs)).isoformat()


async def _incidents(auth_client, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(
        "/api/v1/incidents", params={"monitor_id": monitor_id}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- Creation ----------------------------------------------------------------------


async def test_create_signed_agent_is_pending_and_hash_only(auth_client):
    created = await _create_signed_agent(auth_client)
    assert created["auth_mode"] == "signed"
    assert created["is_active"] is False
    assert created["key_id"] is None
    assert created["signing_secret_prefix"] is None
    assert created["enrollment_token"].startswith("pg_agent_enroll_")
    assert created["enrollment_expires_at"]
    assert "token" not in created  # no legacy bearer token
    assert "enrollment_token_hash" not in created

    async with AsyncSessionLocal() as db:
        row = await db.get(ProbeAgent, created["id"])
        assert row is not None
        assert row.enrollment_token_hash == hash_enrollment_token(
            created["enrollment_token"]
        )
        assert len(row.enrollment_token_hash) == 64
        assert row.signing_secret_encrypted is None
        assert row.enrollment_used_at is None
        # Vestigial hashed_token populated (NOT NULL), raw never stored.
        assert row.hashed_token and len(row.hashed_token) == 64
        assert created["enrollment_token"] not in row.hashed_token

    listed = await _listed(auth_client, created["id"])
    assert listed["auth_mode"] == "signed"
    assert listed["is_active"] is False
    assert "enrollment_token" not in listed
    assert created["enrollment_token"] not in (await auth_client.get(AGENTS)).text


async def test_create_signed_agent_rbac_and_default_legacy(auth_client):
    anon = _anon_client()
    resp = await anon.post(AGENTS, json={"name": "x", "auth_mode": "signed"})
    assert resp.status_code == 401

    member = await _make_teammate(auth_client, "member-signed@example.com")
    resp = await member.post(AGENTS, json={"name": "x", "auth_mode": "signed"})
    assert resp.status_code == 403

    # Omitted auth_mode stays legacy (API default unchanged).
    resp = await auth_client.post(AGENTS, json={"name": "legacy one"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["auth_mode"] == "legacy"
    assert resp.json()["is_active"] is True
    assert resp.json()["token"].startswith("pg_agent_")


async def test_pending_signed_agent_has_no_data_plane_access(auth_client):
    created = await _create_signed_agent(auth_client)
    # Even with a fabricated key/secret, a pending agent is inactive -> 401.
    resp = await _heartbeat(
        created["id"], "some-key-id", "some-secret", signature="hmac-sha256=" + "0" * 64
    )
    assert resp.status_code == 401


# --- Enrollment ----------------------------------------------------------------------


async def test_enroll_happy_path_show_once_and_db(auth_client):
    created = await _create_signed_agent(auth_client)
    resp = await _do_enroll(created["id"], created["enrollment_token"])
    assert resp.status_code == 201, resp.text
    enrolled = resp.json()
    assert enrolled["agent_id"] == created["id"]
    assert enrolled["key_id"] and enrolled["signing_secret"]
    assert enrolled["signing_secret_prefix"] == enrolled["signing_secret"][:12]
    assert "enrollment_token" not in enrolled

    # Second exchange of the same one-time token -> 410.
    resp = await _do_enroll(created["id"], created["enrollment_token"])
    assert resp.status_code == 410

    listed = await _listed(auth_client, created["id"])
    assert listed["is_active"] is True
    assert listed["key_id"] == enrolled["key_id"]
    assert listed["signing_secret_prefix"] == enrolled["signing_secret"][:12]
    assert listed["enrollment_expires_at"] is None
    assert enrolled["signing_secret"] not in (await auth_client.get(AGENTS)).text

    async with AsyncSessionLocal() as db:
        row = await db.get(ProbeAgent, created["id"])
        assert row is not None
        assert decrypt_signing_secret(row.signing_secret_encrypted) == (
            enrolled["signing_secret"]
        )
        assert enrolled["signing_secret"] not in row.signing_secret_encrypted
        # Hash retained so replays read as 410 (used), not 401 (unknown).
        assert row.enrollment_token_hash == hash_enrollment_token(
            created["enrollment_token"]
        )
        assert row.enrollment_used_at is not None
        assert row.enrollment_expires_at is None


async def test_enroll_wrong_token_401_and_id_mismatch_404(auth_client):
    created = await _create_signed_agent(auth_client)
    resp = await _do_enroll(created["id"], "pg_agent_enroll_wrong")
    assert resp.status_code == 401

    # Correct token, wrong agent id -> 404, and the token is NOT consumed.
    resp = await _do_enroll(created["id"] + 999, created["enrollment_token"])
    assert resp.status_code == 404
    resp = await _do_enroll(created["id"], created["enrollment_token"])
    assert resp.status_code == 201, resp.text


async def test_enroll_expired_token_410(auth_client):
    created = await _create_signed_agent(auth_client)
    from datetime import UTC, datetime, timedelta

    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ProbeAgent)
            .where(ProbeAgent.id == created["id"])
            .values(enrollment_expires_at=datetime.now(UTC) - timedelta(hours=1))
        )
        await db.commit()
    resp = await _do_enroll(created["id"], created["enrollment_token"])
    assert resp.status_code == 410


# --- Signed data plane -------------------------------------------------------------


async def test_signed_heartbeat_jobs_results_happy_path(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id, key_id, secret = (
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
    )
    resp = await _heartbeat(agent_id, key_id, secret)
    assert resp.status_code == 200, resp.text
    listed = await _listed(auth_client, agent_id)
    assert listed["is_online"] is True
    assert listed["last_seen_at"] is not None

    resp = await _signed_request(
        agent_id, key_id, secret, "GET", f"{JOBS}?limit=20"
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == []

    monitor = await _create_monitor(auth_client, agent_id=agent_id)
    resp = await _signed_request(agent_id, key_id, secret, "GET", f"{JOBS}?limit=20")
    assert resp.status_code == 200, resp.text
    assert [job["monitor_id"] for job in resp.json()] == [monitor["id"]]

    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        RESULTS,
        {
            "monitor_id": monitor["id"],
            "status": "up",
            "latency_ms": 42,
            "status_code": 200,
            "checked_at": _at(),
        },
    )
    assert resp.status_code == 201, resp.text
    async with AsyncSessionLocal() as db:
        row = await db.get(CheckResult, resp.json()["id"])
        assert row is not None
        assert row.probe_agent_id == agent_id
        assert row.region == f"agent:{agent_id}"

    # Down ingest at failure_threshold=1 opens an incident (apply path).
    monitor2 = await _create_monitor(
        auth_client, agent_id=agent_id, failure_threshold=1, url="https://x.example/health"
    )
    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        RESULTS,
        {
            "monitor_id": monitor2["id"],
            "status": "down",
            "latency_ms": None,
            "status_code": None,
            "error_message": "connection refused",
            "checked_at": _at(),
        },
    )
    assert resp.status_code == 201, resp.text
    assert len(await _incidents(auth_client, monitor2["id"])) == 1

    # Nonce rows recorded only for verified requests (hash-only).
    async with AsyncSessionLocal() as db:
        nonces = (
            await db.scalars(
                select(ProbeAgentNonce).where(ProbeAgentNonce.agent_id == agent_id)
            )
        ).all()
    assert len(nonces) >= 4
    assert all(len(n.nonce_hash) == 64 for n in nonces)


async def test_token_for_signed_agent_401_and_signed_headers_for_legacy_401(auth_client):
    # Signed agent: fabricate a known vestigial token in the DB — the
    # token path must still reject it (401) because auth_mode is signed.
    enrolled = await _enrolled_signed_agent(auth_client)
    known_token = "pg_agent_known-vestigial"
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ProbeAgent)
            .where(ProbeAgent.id == enrolled["agent_id"])
            .values(hashed_token=hash_probe_agent_token(known_token))
        )
        await db.commit()
    async with _anon_client() as ac:
        ac.headers["X-Agent-Token"] = known_token
        resp = await ac.post(HEARTBEAT)
    assert resp.status_code == 401

    # Legacy agent with signed headers -> 401 (not signed mode).
    resp = await auth_client.post(AGENTS, json={"name": "legacy"})
    legacy_id = resp.json()["id"]
    resp = await _heartbeat(legacy_id, "any-key-id", "any-secret")
    assert resp.status_code == 401


async def test_signed_auth_rejects_bad_signature_tampered_body_missing_unknown(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id, key_id, secret = (
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
    )
    # Wrong secret.
    resp = await _heartbeat(agent_id, key_id, "wrong-secret")
    assert resp.status_code == 401
    # Tampered body: sign "{}" but send a different body.
    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        HEARTBEAT,
        raw_body=b'{"forged": true}',
        sign_body=b"{}",
    )
    assert resp.status_code == 401
    # Missing signature header (other headers present -> no legacy fallback).
    resp = await _heartbeat(agent_id, key_id, secret, drop_headers=("X-Agent-Signature",))
    assert resp.status_code == 401
    # Malformed signature value.
    resp = await _heartbeat(
        agent_id, key_id, secret, signature="hmac-sha256=nothex"
    )
    assert resp.status_code == 401
    # Unknown agent id.
    resp = await _heartbeat(999999, key_id, secret)
    assert resp.status_code == 401
    # Unknown key id for a real agent.
    resp = await _heartbeat(agent_id, "no-such-key-id", secret)
    assert resp.status_code == 401


async def test_signed_auth_inactive_agent_401(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    resp = await auth_client.patch(
        f"{AGENTS}/{enrolled['agent_id']}", json={"is_active": False}
    )
    assert resp.status_code == 200, resp.text
    resp = await _heartbeat(enrolled["agent_id"], enrolled["key_id"], enrolled["signing_secret"])
    assert resp.status_code == 401


@pytest.mark.parametrize("offset", [-301, 301])
async def test_timestamp_outside_skew_window_401(auth_client, offset):
    enrolled = await _enrolled_signed_agent(auth_client)
    resp = await _heartbeat(
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
        timestamp=int(time.time()) + offset,
    )
    assert resp.status_code == 401


async def test_timestamp_at_skew_boundary_200(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    resp = await _heartbeat(
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
        timestamp=int(time.time()) + 300,
    )
    assert resp.status_code == 200, resp.text


async def test_replay_same_request_409_and_nonce_reuse_409(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id, key_id, secret = (
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
    )
    now = int(time.time())
    nonce = secrets.token_urlsafe(16)
    resp = await _heartbeat(agent_id, key_id, secret, timestamp=now, nonce=nonce)
    assert resp.status_code == 200, resp.text
    # Exact replay: same timestamp + nonce + signature -> 409.
    resp = await _heartbeat(agent_id, key_id, secret, timestamp=now, nonce=nonce)
    assert resp.status_code == 409
    # Same nonce, fresh timestamp, correctly signed -> still 409.
    resp = await _heartbeat(
        agent_id, key_id, secret, timestamp=int(time.time()), nonce=nonce
    )
    assert resp.status_code == 409


async def test_failed_signature_does_not_burn_nonce(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id, key_id, secret = (
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
    )
    nonce = secrets.token_urlsafe(16)
    resp = await _heartbeat(agent_id, key_id, "wrong-secret", nonce=nonce)
    assert resp.status_code == 401
    resp = await _heartbeat(agent_id, key_id, secret, nonce=nonce)
    assert resp.status_code == 200, resp.text


# --- Result semantics unchanged -----------------------------------------------------


async def test_signed_result_semantics_unchanged(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id, key_id, secret = (
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
    )
    other = await _register_extra_client("other-org@example.com", "Other Org")
    other_agent = await _enrolled_signed_agent(other, "Other runner")

    foreign_monitor = await _create_monitor(other, agent_id=other_agent["agent_id"])
    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        RESULTS,
        {
            "monitor_id": foreign_monitor["id"],
            "status": "up",
            "checked_at": _at(),
        },
    )
    assert resp.status_code == 404

    unassigned = await _create_monitor(auth_client)
    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        RESULTS,
        {"monitor_id": unassigned["id"], "status": "up", "checked_at": _at()},
    )
    assert resp.status_code == 403

    monitor = await _create_monitor(auth_client, agent_id=agent_id)
    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        RESULTS,
        {
            "monitor_id": monitor["id"],
            "status": "up",
            "checked_at": _at(hours=-25),
        },
    )
    assert resp.status_code == 422

    # #183 monotonicity: older than last applied -> 409; exact retry -> 200.
    first = _at()
    payload = {
        "monitor_id": monitor["id"],
        "status": "up",
        "latency_ms": 10,
        "status_code": 200,
        "checked_at": first,
    }
    resp = await _signed_request(agent_id, key_id, secret, "POST", RESULTS, payload)
    assert resp.status_code == 201, resp.text
    resp = await _signed_request(
        agent_id, key_id, secret, "POST", RESULTS, dict(payload, latency_ms=11)
    )
    assert resp.status_code == 200  # idempotent retry of last applied
    resp = await _signed_request(
        agent_id,
        key_id,
        secret,
        "POST",
        RESULTS,
        dict(payload, checked_at=_at(seconds=-60)),
    )
    assert resp.status_code == 409


# --- Rotation -----------------------------------------------------------------------


async def test_rotation_grace_and_second_rotation(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id, old_key, old_secret = (
        enrolled["agent_id"],
        enrolled["key_id"],
        enrolled["signing_secret"],
    )
    resp = await auth_client.post(f"{AGENTS}/{agent_id}/rotate-signing-key")
    assert resp.status_code == 201, resp.text
    rotated = resp.json()
    assert rotated["agent_id"] == agent_id
    assert rotated["key_id"] != old_key
    assert rotated["signing_secret"] and rotated["signing_secret"] != old_secret
    assert rotated["signing_secret_prefix"] == rotated["signing_secret"][:12]
    assert rotated["previous_key_expires_at"]

    # Both keys verify during grace.
    resp = await _heartbeat(agent_id, old_key, old_secret)
    assert resp.status_code == 200, resp.text
    resp = await _heartbeat(agent_id, rotated["key_id"], rotated["signing_secret"])
    assert resp.status_code == 200, resp.text

    # Second rotation drops the first key.
    resp = await auth_client.post(f"{AGENTS}/{agent_id}/rotate-signing-key")
    assert resp.status_code == 201, resp.text
    resp = await _heartbeat(agent_id, old_key, old_secret)
    assert resp.status_code == 401
    resp = await _heartbeat(agent_id, rotated["key_id"], rotated["signing_secret"])
    assert resp.status_code == 200, resp.text


async def test_rotation_expired_grace_key_401(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client)
    agent_id = enrolled["agent_id"]
    resp = await auth_client.post(f"{AGENTS}/{agent_id}/rotate-signing-key")
    assert resp.status_code == 201, resp.text
    from datetime import UTC, datetime, timedelta

    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ProbeAgent)
            .where(ProbeAgent.id == agent_id)
            .values(previous_key_expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await db.commit()
    resp = await _heartbeat(agent_id, enrolled["key_id"], enrolled["signing_secret"])
    assert resp.status_code == 401


async def test_rotation_rbac_and_state_errors(auth_client):
    # Legacy agent -> 422.
    resp = await auth_client.post(AGENTS, json={"name": "legacy"})
    assert (
        await auth_client.post(f"{AGENTS}/{resp.json()['id']}/rotate-signing-key")
    ).status_code == 422
    # Pending signed agent -> 422.
    pending = await _create_signed_agent(auth_client, "Pending")
    assert (
        await auth_client.post(f"{AGENTS}/{pending['id']}/rotate-signing-key")
    ).status_code == 422
    # Member -> 403.
    enrolled = await _enrolled_signed_agent(auth_client, "Member-checked")
    member = await _make_teammate(auth_client, "member-rotate@example.com")
    assert (
        await member.post(f"{AGENTS}/{enrolled['agent_id']}/rotate-signing-key")
    ).status_code == 403
    # Foreign org -> 404.
    other = await _register_extra_client("rotate-foreign@example.com", "Foreign Org")
    assert (
        await other.post(f"{AGENTS}/{enrolled['agent_id']}/rotate-signing-key")
    ).status_code == 404


async def test_rotation_and_enroll_audit_without_secrets(auth_client):
    created = await _create_signed_agent(auth_client)
    resp = await _do_enroll(created["id"], created["enrollment_token"])
    assert resp.status_code == 201, resp.text
    enrolled = resp.json()
    resp = await auth_client.post(f"{AGENTS}/{enrolled['agent_id']}/rotate-signing-key")
    assert resp.status_code == 201, resp.text
    rotated = resp.json()

    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "probe_agent.rotate_signing_key"}
    )
    assert resp.status_code == 200, resp.text
    entries = resp.json()
    assert len(entries) >= 1
    assert rotated["signing_secret"] not in resp.text
    assert enrolled["signing_secret"] not in resp.text
    assert created["enrollment_token"] not in resp.text

    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "probe_agent.enroll"}
    )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) >= 1
    assert created["enrollment_token"] not in resp.text
    assert enrolled["signing_secret"] not in resp.text


# --- Cross-tenant isolation -----------------------------------------------------------


async def test_signed_agent_management_is_org_scoped(auth_client):
    enrolled = await _enrolled_signed_agent(auth_client, "Org A runner")
    other = await _register_extra_client("isolation@example.com", "Org B")

    listed = await other.get(AGENTS)
    assert listed.status_code == 200
    assert all(a["id"] != enrolled["agent_id"] for a in listed.json())

    assert (
        await other.patch(f"{AGENTS}/{enrolled['agent_id']}", json={"name": "hijacked"})
    ).status_code == 404
    assert (await other.delete(f"{AGENTS}/{enrolled['agent_id']}")).status_code == 404
    # Org A agent untouched.
    assert (await _listed(auth_client, enrolled["agent_id"]))["name"] == "Org A runner"


# --- Config bounds --------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"probe_agent_signature_max_skew_seconds": 59},
        {"probe_agent_signature_max_skew_seconds": 901},
        {"probe_agent_enrollment_ttl_hours": 0},
        {"probe_agent_enrollment_ttl_hours": 169},
        {"probe_agent_key_grace_hours": 0},
        {"probe_agent_key_grace_hours": 169},
    ],
)
def test_signed_agent_settings_bounds_rejected(overrides):
    with pytest.raises(ValueError):
        Settings(_env_file=None, **overrides)
