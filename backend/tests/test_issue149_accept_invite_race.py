"""Regression tests for #149: concurrent accept-invite races return 500.

``accept_invite`` is check-then-act: it reads the invite, probes for an
existing user / membership, then inserts and commits. Two concurrent accepts
of the same invite both pass every check; the loser's INSERT violates
``users.email`` (new-user path) or ``uq_membership_user_org`` (membership
path) and the ``IntegrityError`` escapes unhandled — a 500 instead of the
410/409 a sequential second accept returns. Real-world triggers: the
invitee double-clicks accept, an email-scanner pre-fetch races the real
submit, or a client retries on timeout.

The fix runs both inserts inside SAVEPOINTs (mirroring #147's cluster
upsert), so a collision rolls back only the losing insert; the handler then
re-reads the invite/user state and returns the same response a sequential
second accept would get — 410 when the winner already consumed the invite,
409 when the address is registered. A collision the re-read cannot attribute
to the race is re-raised to stay visible (never masked as a success).

SQLite serializes writes (tests/conftest.py forces in-memory SQLite), so a
"two concurrent accepts race" test would pass at the unfixed head and prove
nothing. These tests instead FORCE the conflict the way #147's tests do:
the winner's rows are committed up front, and the handler's lookups are
blinded to miss them — exactly the window a concurrent accept exploits — so
the INSERTs genuinely collide on the unique constraints and the handling
branches execute. The blinding wraps ``session.scalar`` on the request's own
DB session (via a ``get_db`` dependency override); the collisions, the
savepoints, and the re-reads are all real.
"""
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.v1.auth import _reload_invite
from app.core.database import AsyncSessionLocal, get_db
from app.core.security import hash_invite_token, hash_password
from app.main import app
from app.models import Membership, OrgInvite, User

# Sentinel: this lookup position runs for real (no blinding).
_REAL = object()


def _blind_scalar(session, rules, monkeypatch) -> None:
    """Wrap ``session.scalar`` so selected lookups return canned values.

    ``rules`` maps a model entity to a per-entity list of canned results,
    indexed by the 1-based call count for statements selecting that entity
    (``_REAL`` entries and positions past the end run for real). This
    simulates the race window: the handler's pre-checks miss rows a
    concurrent winner has already committed, while the fix's post-collision
    re-reads (later calls) see the committed truth.
    """
    real_scalar = session.scalar
    counts: dict = {}

    async def blinded(statement, *args, **kwargs):
        entities = {
            d.get("entity")
            for d in getattr(statement, "column_descriptions", None) or []
        }
        for entity in entities & rules.keys():
            idx = counts.get(entity, 0)
            counts[entity] = idx + 1
            if idx < len(rules[entity]):
                rule = rules[entity][idx]
                if rule is not _REAL:
                    return rule
        return await real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", blinded)


@pytest_asyncio.fixture
async def race_db(client, monkeypatch):
    """Install a ``get_db`` override whose session's ``scalar`` is blinded.

    Call ``install(rules)`` immediately before the raced request so only
    that request (and any later one) sees the blinded session; the override
    is removed on teardown.
    """

    def install(rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_scalar(session, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


async def _stale_invite(token: str) -> OrgInvite:
    """A transient ``OrgInvite`` mimicking the handler's pre-race read.

    The winner has already committed (``accepted_at`` set on the real row),
    but the handler read the invite before that commit — its view still
    shows the invite as pending. Other fields are the real row's.
    """
    async with AsyncSessionLocal() as s:
        real = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        assert real is not None
        return OrgInvite(
            id=real.id,
            org_id=real.org_id,
            email=real.email,
            role=real.role,
            token=real.token,
            expires_at=real.expires_at,
            accepted_at=None,  # the race window: winner not yet visible
            created_at=real.created_at,
        )


async def _anon_client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )


async def _invite_token(auth_client: AsyncClient, email: str) -> str:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["token"]


async def _counts(token: str, email: str | None) -> tuple[int, int, int | None]:
    """(users with email, memberships for the invite's org+email, accepted?)."""
    async with AsyncSessionLocal() as s:
        invite = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        users = 0
        if email is not None:
            users = await s.scalar(
                select(func.count())
                .select_from(User)
                .where(func.lower(User.email) == email.lower())
            )
        memberships = await s.scalar(
            select(func.count())
            .select_from(Membership)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.org_id == invite.org_id,
                func.lower(User.email) == invite.email.lower(),
            )
        )
        return users, memberships, invite.accepted_at


async def test_new_user_collision_pending_invite_returns_409(
    auth_client, race_db, monkeypatch
):
    """New-user path: a concurrent account for the same address was committed
    first; the loser's user INSERT collides on ``users.email`` and must return
    the sequential duplicate's 409 — not an unhandled IntegrityError 500.

    Simulated winner: only the User row (a concurrent /register, or an accept
    whose invite re-read will show still-pending). The handler's email probe
    is blinded to miss it; the fix's post-collision re-read sees it.
    """
    email = "racer409@test.io"
    token = await _invite_token(auth_client, email)

    # The concurrent winner's committed account.
    async with AsyncSessionLocal() as s:
        s.add(
            User(
                email=email,
                hashed_password=hash_password("racepass1"),
                full_name="Race Winner",
            )
        )
        await s.commit()

    # Blind the handler's invited-email probe; the fix's re-read (2nd User
    # lookup) runs for real and finds the winner.
    race_db({User: [None]})

    async with await _anon_client() as anon:
        resp = await anon.post(
            "/api/v1/auth/accept-invite",
            json={"token": token, "password": "racepass1", "name": "Racer"},
        )

    assert resp.status_code == 409, resp.text
    assert "Email already registered" in resp.json()["detail"]

    # The loser committed nothing: exactly one account, no membership, and
    # the invite is still pending (the winner never consumed it).
    users, memberships, accepted = await _counts(token, email)
    assert users == 1
    assert memberships == 0
    assert accepted is None


async def test_new_user_race_accepted_invite_returns_410(
    auth_client, race_db, monkeypatch
):
    """The real race: two concurrent new-user accepts. The winner committed
    user + membership + ``accepted_at``; the loser's user INSERT collides and
    its invite re-read shows the invite consumed → 410, exactly what a
    sequential second accept returns. At the unfixed head the loser's flush
    raises an unhandled IntegrityError (500).
    """
    email = "racer410@test.io"
    token = await _invite_token(auth_client, email)

    # The winner's full committed accept state.
    async with AsyncSessionLocal() as s:
        invite = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        winner = User(
            email=email,
            hashed_password=hash_password("racepass1"),
            full_name="Race Winner",
        )
        s.add(winner)
        await s.flush()
        s.add(
            Membership(user_id=winner.id, org_id=invite.org_id, role=invite.role)
        )
        invite.accepted_at = datetime.now(UTC)
        await s.commit()
        winner_id = winner.id

    # The handler's invite read is the pre-race view (pending); its email
    # probe misses the winner's committed account. The fix's re-reads run
    # for real: the invite shows accepted → 410.
    stale = await _stale_invite(token)
    race_db({OrgInvite: [stale], User: [None]})

    async with await _anon_client() as anon:
        resp = await anon.post(
            "/api/v1/auth/accept-invite",
            json={"token": token, "password": "racepass1", "name": "Racer"},
        )

    assert resp.status_code == 410, resp.text
    assert resp.json()["detail"] == "Invite already accepted"

    # The loser committed nothing of its own.
    users, memberships, accepted = await _counts(token, email)
    assert users == 1
    assert memberships == 1
    assert accepted is not None
    async with AsyncSessionLocal() as s:
        invite = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        member = await s.scalar(
            select(Membership).where(
                Membership.org_id == invite.org_id,
                Membership.user_id == winner_id,
            )
        )
        # The single membership belongs to the winner, not a loser twin.
        assert member is not None


async def test_membership_collision_accepted_invite_returns_410(
    auth_client, race_db, monkeypatch
):
    """Existing-user path (the double-clicked accept): a concurrent accept of
    the same invite committed the membership + ``accepted_at``; the loser's
    membership INSERT collides on ``uq_membership_user_org`` and must return
    410 — at the unfixed head the collision surfaces at the final commit as
    an unhandled IntegrityError (500).
    """
    email = "veteran410@test.io"
    token = await _invite_token(auth_client, email)

    # The invitee's own account (registered elsewhere; not a member yet).
    veteran = await _anon_client()
    reg = await veteran.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Veteran V",
            "org_name": "Veteran Org",
        },
    )
    assert reg.status_code == 201, reg.text
    veteran.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"

    # The concurrent winner's committed state: membership + consumed invite.
    async with AsyncSessionLocal() as s:
        invite = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        winner_user = await s.scalar(
            select(User).where(func.lower(User.email) == email)
        )
        s.add(
            Membership(
                user_id=winner_user.id, org_id=invite.org_id, role=invite.role
            )
        )
        invite.accepted_at = datetime.now(UTC)
        await s.commit()
        winner_membership_id = (
            await s.scalar(
                select(Membership.id).where(
                    Membership.user_id == winner_user.id,
                    Membership.org_id == invite.org_id,
                )
            )
        )

    # The handler's invite read is the pre-race view (pending); its
    # membership probe misses the winner's committed membership. The fix's
    # re-read runs for real: the invite shows accepted → 410.
    stale = await _stale_invite(token)
    race_db({OrgInvite: [stale], Membership: [None]})

    resp = await veteran.post("/api/v1/auth/accept-invite", json={"token": token})
    await veteran.aclose()

    assert resp.status_code == 410, resp.text
    assert resp.json()["detail"] == "Invite already accepted"

    # Exactly one membership row for (invitee, invited org), and it is the
    # winner's (the loser's was rolled back at the savepoint, not committed
    # as a twin). The invitee's own registration org is a different org.
    users, memberships, accepted = await _counts(token, email)
    assert memberships == 1
    assert accepted is not None
    async with AsyncSessionLocal() as s:
        invite = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        survivor = await s.scalar(
            select(Membership).where(
                Membership.user_id == winner_user.id,
                Membership.org_id == invite.org_id,
            )
        )
        assert survivor is not None
        assert survivor.id == winner_membership_id


async def test_unattributable_collision_is_not_masked(
    auth_client, race_db, monkeypatch
):
    """A collision the post-conflict re-reads cannot attribute to the race
    (both re-reads blinded to miss the winner's rows) is a genuine integrity
    failure and must stay visible, not be swallowed as a clean 410/409 —
    mirroring #147's non-race test.
    """
    email = "racer500@test.io"
    token = await _invite_token(auth_client, email)

    async with AsyncSessionLocal() as s:
        s.add(
            User(
                email=email,
                hashed_password=hash_password("racepass1"),
                full_name="Race Winner",
            )
        )
        await s.commit()

    # Blind the handler's probe AND both of the fix's re-reads: the collision
    # cannot be attributed, so it must propagate.
    race_db({User: [None, None], OrgInvite: [_REAL, None]})

    async with await _anon_client() as anon:
        with pytest.raises(IntegrityError):
            await anon.post(
                "/api/v1/auth/accept-invite",
                json={"token": token, "password": "racepass1", "name": "Racer"},
            )

    # The failed request committed nothing; the winner's row is untouched.
    users, memberships, accepted = await _counts(token, email)
    assert users == 1
    assert memberships == 0
    assert accepted is None


async def test_reload_invite_sees_committed_truth_over_identity_map(
    auth_client,
):
    """The post-collision re-read must bypass the identity map (#149).

    In the real race the handler reads the invite *before* the winner
    commits, so the stale pre-race instance sits in the session's identity
    map; a plain SELECT would hand that instance back as-is and the loser
    would miss the winner's ``accepted_at`` — answering 409 where the
    sequential second accept answers 410. ``_reload_invite``'s
    ``populate_existing`` must overwrite the stale attributes. Removing
    ``populate_existing`` from the fix makes this test fail.
    """
    token = await _invite_token(auth_client, "reload149@test.io")

    async with AsyncSessionLocal() as s:
        invite = await s.scalar(select(OrgInvite).where(OrgInvite.token == hash_invite_token(token)))
        assert invite.accepted_at is None
        await s.commit()  # the handler's pre-race read, committed cleanly

        # The winner consumes the invite in a separate session.
        async with AsyncSessionLocal() as s2:
            row = await s2.scalar(
                select(OrgInvite).where(OrgInvite.token == hash_invite_token(token))
            )
            row.accepted_at = datetime.now(UTC)
            await s2.commit()

        # A plain SELECT is an identity-map hit: the stale pre-race instance,
        # attributes unchanged — the loser's blind spot.
        stale = await s.scalar(select(OrgInvite).where(OrgInvite.id == invite.id))
        assert stale is invite
        assert stale.accepted_at is None

        # The helper's re-read sees the winner's committed truth.
        fresh = await _reload_invite(s, invite.id)
        assert fresh is invite
        assert fresh.accepted_at is not None
