"""Regression test for #67: PATCH /maintenance-windows must require WriterRole.

Create and DELETE already depend on ``WriterRole`` (owner/admin), but PATCH
only depended on ``get_current_org``, so a read-only org member could rename,
reschedule, or widen (``monitor_id=null`` => org-wide suppression) an existing
window. A member PATCH must be 403 and leave the window unchanged, while an
owner PATCH still succeeds.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.main import app


async def _make_member(auth_client, email: str = "member-writer@test.io") -> AsyncClient:
    """Invite + accept as a read-only member; returns the member client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": resp.json()["token"],
            "password": "teammatepass1",
            "name": "Read Only Member",
        },
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def test_member_patch_maintenance_window_is_forbidden(auth_client):
    now = datetime.now(UTC)
    starts_at = now + timedelta(hours=2)
    ends_at = now + timedelta(hours=3)

    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Scoped Target", "url": "https://example.com"},
    )
    assert monitor.status_code == 201, monitor.text
    monitor_id = monitor.json()["id"]

    created = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "Scoped drill",
            "monitor_id": monitor_id,
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    window = created.json()
    assert window["monitor_id"] == monitor_id
    url = f"/api/v1/maintenance-windows/{window['id']}"

    member = await _make_member(auth_client)
    try:
        # Reads stay open to members.
        assert (await member.get("/api/v1/maintenance-windows")).status_code == 200

        # A member may not rename/reschedule the window ...
        renamed = await member.patch(url, json={"title": "Hijacked"})
        assert renamed.status_code == 403, renamed.text

        # ... and may not widen it to an org-wide suppression window.
        widened = await member.patch(url, json={"monitor_id": None})
        assert widened.status_code == 403, widened.text
    finally:
        await member.aclose()

    # The window is unchanged after the rejected member PATCHes.
    listed = await auth_client.get("/api/v1/maintenance-windows")
    assert listed.status_code == 200, listed.text
    rows = [row for row in listed.json() if row["id"] == window["id"]]
    assert len(rows) == 1
    assert rows[0]["title"] == "Scoped drill"
    assert rows[0]["monitor_id"] == monitor_id

    # The owner (writer) can still PATCH, including widening to org-wide.
    patched = await auth_client.patch(url, json={"monitor_id": None})
    assert patched.status_code == 200, patched.text
    assert patched.json()["monitor_id"] is None
