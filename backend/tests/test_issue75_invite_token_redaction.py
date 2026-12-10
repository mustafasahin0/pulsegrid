"""Issue #75: pending invite tokens must not leak through the members listing.

``GET /orgs/members`` is open to every human org member (including the
read-only ``member`` role) and used to serialize pending invites through
``InviteRead`` — token included. A read-only member could therefore read a
live pending *admin* invite token and redeem it via ``POST
/auth/accept-invite`` (new-user path), escalating itself to admin and
pre-empting the intended invitee.

The ``OrgInvite`` model documents the intended contract: the token is the
shareable secret, "returned once, in the invite payload". The listing now
uses a token-free ``PendingInviteRead`` schema; only the WriterRole-gated
``POST /orgs/invites`` response carries the token (mirroring #64's
hint-only webhook secrets, #69/#70's credential redaction and the
on-call calendar-token pattern).
"""
from httpx import ASGITransport, AsyncClient

from app.main import app

MEMBERS = "/api/v1/orgs/members"
INVITES = "/api/v1/orgs/invites"
ACCEPT = "/api/v1/auth/accept-invite"

INVITEE = "admin-target75@test.io"
MEMBER_EMAIL = "reader75@test.io"
ADMIN_EMAIL = "admin75@test.io"


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    """Join ``email`` to the owner's org with ``role`` via a fresh invite."""
    resp = await auth_client.post(INVITES, json={"email": email, "role": role})
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        ACCEPT,
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


def _pending_for(body: dict, email: str) -> dict:
    matches = [i for i in body["pending_invites"] if i["email"] == email]
    assert len(matches) == 1, body["pending_invites"]
    return matches[0]


async def test_member_listing_hides_pending_invite_tokens(auth_client):
    """The regression: a read-only member must not see invite tokens."""
    created = await auth_client.post(INVITES, json={"email": INVITEE, "role": "admin"})
    assert created.status_code == 201, created.text
    token = created.json()["token"]
    member = await _make_teammate(auth_client, MEMBER_EMAIL, role="member")

    resp = await member.get(MEMBERS)
    assert resp.status_code == 200, resp.text
    # The raw token must not appear anywhere in the payload...
    assert token not in resp.text
    # ...and the pending-invite schema itself is token-free.
    item = _pending_for(resp.json(), INVITEE)
    assert "token" not in item
    # The roster metadata the settings UI renders stays intact.
    assert item["role"] == "admin"
    assert item["expires_at"]
    assert item["id"]


async def test_owner_and_admin_listings_are_token_free(auth_client):
    """Tokens are returned exactly once — in the creation response."""
    created = await auth_client.post(INVITES, json={"email": INVITEE, "role": "admin"})
    assert created.status_code == 201, created.text
    token = created.json()["token"]
    assert token  # the WriterRole-gated creation response still carries it
    admin = await _make_teammate(auth_client, ADMIN_EMAIL, role="admin")

    for client in (auth_client, admin):
        resp = await client.get(MEMBERS)
        assert resp.status_code == 200, resp.text
        assert token not in resp.text
        assert "token" not in _pending_for(resp.json(), INVITEE)


async def test_listing_reads_do_not_break_or_mutate_the_token(auth_client):
    """Redaction is response-only: the stored token still redeems."""
    created = await auth_client.post(
        INVITES, json={"email": INVITEE, "role": "member"}
    )
    assert created.status_code == 201, created.text
    token = created.json()["token"]
    member = await _make_teammate(auth_client, MEMBER_EMAIL, role="member")

    # A few member reads (guards the ORM-row-mutation trap: the listing
    # must not dirty or strip the stored row)...
    for _ in range(2):
        resp = await member.get(MEMBERS)
        assert resp.status_code == 200, resp.text
        assert token not in resp.text

    # ...then the intended invitee can still redeem the original token.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as invitee:
        accept = await invitee.post(
            ACCEPT,
            json={"token": token, "password": "inviteepass1", "name": "Invitee"},
        )
        assert accept.status_code == 200, accept.text
        assert accept.json()["access_token"]
