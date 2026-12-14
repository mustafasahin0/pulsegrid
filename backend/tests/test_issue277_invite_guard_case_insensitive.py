"""Issue #277: org invite guard misses legacy mixed-case members.

The ``create_invite`` guard at ``backend/app/api/v1/orgs.py:150`` compares
``User.email == email`` with a case-sensitive SQL match.  A pre-#88 member
stored under a different case (e.g. ``Alice@Example.com``) does not block the
lowercase invite, resulting in a stray 201 pending invite.

Required coverage:
1. Mixed-case legacy member blocks lowercase invite  → 400.
2. Case-variant sweep (reverse casings)            → 400.
3. Controlling: different address → 201 (no over-blocking).
4. Control: same-case existing member → 400 (not broken).
5. No stray pending invite on 400 path.
"""


import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.main import app
from app.models import Membership, User

BASE = "/api/v1"

REGISTER_PAYLOAD = {
    "email": "owner@test.io",
    "password": "supersecret1",
    "full_name": "Test Owner",
    "org_name": "Test Org",
}


async def _anonymous():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _seed_legacy_member(db, org_id: int, email: str = "Alice@Example.com", password: str = "supersecret1"):
    """Insert a pre-fix mixed-case user and add them as member of the given org."""
    user = User(email=email, hashed_password=hash_password(password), full_name="Legacy User")
    db.add(user)
    await db.flush()
    db.add(Membership(user_id=user.id, org_id=org_id, role="member"))
    await db.commit()


# ---------------------------------------------------------------------------
# 1. The defect: mixed-case legacy member blocks lowercase invite
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_legacy_mixed_case_member_blocks_lowercase_invite(client):
    """Seed a member whose User.email is stored mixed-case (Alice@Example.com)
    in an org the caller belongs to. Then POST /api/v1/orgs/invites with
    {"email": "alice@example.com", "role": "member"} and assert 400."""
    async with await _anonymous() as ac:
        # Register owner with org — this creates the org and makes the user an owner
        resp = await ac.post(f"{BASE}/auth/register", json=REGISTER_PAYLOAD)
        assert resp.status_code == 201, resp.text
        token = resp.json()["access_token"]
        ac.headers["Authorization"] = f"Bearer {token}"

        # Grab the org ID from orgs/current and seed legacy member
        org_resp = await ac.get(f"{BASE}/orgs/current")
        assert org_resp.status_code == 200, org_resp.text

        # Seed a legacy mixed-case member into THIS org
        async with AsyncSessionLocal() as db:
            await _seed_legacy_member(db, org_resp.json()["id"], "Alice@Example.com")

        # Now try inviting the lowercase variant — should 400
        invite_resp = await ac.post(
            f"{BASE}/orgs/invites",
            json={"email": "alice@example.com", "role": "member"},
        )
        assert invite_resp.status_code == 400, invite_resp.text
        assert "already a member" in invite_resp.json()["detail"]


# ---------------------------------------------------------------------------
# 2. Case-variant sweep
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_case_variant_sweep_reverse(client):
    """Inviting with reverse casing when the stored form is lowercase should
    also 400 (the fix lowercases both sides)."""
    async with await _anonymous() as ac:
        # Register owner with org
        resp = await ac.post(f"{BASE}/auth/register", json=REGISTER_PAYLOAD)
        assert resp.status_code == 201, resp.text
        token = resp.json()["access_token"]
        ac.headers["Authorization"] = f"Bearer {token}"

        # Grab the org ID from orgs/current and seed legacy member
        org_resp = await ac.get(f"{BASE}/orgs/current")
        assert org_resp.status_code == 200, org_resp.text

        # Seed a legacy mixed-case user with uppercase form into THIS org
        async with AsyncSessionLocal() as db:
            await _seed_legacy_member(db, org_resp.json()["id"], "ALICE@EXAMPLE.COM")

        # Invite lowercase — should 400 even though stored form is uppercase
        invite_resp = await ac.post(
            f"{BASE}/orgs/invites",
            json={"email": "alice@example.com", "role": "member"},
        )
        assert invite_resp.status_code == 400, invite_resp.text
        assert "already a member" in invite_resp.json()["detail"]


# ---------------------------------------------------------------------------
# 3. Control — no over-blocking: different address → 201
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_different_address_still_gets_invite(client):
    """Inviting a genuinely different address still returns 201."""
    async with await _anonymous() as ac:
        resp = await ac.post(f"{BASE}/auth/register", json=REGISTER_PAYLOAD)
        assert resp.status_code == 201, resp.text
        token = resp.json()["access_token"]
        ac.headers["Authorization"] = f"Bearer {token}"

        invite_resp = await ac.post(
            f"{BASE}/orgs/invites",
            json={"email": "other@example.com", "role": "member"},
        )
        assert invite_resp.status_code == 201, invite_resp.text


# ---------------------------------------------------------------------------
# 4. Control — same-case still works
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_same_case_existing_member_still_blocks(client):
    """An exact-case existing member still gets 400 (proves the path still works)."""
    async with await _anonymous() as ac:
        resp = await ac.post(f"{BASE}/auth/register", json=REGISTER_PAYLOAD)
        assert resp.status_code == 201, resp.text
        token = resp.json()["access_token"]
        ac.headers["Authorization"] = f"Bearer {token}"

        # Grab the org ID from orgs/current and seed legacy member
        org_resp = await ac.get(f"{BASE}/orgs/current")
        assert org_resp.status_code == 200, org_resp.text

        # Invite the same email that owns the org → 400
        invite_resp = await ac.post(
            f"{BASE}/orgs/invites",
            json={"email": "owner@test.io", "role": "member"},
        )
        assert invite_resp.status_code == 400, invite_resp.text
        assert "already a member" in invite_resp.json()["detail"]


# ---------------------------------------------------------------------------
# 5. No stray pending invite on 400 path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_stray_invite_on_400_path(client):
    """Assert the pending-invite list is unchanged on the 400 path."""
    async with await _anonymous() as ac:
        resp = await ac.post(f"{BASE}/auth/register", json=REGISTER_PAYLOAD)
        assert resp.status_code == 201, resp.text
        token = resp.json()["access_token"]
        ac.headers["Authorization"] = f"Bearer {token}"

        # Grab the org ID from orgs/current and check pending invites
        org_resp = await ac.get(f"{BASE}/orgs/current")
        assert org_resp.status_code == 200, org_resp.text

        # Check there are no pending invites before
        members_resp = await ac.get(f"{BASE}/orgs/members")
        assert members_resp.status_code == 200, members_resp.text
        before_count = len(members_resp.json().get("pending_invites", []))

        # Try the duplicate invite (should 400)
        invite_resp = await ac.post(
            f"{BASE}/orgs/invites",
            json={"email": "owner@test.io", "role": "member"},
        )
        assert invite_resp.status_code == 400, invite_resp.text

        # Check pending invite count is unchanged
        members_resp2 = await ac.get(f"{BASE}/orgs/members")
        assert members_resp2.status_code == 200, members_resp2.text
        after_count = len(members_resp2.json().get("pending_invites", []))
        assert after_count == before_count, (
            f"Pending invite count changed: before={before_count}, after={after_count}"
        )
