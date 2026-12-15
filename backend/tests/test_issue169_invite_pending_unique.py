"""Issue #169: concurrent invite creates duplicate pending invites for one email.

``POST /orgs/invites`` guards duplicates in application code only, and the
guard is conditional: it rejects a pending invite for the mailbox solely while
that invite is *unexpired* (re-inviting after expiry is deliberate). Between
the guard SELECT and the committing INSERT there is a check-then-act window,
and nothing at the database layer backs it — no unique index exists on
``org_invites``, so two concurrent creators both pass the guard and both
pending invites commit silently (the second one's user then holds two live
tokens for the same mailbox).

The fix adds a *partial* unique index on ``(org_id, lower(email))`` restricted
to rows that are neither accepted nor superseded — a plain unique constraint
would be a regression, because the guard deliberately allows a fresh invite
once the previous one expires, and the second INSERT would then collide with
the expired row and 500 (there is no global IntegrityError handler). A new
nullable ``superseded_at`` column marks displaced rows instead of deleting
them: ``create_invite`` marks the mailbox's expired pending invites superseded
inside the same SAVEPOINT as its INSERT, and the endpoint translates a
constraint collision on the INSERT into the same 409 the sequential guard
returns (#150's monitor-dependency pattern). Accepting a superseded token is
a 410, and superseded rows leave the pending list.

Coverage here:

* the database constraint fires on a direct duplicate INSERT (the repro —
  fails on the unfixed head with "DID NOT RAISE IntegrityError");
* the partial predicate lets history, superseded rows, and cross-org rows
  coexist with a live pending row (a plain constraint would regress);
* the conditional guard still works: an expired pending does NOT block a
  fresh invite (201, never a 500), and the displaced row is marked
  superseded, not deleted;
* mailbox matching is ``lower(email)``: a case-variant duplicate of a live
  pending gets the same 409 (#88 canonicalization);
* the race itself, at the endpoint: a blinded guard SELECT lets a concurrent
  winner commit first; the index rejects the loser's INSERT and the
  SAVEPOINT-fallback re-read returns the same 409 — winner intact, no audit
  row for the loser, session usable afterwards;
* an unattributable collision stays visible (bare re-raise, #150's pattern);
* accepting a superseded token is a 410.
"""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, get_db
from app.core.security import hash_invite_token
from app.main import app
from app.models import AuditLog, Organization, OrgInvite

# --- seeding helpers ---------------------------------------------------------


async def _seed_org(slug: str = "invite-dup-org") -> int:
    """Create a fresh org and return its id."""
    async with AsyncSessionLocal() as db:
        org = Organization(
            name="Invite Dup Org", slug=slug, plan="free", max_monitors=3
        )
        db.add(org)
        await db.flush()
        org_id = org.id
        await db.commit()
        return org_id


async def _seed_invite(
    org_id: int,
    email: str,
    token: str,
    *,
    expires_in_days: float = 1,
    superseded: bool = False,
    accepted: bool = False,
) -> int:
    """Insert one invite row and return its id.

    ``token`` is the **plaintext** the invitee would hold; the row stores its
    digest, exactly as ``POST /orgs/invites`` has since #403 — so a test can
    keep using a readable literal and still present it through the API.

    ``superseded_at`` is only passed once the model carries the column
    (post-fix), so the reproduction test runs on the unfixed head too and
    fails there for the right reason.
    """
    kwargs: dict = {
        "org_id": org_id,
        "email": email,
        "role": "member",
        "token": hash_invite_token(token),
        "expires_at": datetime.now(UTC) + timedelta(days=expires_in_days),
    }
    if superseded:
        kwargs["superseded_at"] = datetime.now(UTC)
    if accepted:
        kwargs["accepted_at"] = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        invite = OrgInvite(**kwargs)
        db.add(invite)
        await db.flush()
        invite_id = invite.id
        await db.commit()
        return invite_id


async def _org_id(client) -> int:
    """The id of the authenticated client's org."""
    resp = await client.get("/api/v1/orgs/current")
    assert resp.status_code == 200
    return resp.json()["id"]


async def _mailbox_rows(org_id: int, email: str) -> list[dict]:
    """Every invite row for one (org, mailbox), case-insensitively.

    Returned as plain dicts so assertions never touch detached ORM state.
    ``token_hash`` is the stored digest, not a token (#403): the column has
    never held one since invite tokens started being hashed at rest, so there
    is no plaintext here to assert on — callers compare against
    ``hash_invite_token(<the literal they seeded>)``.
    """
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(OrgInvite).where(
                    OrgInvite.org_id == org_id,
                    func.lower(OrgInvite.email) == email.lower(),
                )
            )
        ).all()
        return [
            {
                "id": row.id,
                "email": row.email,
                "token_hash": row.token,
                "accepted": row.accepted_at is not None,
                "superseded": row.superseded_at is not None,
            }
            for row in rows
        ]


def _pending(rows: list[dict]) -> list[dict]:
    """Rows that still occupy the mailbox's index slot."""
    return [row for row in rows if not row["accepted"] and not row["superseded"]]


# --- race machinery (#149's pattern, adapted to ``session.scalars``) ---------

#: Sentinel: this lookup position runs for real (no blinding).
_REAL = object()

#: Canned "no rows" result for blinded ``session.scalars`` calls (the fix
#: consumes both the guard and the re-read via ``(...).all()``).
_EMPTY = SimpleNamespace(all=lambda: [], first=lambda: None)


def _blind_scalars(session, rules, monkeypatch) -> None:
    """Wrap ``session.scalars`` so selected lookups return canned values.

    ``rules`` maps a model entity to a per-entity list of canned results,
    indexed by the 1-based call count for statements selecting that entity
    (``_REAL`` entries and positions past the end run for real). This
    simulates the race window: the handler's guard misses a row a concurrent
    winner has already committed, while the fix's post-collision re-read
    (a later call) sees the committed truth.
    """
    real_scalars = session.scalars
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
        return await real_scalars(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalars", blinded)


@pytest_asyncio.fixture
async def race_db(client, monkeypatch):
    """Install a ``get_db`` override whose session's ``scalars`` is blinded.

    Call ``install(rules)`` immediately before the raced request so only
    that request (and any later one) sees the blinded session; the override
    is removed on teardown.
    """

    def install(rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_scalars(session, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


# --- Reproduction: the database does not reject duplicate pending invites ----


async def test_duplicate_pending_invite_is_rejected_at_db_level(client):
    """#169 core repro: two pending invites for one (org, mailbox) must not
    both be storable — the app-level guard is check-then-act, so only a
    database constraint makes the race safe.

    On the unfixed head the second INSERT commits silently (no unique index
    exists on ``org_invites``); after the fix the partial unique index
    ``uq_org_invite_pending`` fires.
    """
    org_id = await _seed_org("repro-org")
    await _seed_invite(org_id, "dup@test.io", "repro-token-1")

    async with AsyncSessionLocal() as db:
        db.add(
            OrgInvite(
                org_id=org_id,
                email="dup@test.io",
                role="member",
                token=hash_invite_token("repro-token-2"),
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()


# --- The predicate is partial: history, superseded, cross-org coexist --------


async def test_partial_index_allows_history_superseded_and_cross_org_rows(client):
    """A *plain* unique constraint on ``(org_id, email)`` would be a
    regression: accepted rows (history), rows displaced by a newer invite,
    and the same mailbox in a *different* org must all coexist with a live
    pending row. Only unaccepted+unsuperseded rows hold the mailbox's slot.
    """
    org_a = await _seed_org("hist-org-a")
    org_b = await _seed_org("hist-org-b")
    await _seed_invite(org_a, "coexist@test.io", "hist-live")
    await _seed_invite(org_a, "coexist@test.io", "hist-superseded", superseded=True)
    await _seed_invite(org_a, "coexist@test.io", "hist-accepted-1", accepted=True)
    await _seed_invite(org_a, "coexist@test.io", "hist-accepted-2", accepted=True)
    await _seed_invite(org_b, "coexist@test.io", "hist-other-org")

    rows_a = await _mailbox_rows(org_a, "coexist@test.io")
    assert len(rows_a) == 4
    assert len(_pending(rows_a)) == 1
    assert _pending(rows_a)[0]["token_hash"] == hash_invite_token("hist-live")

    rows_b = await _mailbox_rows(org_b, "coexist@test.io")
    assert len(rows_b) == 1
    assert rows_b[0]["token_hash"] == hash_invite_token("hist-other-org")


# --- The conditional guard still works (expired does not block re-invite) ----


async def test_expired_pending_does_not_block_reinvite(auth_client):
    """Re-inviting after expiry is deliberate, so an expired pending invite
    must NOT block a fresh one. A plain constraint would make the second
    INSERT collide with the expired row and 500 (no global IntegrityError
    handler); the fix's transition UPDATE inside the SAVEPOINT vacates the
    slot first — marking the displaced row superseded, never deleting it.
    """
    org_id = await _org_id(auth_client)
    first = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "reinvite@test.io", "role": "member"},
    )
    assert first.status_code == 201
    token_one = first.json()["token"]

    async with AsyncSessionLocal() as db:
        await db.execute(
            update(OrgInvite)
            # #403: the row is keyed by the digest of the token this response
            # handed back, not by the token itself.
            .where(OrgInvite.token == hash_invite_token(token_one))
            .values(expires_at=datetime.now(UTC) - timedelta(hours=1))
        )
        await db.commit()

    second = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "reinvite@test.io", "role": "member"},
    )
    assert second.status_code == 201  # not 500, not 409
    token_two = second.json()["token"]
    assert token_two != token_one

    rows = await _mailbox_rows(org_id, "reinvite@test.io")
    assert len(rows) == 2  # the displaced row survives; nothing is deleted
    by_token = {row["token_hash"]: row for row in rows}
    assert by_token[hash_invite_token(token_one)]["superseded"] is True
    assert by_token[hash_invite_token(token_two)]["superseded"] is False
    assert len(_pending(rows)) == 1

    members = await auth_client.get("/api/v1/orgs/members")
    assert members.status_code == 200
    assert len(members.json()["pending_invites"]) == 1


async def test_live_pending_still_conflicts_sequentially(auth_client):
    """The ordinary sequential duplicate (the pre-existing guard's case)
    still returns the same 409 — the fix must not change it."""
    org_id = await _org_id(auth_client)
    first = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "sequ@test.io", "role": "member"},
    )
    assert first.status_code == 201
    second = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "sequ@test.io", "role": "member"},
    )
    assert second.status_code == 409
    assert second.json()["detail"] == "A pending invite for this email already exists"
    assert len(await _mailbox_rows(org_id, "sequ@test.io")) == 1


async def test_case_variant_of_live_pending_gets_409(auth_client):
    """The guard matches ``lower(email)`` (#88 canonicalization), exactly
    like the index expression: a case-variant duplicate of a live pending
    invite for a legacy mixed-case row is still a duplicate."""
    org_id = await _org_id(auth_client)
    await _seed_invite(org_id, "Mixed@Case.Test.io", "case-token-1")

    resp = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "mixed@case.test.io", "role": "member"},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "A pending invite for this email already exists"

    rows = await _mailbox_rows(org_id, "mixed@case.test.io")
    assert len(rows) == 1
    assert rows[0]["email"] == "Mixed@Case.Test.io"  # untouched


# --- The race itself: index rejects, SAVEPOINT-fallback returns the 409 ------


async def test_concurrent_creator_collision_returns_409(auth_client, race_db):
    """#169's race at the endpoint: the guard's SELECT misses a winner that
    commits between the check and the INSERT (blinded here, per #149's
    pattern); the partial unique index then rejects the loser's INSERT and
    the fallback re-read returns the same 409 the sequential guard would.
    The SAVEPOINT rolled back, so the winner survives untouched, no audit
    row is written for the failed creation, and the session stays usable.
    """
    org_id = await _org_id(auth_client)
    await _seed_invite(org_id, "race@test.io", "race-winner-token")

    # Guard sees nothing (winner not yet visible to this request); the
    # post-collision re-read runs for real and finds the committed winner.
    race_db({OrgInvite: [_EMPTY, _REAL]})
    resp = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "race@test.io", "role": "member"},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "A pending invite for this email already exists"

    rows = await _mailbox_rows(org_id, "race@test.io")
    assert len(rows) == 1  # the loser's row was rolled back
    assert rows[0]["token_hash"] == hash_invite_token(
        "race-winner-token"
    )  # the winner survived
    assert rows[0]["accepted"] is False
    assert rows[0]["superseded"] is False

    async with AsyncSessionLocal() as db:
        audit_count = await db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.org_id == org_id, AuditLog.action == "invite.create")
        )
    assert audit_count == 0  # the failed creation wrote no audit row

    # The sequential guard still fires afterwards (fresh, unblinded session):
    # the savepoint rollback left no half-state behind.
    app.dependency_overrides.pop(get_db, None)
    resp = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "race@test.io", "role": "member"},
    )
    assert resp.status_code == 409


async def test_unattributable_collision_is_not_masked(auth_client, race_db):
    """A constraint collision the re-read cannot attribute (here: guard and
    re-read both blinded to empty, as an unrelated uniqueness race would
    behave) must stay visible — the bare ``raise`` re-raises the
    IntegrityError instead of masking it as a spurious 409 (#150's pattern).
    """
    org_id = await _org_id(auth_client)
    await _seed_invite(org_id, "mask@test.io", "mask-winner-token")

    race_db({OrgInvite: [_EMPTY, _EMPTY]})
    with pytest.raises(IntegrityError):
        await auth_client.post(
            "/api/v1/orgs/invites",
            json={"email": "mask@test.io", "role": "member"},
        )

    rows = await _mailbox_rows(org_id, "mask@test.io")
    assert len(rows) == 1
    assert rows[0]["token_hash"] == hash_invite_token("mask-winner-token")


# --- Superseded tokens cannot mint memberships -------------------------------


async def test_accept_superseded_token_returns_410(client):
    """A token displaced by a newer invite (or expired-then-re-invited) must
    not mint a membership: accepting it is a 410, checked before expiry."""
    org_id = await _seed_org("superseded-org")
    await _seed_invite(org_id, "gone@test.io", "superseded-token-1", superseded=True)

    resp = await client.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": "superseded-token-1",
            "password": "racepass1",
            "name": "Gone User",
        },
    )
    assert resp.status_code == 410
    assert resp.json()["detail"] == "Invite has been superseded by a newer invite"
