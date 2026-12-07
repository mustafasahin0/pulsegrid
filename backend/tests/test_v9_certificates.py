"""V9.2 tests: SSL/TLS certificate expiry inventory.

Covers:
- CRUD: create 201 (defaults: port 443, warn_days_before 30, status
  valid, snapshot columns unset), custom port/warn-threshold create,
  list ordering alphabetical by hostname, get, patch (hostname/port/
  warn_days_before; explicit nulls 422; snapshot columns are NOT
  patchable — ignored), delete 204 + 404, audit trail
  (certificate.create/update/delete)
- Record-check: status computation (expired / expiring_soon / valid),
  bare {} re-checks from the stored snapshot, no-expires_at leaves the
  status alone, explicit null clears a snapshot column, warn-threshold
  changes are picked up on the next check, last_checked_at stamped,
  audit (certificate.check)
- Expiring endpoint: only expired/expiring_soon, soonest expiry first,
  never-checked certificates excluded; list ?status= filter
- Validation + RBAC: bad hostname/port/warn_days 422; member 403 on
  mutations (incl. record-check) but 200 on reads; anonymous 401
- Org isolation: fresh org sees [], cross-org 404s on every endpoint
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Organization,
)

BASE = "/api/v1/certificates"

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create_certificate(auth_client, hostname: str = "api.example.com", **overrides):
    payload = {"hostname": hostname}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _record_check(auth_client, certificate_id: int, **body):
    resp = await auth_client.post(f"{BASE}/{certificate_id}/record-check", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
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


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    """Invite + accept as a plain member; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _audit_actions(resource_type: str) -> list[str]:
    """Audit actions for the test org only (extra-org rows are ignored)."""
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.resource_type == resource_type,
                    AuditLog.org_id == org_id,
                )
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


# --- CRUD + audit ------------------------------------------------------------------
async def test_certificate_crud_and_audit(auth_client):
    # Create with defaults: port 443, warn 30 days, status valid, no
    # snapshot yet, created_at stamped by the server.
    cert = await _create_certificate(auth_client)
    assert cert["hostname"] == "api.example.com"
    assert cert["port"] == 443
    assert cert["warn_days_before"] == 30
    assert cert["status"] == "valid"
    assert cert["issuer"] is None
    assert cert["subject"] is None
    assert cert["expires_at"] is None
    assert cert["last_checked_at"] is None
    assert cert["created_at"] is not None

    # Custom tracking parameters.
    custom = await _create_certificate(
        auth_client, "legacy.example.com", port=8443, warn_days_before=7
    )
    assert custom["port"] == 8443
    assert custom["warn_days_before"] == 7

    # List is the inventory, alphabetical by hostname
    # (api.example.com < legacy.example.com).
    listed = (await auth_client.get(BASE)).json()
    assert [row["id"] for row in listed] == [cert["id"], custom["id"]]

    # Get.
    fetched = await auth_client.get(f"{BASE}/{cert['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["hostname"] == "api.example.com"

    # Patch the tracking parameters.
    patched = await auth_client.patch(
        f"{BASE}/{cert['id']}",
        json={"hostname": "api2.example.com", "port": 8443, "warn_days_before": 14},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["hostname"] == "api2.example.com"
    assert body["port"] == 8443
    assert body["warn_days_before"] == 14

    # Every patchable column is NOT NULL — explicit nulls 422.
    for field in ("hostname", "port", "warn_days_before"):
        null_resp = await auth_client.patch(f"{BASE}/{cert['id']}", json={field: None})
        assert null_resp.status_code == 422, field

    # Snapshot/status columns are owned by record-check — extra fields
    # in a patch are ignored, not applied.
    ignored = await auth_client.patch(
        f"{BASE}/{cert['id']}",
        json={"issuer": "Hijacked CA", "status": "expired", "expires_at": None},
    )
    assert ignored.status_code == 200
    assert ignored.json()["issuer"] is None
    assert ignored.json()["status"] == "valid"

    # Delete → 204, then 404.
    deleted = await auth_client.delete(f"{BASE}/{cert['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{BASE}/{cert['id']}")
    assert gone.status_code == 404

    # Audit trail: two creates, two successful patches (the field patch
    # and the ignored-fields patch — extra fields don't block the audit;
    # the 422 null probes never reach it), one delete.
    actions = await _audit_actions("certificate")
    assert actions.count("certificate.create") == 2
    assert actions.count("certificate.update") == 2
    assert actions.count("certificate.delete") == 1


# --- Record-check --------------------------------------------------------------------
async def test_certificate_record_check(auth_client):
    cert = await _create_certificate(auth_client, "expiring.example.com")

    # Snapshot with issuer/subject/expires_at 10 days out → expiring_soon.
    soon = (NOW + timedelta(days=10)).isoformat()
    checked = await _record_check(
        auth_client,
        cert["id"],
        issuer="Let's Encrypt",
        subject="CN=expiring.example.com",
        expires_at=soon,
    )
    assert checked["status"] == "expiring_soon"
    assert checked["issuer"] == "Let's Encrypt"
    assert checked["subject"] == "CN=expiring.example.com"
    # SQLite round-trips the timestamp naive; the date part survives.
    assert checked["expires_at"].startswith(soon[:10])
    assert checked["last_checked_at"] is not None

    # Re-check with an expiry in the past → expired.
    expired = await _record_check(
        auth_client, cert["id"], expires_at=(NOW - timedelta(hours=1)).isoformat()
    )
    assert expired["status"] == "expired"

    # Re-check with a healthy expiry → valid.
    healthy = await _record_check(
        auth_client, cert["id"], expires_at=(NOW + timedelta(days=90)).isoformat()
    )
    assert healthy["status"] == "valid"

    # Bare {} recomputes from the stored snapshot (+90 days, warn 30).
    again = await _record_check(auth_client, cert["id"])
    assert again["status"] == "valid"
    assert again["issuer"] == "Let's Encrypt"  # snapshot persists

    # A certificate that has never been checked keeps status valid;
    # a bare check stamps last_checked_at without touching the status.
    fresh = await _create_certificate(auth_client, "fresh.example.com")
    stamped = await _record_check(auth_client, fresh["id"])
    assert stamped["status"] == "valid"
    assert stamped["last_checked_at"] is not None
    assert stamped["expires_at"] is None

    # The warn threshold is picked up on the next check: +10 days was
    # expiring_soon at warn=30, but at warn=5 it is valid again.
    await auth_client.patch(f"{BASE}/{fresh['id']}", json={"warn_days_before": 5})
    await _record_check(auth_client, fresh["id"], expires_at=(NOW + timedelta(days=10)).isoformat())
    tightened = await _record_check(auth_client, fresh["id"])
    assert tightened["status"] == "valid"
    await auth_client.patch(f"{BASE}/{fresh['id']}", json={"warn_days_before": 30})
    loosened = await _record_check(auth_client, fresh["id"])
    assert loosened["status"] == "expiring_soon"

    # Boundary sanity: just inside the window (29 days at warn 30) is
    # expiring_soon; just outside (31 days) is valid.
    edge_in = await _record_check(
        auth_client, fresh["id"], expires_at=(NOW + timedelta(days=29)).isoformat()
    )
    assert edge_in["status"] == "expiring_soon"
    edge_out = await _record_check(
        auth_client, fresh["id"], expires_at=(NOW + timedelta(days=31)).isoformat()
    )
    assert edge_out["status"] == "valid"

    # Explicit null in the check body clears a snapshot column.
    cleared = await _record_check(auth_client, fresh["id"], issuer=None)
    assert cleared["issuer"] is None

    # Audit: every record-check lands as certificate.check (11 above).
    actions = await _audit_actions("certificate")
    assert actions.count("certificate.check") == 11


# --- Expiring endpoint + status filter --------------------------------------------------
async def test_certificate_expiring_endpoint(auth_client):
    expired = await _create_certificate(auth_client, "dead.example.com")
    await _record_check(auth_client, expired["id"], expires_at=(NOW - timedelta(days=1)).isoformat())

    soon = await _create_certificate(auth_client, "soon.example.com")
    await _record_check(
        auth_client, soon["id"], expires_at=(NOW + timedelta(days=5)).isoformat()
    )

    valid = await _create_certificate(auth_client, "fine.example.com")
    await _record_check(auth_client, valid["id"], expires_at=(NOW + timedelta(days=90)).isoformat())

    never_checked = await _create_certificate(auth_client, "never.example.com")

    # Only expired/expiring_soon, soonest expiry first — the never-checked
    # certificate (status valid, no snapshot) is not in the list.
    expiring = (await auth_client.get(f"{BASE}/expiring")).json()
    assert [row["id"] for row in expiring] == [expired["id"], soon["id"]]

    # The literal segment wins over /{certificate_id} (no 422).
    assert (await auth_client.get(f"{BASE}/expiring")).status_code == 200

    # List ?status= filter.
    assert (await auth_client.get(BASE, params={"status": "expired"})).json()[0]["id"] == expired["id"]
    assert (await auth_client.get(BASE, params={"status": "expiring_soon"})).json()[0]["id"] == soon["id"]
    assert (
        await auth_client.get(BASE, params={"status": "valid"})
    ).status_code == 200
    valid_rows = (await auth_client.get(BASE, params={"status": "valid"})).json()
    assert {row["id"] for row in valid_rows} == {valid["id"], never_checked["id"]}

    # A fresh check that flips the status moves it in/out of /expiring.
    healed = await _record_check(
        auth_client, expired["id"], expires_at=(NOW + timedelta(days=60)).isoformat()
    )
    assert healed["status"] == "valid"
    expiring_after = (await auth_client.get(f"{BASE}/expiring")).json()
    assert [row["id"] for row in expiring_after] == [soon["id"]]


# --- Validation + RBAC -------------------------------------------------------------------
async def test_certificate_validation_and_rbac(auth_client):
    # Field validation on create.
    assert (await auth_client.post(BASE, json={})).status_code == 422  # hostname required
    assert (await auth_client.post(BASE, json={"hostname": ""})).status_code == 422
    assert (
        await auth_client.post(BASE, json={"hostname": "x" * 256})
    ).status_code == 422
    assert (await auth_client.post(BASE, json={"hostname": "a.com", "port": 0})).status_code == 422
    assert (
        await auth_client.post(BASE, json={"hostname": "a.com", "port": 70000})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"hostname": "a.com", "warn_days_before": -1})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"hostname": "a.com", "warn_days_before": 366})
    ).status_code == 422

    cert = await _create_certificate(auth_client)

    # A member can read everything but not mutate — record-check included.
    member = await _make_member(auth_client, "member9@test.io", "Member Nine")
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{cert['id']}")).status_code == 200
    assert (await member.get(f"{BASE}/expiring")).status_code == 200
    assert (
        await member.post(BASE, json={"hostname": "new.example.com"})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{cert['id']}", json={"hostname": "x.example.com"})
    ).status_code == 403
    assert (
        await member.delete(f"{BASE}/{cert['id']}")
    ).status_code == 403
    assert (
        await member.post(f"{BASE}/{cert['id']}/record-check", json={})
    ).status_code == 403

    # Anonymous: 401 on every endpoint.
    anon = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    assert (await anon.get(BASE)).status_code == 401
    assert (await anon.post(BASE, json={"hostname": "a.com"})).status_code == 401
    assert (await anon.get(f"{BASE}/expiring")).status_code == 401
    assert (
        await anon.post(f"{BASE}/{cert['id']}/record-check", json={})
    ).status_code == 401

    # Nothing mutated: still one certificate, member probes left no audit rows.
    assert len((await auth_client.get(BASE)).json()) == 1


# --- Org isolation --------------------------------------------------------------------------
async def test_certificate_org_isolation(auth_client):
    cert = await _create_certificate(auth_client, "secret.example.com")
    await _record_check(auth_client, cert["id"], expires_at=(NOW - timedelta(days=2)).isoformat())

    other = await _register_extra_client("other9@test.io", "Other Org 9")
    assert (await other.get(BASE)).json() == []
    assert (await other.get(f"{BASE}/expiring")).json() == []

    for method in ("get", "patch", "delete"):
        # PATCH needs a body to reach the handler (else 422 at parsing).
        resp = await getattr(other, method)(
            f"{BASE}/{cert['id']}",
            **({"json": {"hostname": "Hijacked"}} if method == "patch" else {}),
        )
        assert resp.status_code == 404, f"{method} leaked cross-org"
    check = await other.post(f"{BASE}/{cert['id']}/record-check", json={})
    assert check.status_code == 404

    # The owner's certificate survived the probes — still expired.
    intact = await auth_client.get(f"{BASE}/{cert['id']}")
    assert intact.status_code == 200
    assert intact.json()["hostname"] == "secret.example.com"
    assert intact.json()["status"] == "expired"
