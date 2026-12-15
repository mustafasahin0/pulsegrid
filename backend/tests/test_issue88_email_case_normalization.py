"""Issue #88: account emails are case-sensitive — duplicate accounts + login mismatch.

``EmailStr`` canonicalizes only the *domain* part of an address, so a mailbox
that registers as ``Alice@Example.com`` is stored with that mixed case even
though every other email flow in the codebase lowercases first (org invites at
``orgs.py``, status-page subscribers at ``status.py``). ``/auth/register``'s
duplicate pre-check and ``/auth/login``'s lookup are exact matches, so the same
mailbox could hold two independent accounts — one per case variant, each with
its own organization — and an owner could not sign in with the variant they had
not registered with.

The fix canonicalizes the address (trim + lowercase) at the schema boundary for
register and login, and matches *existing* accounts case-insensitively so rows
written before the fix are neither duplicated nor locked out of the account
they actually own. Display names are deliberately untouched.
"""
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_invite_token, hash_password
from app.main import app
from app.models import Membership, Organization, OrgInvite, User

BASE = "/api/v1"
PASSWORD = "supersecret1"

#: Case variants of one mailbox, as an owner might type them at login.
VARIANTS = (
    "alice@example.com",
    "Alice@example.com",
    "ALICE@EXAMPLE.COM",
    "aLiCe@eXaMpLe.CoM",
)


def _register_payload(email: str, org_name: str) -> dict:
    return {
        "email": email,
        "password": PASSWORD,
        "full_name": "Case Variant",
        "org_name": org_name,
    }


async def _stored_emails() -> list[str]:
    async with AsyncSessionLocal() as db:
        return list((await db.scalars(select(User.email).order_by(User.id))).all())


async def _seed_legacy_user(
    email: str, password: str = PASSWORD, org_slug: str | None = None
) -> None:
    """Insert an account row the way the pre-#88 register handler would have.

    ``EmailStr`` lowercases the domain but preserves the local part, so a
    pre-fix account can be stored with any mix of case. ``org_slug`` gives the
    account the workspace + owner membership a real registration would have
    created, which ``/auth/me`` requires.
    """
    async with AsyncSessionLocal() as db:
        user = User(
            email=email,
            hashed_password=hash_password(password),
            full_name="Legacy User",
        )
        db.add(user)
        await db.flush()
        if org_slug is not None:
            org = Organization(
                name="Legacy Workspace",
                slug=org_slug,
                plan="free",
                max_monitors=3,
            )
            db.add(org)
            await db.flush()
            db.add(Membership(user_id=user.id, org_id=org.id, role="owner"))
        await db.commit()


async def _seed_legacy_invite(email: str, token: str) -> int:
    """Insert an org + a pending invite whose email kept mixed case.

    ``token`` is the plaintext the invitee holds; the row stores its digest, as
    every invite row has since #403 — including pre-existing ones, which the
    #403 data migration rewrites in place. So "legacy" here means the *email*
    casing is untouched by canonicalization, not that the token is stored raw.
    """
    async with AsyncSessionLocal() as db:
        org = Organization(
            name="Invite Org", slug="invite-org", plan="free", max_monitors=3
        )
        db.add(org)
        await db.flush()
        db.add(
            OrgInvite(
                org_id=org.id,
                email=email,
                role="member",
                token=hash_invite_token(token),
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        await db.commit()
        return org.id


async def _anonymous() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


# --- Register canonicalizes what it stores ------------------------------------


async def test_register_stores_the_canonical_lowercase_email(client):
    """Registering a mixed-case address must store (and report) it lowercase."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("Alice@Example.com", "Alice Workspace"),
    )
    assert resp.status_code == 201, resp.text

    client.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    me = await client.get(f"{BASE}/auth/me")
    assert me.status_code == 200, me.text
    assert me.json()["user"]["email"] == "alice@example.com"

    # Exactly one row, and it is the canonical form — not the address as typed.
    assert await _stored_emails() == ["alice@example.com"]


async def test_register_case_variant_conflicts_instead_of_duplicating(client):
    """The same mailbox in a second case variant must 409, not mint account #2."""
    first = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("Alice@Example.com", "Alice Workspace"),
    )
    assert first.status_code == 201, first.text

    second = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("alice@example.com", "Alice Workspace"),
    )
    assert second.status_code == 409, second.text
    assert second.json()["detail"] == "Email already registered"

    # One account and one workspace: the loser's org must not be orphaned.
    assert await _stored_emails() == ["alice@example.com"]
    async with AsyncSessionLocal() as db:
        slugs = list((await db.scalars(select(Organization.slug))).all())
    assert slugs == ["alice-workspace"]


async def test_register_over_a_legacy_mixed_case_account_conflicts(client):
    """A pre-fix row stored mixed-case must still block the lowercase variant.

    Without a case-insensitive pre-check the canonical new registration would
    sail past the exact match and create the duplicate the issue describes.
    """
    await _seed_legacy_user("Legacy@Example.com")

    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("legacy@example.com", "Legacy Workspace"),
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Email already registered"

    # The legacy row is left as-is (this fix never rewrites stored data) and
    # no second account was created beside it.
    assert await _stored_emails() == ["Legacy@Example.com"]


# --- Login accepts any case variant -------------------------------------------


@pytest.mark.parametrize("variant", VARIANTS)
async def test_login_accepts_every_case_variant(client, variant):
    """An account registered lowercase must be reachable from any case variant."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("alice@example.com", "Alice Workspace"),
    )
    assert resp.status_code == 201, resp.text

    async with await _anonymous() as ac:
        login = await ac.post(
            f"{BASE}/auth/login", json={"email": variant, "password": PASSWORD}
        )
        assert login.status_code == 200, login.text
        ac.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        me = await ac.get(f"{BASE}/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["user"]["email"] == "alice@example.com"


@pytest.mark.parametrize("variant", VARIANTS)
async def test_legacy_mixed_case_account_is_not_locked_out(client, variant):
    """A pre-fix row keeps working: the owner can sign in with any variant.

    Canonicalizing only the *input* would regress these accounts — their
    stored address is mixed-case, so an exact match on the lowered input
    would 401 them out of their own account.
    """
    await _seed_legacy_user("Alice@Example.com", org_slug="legacy-workspace")

    async with await _anonymous() as ac:
        login = await ac.post(
            f"{BASE}/auth/login", json={"email": variant, "password": PASSWORD}
        )
        assert login.status_code == 200, login.text
        ac.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        me = await ac.get(f"{BASE}/auth/me")
        assert me.status_code == 200, me.text
        # ``UserRead`` validates through ``EmailStr``, which lowercases the
        # domain of whatever is stored; the pre-fix local-part case survives.
        assert me.json()["user"]["email"] == "Alice@example.com"

    # The fix never rewrites stored data — the legacy row is untouched.
    assert await _stored_emails() == ["Alice@Example.com"]


async def test_legacy_case_variant_pair_resolves_to_the_password_owner(client):
    """Pre-fix duplicate rows for one mailbox: the password picks the account.

    Both variants existed as separate accounts before the fix. A case-
    insensitive lookup must not silently bind the owner to whichever row the
    database happens to return first; the supplied password decides, and each
    account is told apart by its own workspace.
    """
    await _seed_legacy_user(
        "Dup@Example.com", password="password-one", org_slug="dup-one"
    )
    await _seed_legacy_user(
        "dup@example.com", password="password-two", org_slug="dup-two"
    )

    async with await _anonymous() as ac:
        first = await ac.post(
            f"{BASE}/auth/login",
            json={"email": "dup@example.com", "password": "password-one"},
        )
        assert first.status_code == 200, first.text
        ac.headers["Authorization"] = f"Bearer {first.json()['access_token']}"
        me = await ac.get(f"{BASE}/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["organization"]["slug"] == "dup-one"

        second = await ac.post(
            f"{BASE}/auth/login",
            json={"email": "DUP@EXAMPLE.COM", "password": "password-two"},
        )
        assert second.status_code == 200, second.text
        ac.headers["Authorization"] = f"Bearer {second.json()['access_token']}"
        me = await ac.get(f"{BASE}/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["organization"]["slug"] == "dup-two"


async def test_login_still_rejects_a_wrong_password_and_unknown_mailbox(client):
    """Canonicalizing must not weaken the 401 for bad credentials."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("alice@example.com", "Alice Workspace"),
    )
    assert resp.status_code == 201, resp.text

    async with await _anonymous() as ac:
        wrong = await ac.post(
            f"{BASE}/auth/login",
            json={"email": "ALICE@Example.com", "password": "not-the-password"},
        )
        assert wrong.status_code == 401, wrong.text

        unknown = await ac.post(
            f"{BASE}/auth/login",
            json={"email": "Nobody@Example.com", "password": PASSWORD},
        )
        assert unknown.status_code == 401, unknown.text


# --- Accept-invite user-creation path -----------------------------------------


async def test_accept_invite_canonicalizes_the_created_account_email(client):
    """A new account created by accepting an invite is stored lowercase.

    The invite row here predates the invite-side lowercasing, so the
    handler — not the invite — is what has to canonicalize.
    """
    await _seed_legacy_invite("Newbie@Example.com", "invite-token-88")

    async with await _anonymous() as ac:
        accept = await ac.post(
            f"{BASE}/auth/accept-invite",
            json={
                "token": "invite-token-88",
                "password": PASSWORD,
                "name": "New B",
            },
        )
        assert accept.status_code == 200, accept.text
        ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
        me = await ac.get(f"{BASE}/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["user"]["email"] == "newbie@example.com"

    assert await _stored_emails() == ["newbie@example.com"]

    # And the freshly created account is reachable from any case variant.
    async with await _anonymous() as ac:
        login = await ac.post(
            f"{BASE}/auth/login",
            json={"email": "NEWBIE@Example.COM", "password": PASSWORD},
        )
        assert login.status_code == 200, login.text


async def test_accept_invite_new_user_path_does_not_duplicate_a_legacy_account(client):
    """An invite for the lowercase form must not mint a second account when a
    mixed-case pre-fix row already owns that mailbox."""
    await _seed_legacy_user("Existing@Example.com")
    await _seed_legacy_invite("existing@example.com", "invite-token-88b")

    async with await _anonymous() as ac:
        resp = await ac.post(
            f"{BASE}/auth/accept-invite",
            json={"token": "invite-token-88b", "password": PASSWORD},
        )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == (
        "Email already registered — sign in, then accept the invite"
    )
    assert await _stored_emails() == ["Existing@Example.com"]


async def test_existing_legacy_account_can_accept_an_invite_for_its_mailbox(client):
    """A signed-in mixed-case account matches a lowercase invite (no 403)."""
    await _seed_legacy_user("Existing@Example.com")
    await _seed_legacy_invite("existing@example.com", "invite-token-88c")

    async with await _anonymous() as ac:
        login = await ac.post(
            f"{BASE}/auth/login",
            json={"email": "EXISTING@example.com", "password": PASSWORD},
        )
        assert login.status_code == 200, login.text
        ac.headers["Authorization"] = f"Bearer {login.json()['access_token']}"

        accept = await ac.post(
            f"{BASE}/auth/accept-invite", json={"token": "invite-token-88c"}
        )
        assert accept.status_code == 200, accept.text

    # Still exactly one account for the mailbox, now a member of the invited org.
    assert await _stored_emails() == ["Existing@Example.com"]
    async with AsyncSessionLocal() as db:
        memberships = list(
            (await db.scalars(select(Organization.name).order_by(Organization.id))).all()
        )
    assert memberships == ["Invite Org"]
