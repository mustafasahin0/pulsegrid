"""Regression tests for #154: check-then-insert races in SLA policies and
incident roles.

``create_sla_policy`` and ``assign_incident_role`` both probe for an existing
row (``SlaPolicy`` org+severity / ``IncidentRole`` incident+role) and only
then INSERT — with **no unique constraint behind either probe**. Two
concurrent creates of the same pair both pass the probe and both commit, and
the damage is silent misrouting rather than a merely cosmetic twin row:
``incidents.py``'s metrics build ``{severity: policy}`` and the last row read
wins, so ack/resolve targets become whichever duplicate happened to be read
last (PATCH/DELETE on one leaves the other governing), while the role board
grows two ``commander`` rows whose later DELETE leaves the other assignment
standing. Both writers get 201 and the documented 409 invariant is broken
with no error anywhere.

The fix (mirroring #153's savepoint pattern):

* ``uq_sla_policies_pair`` / ``uq_incident_roles_pair`` unique constraints
  (migration 0061) are the real gate;
* both INSERTs run inside a SAVEPOINT (``db.begin_nested()``), so a collision
  rolls back only the losing insert; the loser re-reads the pair and returns
  the documented 409 — an unattributable collision is re-raised to stay
  visible, never masked as a clean 409.

SQLite serializes writes (tests/conftest.py forces in-memory SQLite), so a
"two concurrent creates race" test would pass at the unfixed head and prove
nothing. These tests instead FORCE each window the way #153's and #150's do:
the winner's row is committed up front and the endpoint's probe is blinded to
miss it (wrapping ``session.scalar`` on the request's own DB session via a
``get_db`` override, keyed to the target entity so the auth/membership
lookups run for real). Every guard assertion below fails at the unfixed head
(no constraint → the twin commits as a 201 and ``pytest.raises`` never
fires); the two sequential-duplicate controls pass at both heads and pin the
409 contract the savepoint must not regress.
"""
import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import UniqueConstraint

from app.core.database import AsyncSessionLocal, get_db
from app.main import app
from app.models import (
    AuditLog,
    IncidentRole,
    Membership,
    SlaPolicy,
)

# Sentinel: this blinding position runs for real (no canned result).
_REAL = object()


def _blind_entity_scalar(session, entity, rules, monkeypatch) -> None:
    """Wrap ``session.scalar`` so selects of ``entity`` return canned values.

    ``rules`` is a list of canned results indexed by the 1-based call count
    for statements selecting the ``entity`` (``_REAL`` entries and positions
    past the end run for real). This simulates the race window: the
    endpoint's existence probe misses the row a concurrent winner has
    already committed, while the fix's post-collision re-read (a later
    call) sees the committed truth. Every other lookup — including the auth
    membership read — runs for real. Mirrors #153's
    ``_blind_entity_scalar``.
    """
    real_scalar = session.scalar
    counts = {"n": 0}

    async def blinded(statement, *args, **kwargs):
        entities = {
            d.get("entity")
            for d in getattr(statement, "column_descriptions", None) or []
        }
        if entity in entities:
            idx = counts["n"]
            counts["n"] = idx + 1
            if idx < len(rules):
                rule = rules[idx]
                if rule is not _REAL:
                    return rule
        return await real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", blinded)


@pytest_asyncio.fixture
async def race_db(client, monkeypatch):
    """Install a ``get_db`` override whose session's ``scalar`` is blinded
    for ``entity`` selects.

    Call ``install(entity, rules)`` immediately before the raced request so
    only that request (and any later one) sees the blinded session; the
    override is removed on teardown.
    """

    def install(entity, rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_entity_scalar(session, entity, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


# --- Helpers ---------------------------------------------------------------------
async def _org_id() -> int:
    """The fixture org's id.

    ``client`` recreates the schema per test and ``auth_client`` registers
    exactly one org, so this is unambiguous — but the query is ordered and
    asserted rather than assumed.
    """
    async with AsyncSessionLocal() as s:
        org_id = await s.scalar(
            select(Membership.org_id).order_by(Membership.id).limit(1)
        )
    assert org_id is not None
    return org_id


async def _owner_user_id() -> int:
    """The registered owner's user id (the org's only member)."""
    async with AsyncSessionLocal() as s:
        user_id = await s.scalar(
            select(Membership.user_id).order_by(Membership.id).limit(1)
        )
    assert user_id is not None
    return user_id


async def _create_monitor(auth_client, name: str) -> int:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": f"https://{name.lower().replace(' ', '-')}.test.io/h"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _create_incident(auth_client, monitor_id: int, title: str) -> int:
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _commit_winner_policy(org_id: int, severity: str) -> None:
    """The concurrent winner's committed policy — exactly what a competitor
    would have committed by the time our INSERT lands."""
    async with AsyncSessionLocal() as s:
        s.add(SlaPolicy(org_id=org_id, severity=severity))
        await s.commit()


async def _commit_winner_role(incident_id: int, user_id: int, role: str) -> None:
    """The concurrent winner's committed role assignment."""
    async with AsyncSessionLocal() as s:
        s.add(IncidentRole(incident_id=incident_id, user_id=user_id, role=role))
        await s.commit()


async def _policy_count(severity: str) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(SlaPolicy.id)).where(SlaPolicy.severity == severity)
        )


async def _role_count(incident_id: int, role: str) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(IncidentRole.id)).where(
                IncidentRole.incident_id == incident_id,
                IncidentRole.role == role,
            )
        )


async def _audit_count(action: str) -> int:
    async with AsyncSessionLocal() as s:
        return await s.scalar(
            select(func.count(AuditLog.id)).where(AuditLog.action == action)
        )


# ---------------------------------------------------------------------------
# the constraints themselves (fail at the unfixed head: no __table_args__)
# ---------------------------------------------------------------------------


def test_sla_policy_declares_pair_constraint() -> None:
    """The policy table carries the unique (org, severity) pair the handler's
    409 translation depends on (#154)."""
    uniques = [
        c for c in SlaPolicy.__table__.constraints if isinstance(c, UniqueConstraint)
    ]
    assert [(c.name, sorted(col.name for col in c.columns)) for c in uniques] == [
        ("uq_sla_policies_pair", ["org_id", "severity"])
    ]


def test_incident_role_declares_pair_constraint() -> None:
    """The role table carries the unique (incident, role) pair the handler's
    409 translation depends on (#154)."""
    uniques = [
        c for c in IncidentRole.__table__.constraints
        if isinstance(c, UniqueConstraint)
    ]
    assert [(c.name, sorted(col.name for col in c.columns)) for c in uniques] == [
        ("uq_incident_roles_pair", ["incident_id", "role"])
    ]


# ---------------------------------------------------------------------------
# the database backstop: duplicates fail without the handler
# ---------------------------------------------------------------------------


async def test_direct_duplicate_policy_insert_raises(auth_client) -> None:
    """The constraint is enforced at the database level, not only in the
    handler: a raw duplicate INSERT fails (the backstop every race path
    relies on, and what migration 0061 creates on a populated database)."""
    org_id = await _org_id()
    await _commit_winner_policy(org_id, "critical")

    async with AsyncSessionLocal() as s:
        s.add(SlaPolicy(org_id=org_id, severity="critical"))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_direct_duplicate_role_insert_raises(auth_client) -> None:
    """Same backstop for the role board: a raw duplicate (incident, role)
    INSERT fails even when it names a DIFFERENT user — the constraint is on
    the pair, which is what makes two live ``commander`` rows impossible."""
    monitor_id = await _create_monitor(auth_client, "direct-role-154")
    incident_id = await _create_incident(auth_client, monitor_id, "Direct Role 154")
    user_id = await _owner_user_id()
    await _commit_winner_role(incident_id, user_id, "commander")

    async with AsyncSessionLocal() as s:
        s.add(IncidentRole(incident_id=incident_id, user_id=user_id, role="commander"))
        with pytest.raises(IntegrityError):
            await s.commit()


# ---------------------------------------------------------------------------
# the duplicate-create race: probe blinded, constraint is the real gate
# ---------------------------------------------------------------------------


async def test_raced_duplicate_policy_returns_409(auth_client, race_db) -> None:
    """The loser of a concurrent duplicate-policy create returns the
    documented 409 — not a second committed row.

    Simulated winner: the ``(org, severity)`` policy row is committed before
    the request; the endpoint's existence probe is blinded to miss it, so the
    INSERT genuinely collides on ``uq_sla_policies_pair``. The fix's
    post-collision re-read runs for real and finds the winner. At the unfixed
    head there is no constraint: the twin row commits as a 201 and the
    metrics endpoint's ``{severity: policy}`` dict silently picks one.
    """
    org_id = await _org_id()
    await _commit_winner_policy(org_id, "critical")

    # Blind the endpoint's existence probe; the fix's re-read (2nd
    # SlaPolicy lookup) runs for real and finds the winner.
    race_db(SlaPolicy, [None])

    resp = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "critical"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == (
        "An SLA policy for severity 'critical' already exists"
    )

    # The loser committed nothing of its own: exactly one policy row (the
    # winner's — no twin), and no audit row for the losing create.
    assert await _policy_count("critical") == 1
    assert await _audit_count("sla_policy.create") == 0


async def test_raced_duplicate_role_returns_409(auth_client, race_db) -> None:
    """The loser of a concurrent duplicate-role create returns the documented
    409. Same simulation as the policy race, on ``IncidentRole``.

    Call order the rules index assumes: the incident load and the
    membership probe select other entities and run for real; the 1st
    ``IncidentRole`` scalar select is the handler's probe (blinded to miss
    the winner), the 2nd is the fix's re-read (real, finds the winner). At
    the unfixed head there is no constraint: the twin assignment commits 201
    and the role board shows two commanders.
    """
    monitor_id = await _create_monitor(auth_client, "race-role-154")
    incident_id = await _create_incident(auth_client, monitor_id, "Race Role 154")
    user_id = await _owner_user_id()
    await _commit_winner_role(incident_id, user_id, "commander")

    race_db(IncidentRole, [None])

    resp = await auth_client.post(
        f"/api/v1/incidents/{incident_id}/roles",
        json={"user_id": user_id, "role": "commander"},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Role 'commander' is already assigned"

    assert await _role_count(incident_id, "commander") == 1
    assert await _audit_count("incident_role.assign") == 0


# ---------------------------------------------------------------------------
# a collision the re-read cannot attribute must stay visible
# ---------------------------------------------------------------------------


async def test_unattributable_policy_collision_propagates(
    auth_client, race_db
) -> None:
    """A collision the post-collision re-read cannot attribute (the re-read
    is blinded too) is a genuine integrity failure and must stay visible —
    not be swallowed as a clean 409. Pins the re-raise branch so a
    blanket-409 "fix" fails it (mirrors #153's non-race test).

    At the unfixed head this test also fails — but in the other direction:
    with no constraint there is no collision at all and the twin commits as
    a 201, so ``pytest.raises`` never fires.
    """
    org_id = await _org_id()
    await _commit_winner_policy(org_id, "major")

    # Blind the probe AND the fix's re-read: the collision cannot be
    # attributed, so it must propagate.
    race_db(SlaPolicy, [None, None])

    with pytest.raises(IntegrityError):
        await auth_client.post("/api/v1/sla-policies", json={"severity": "major"})

    assert await _policy_count("major") == 1
    assert await _audit_count("sla_policy.create") == 0


async def test_unattributable_role_collision_propagates(auth_client, race_db) -> None:
    """Same re-raise branch for the role board."""
    monitor_id = await _create_monitor(auth_client, "unattr-role-154")
    incident_id = await _create_incident(auth_client, monitor_id, "Unattr Role 154")
    user_id = await _owner_user_id()
    await _commit_winner_role(incident_id, user_id, "comms")

    race_db(IncidentRole, [None, None])

    with pytest.raises(IntegrityError):
        await auth_client.post(
            f"/api/v1/incidents/{incident_id}/roles",
            json={"user_id": user_id, "role": "comms"},
        )

    assert await _role_count(incident_id, "comms") == 1
    assert await _audit_count("incident_role.assign") == 0


# ---------------------------------------------------------------------------
# controls: the sequential path the savepoint must not regress
# ---------------------------------------------------------------------------


async def test_sequential_duplicate_policy_still_409s(auth_client) -> None:
    """The plain second create still 409s from the probe, with the same
    detail the raced loser returns — the two paths stay indistinguishable to
    clients. Passes at the unfixed head too (it pins the contract, not the
    guard)."""
    first = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "minor", "ack_target_minutes": 5}
    )
    assert first.status_code == 201, first.text

    second = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "minor"}
    )

    assert second.status_code == 409, second.text
    assert second.json()["detail"] == (
        "An SLA policy for severity 'minor' already exists"
    )
    # The winner keeps its own targets: a duplicate create never rewrites
    # the stored policy (the savepoint rolled the loser back entirely).
    assert first.json()["ack_target_minutes"] == 5
    assert await _policy_count("minor") == 1
    assert await _audit_count("sla_policy.create") == 1


async def test_sequential_duplicate_role_still_409s(auth_client) -> None:
    """Same control for the role board: one 201 then one 409, one stored row,
    one audit row."""
    monitor_id = await _create_monitor(auth_client, "seq-role-154")
    incident_id = await _create_incident(auth_client, monitor_id, "Seq Role 154")
    user_id = await _owner_user_id()

    first = await auth_client.post(
        f"/api/v1/incidents/{incident_id}/roles",
        json={"user_id": user_id, "role": "scribe"},
    )
    assert first.status_code == 201, first.text

    second = await auth_client.post(
        f"/api/v1/incidents/{incident_id}/roles",
        json={"user_id": user_id, "role": "scribe"},
    )

    assert second.status_code == 409, second.text
    assert second.json()["detail"] == "Role 'scribe' is already assigned"
    assert await _role_count(incident_id, "scribe") == 1
    assert await _audit_count("incident_role.assign") == 1


async def test_distinct_pairs_still_succeed(auth_client) -> None:
    """The constraints are on the PAIR, not on the columns individually: a
    different severity in the same org and a different role on the same
    incident both still create 201 (guards against an over-broad
    constraint). Also passes at the unfixed head."""
    ok_minor = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "minor"}
    )
    ok_major = await auth_client.post(
        "/api/v1/sla-policies", json={"severity": "major"}
    )
    assert ok_minor.status_code == 201, ok_minor.text
    assert ok_major.status_code == 201, ok_major.text

    monitor_id = await _create_monitor(auth_client, "distinct-154")
    incident_id = await _create_incident(auth_client, monitor_id, "Distinct 154")
    user_id = await _owner_user_id()
    for role in ("commander", "comms"):
        resp = await auth_client.post(
            f"/api/v1/incidents/{incident_id}/roles",
            json={"user_id": user_id, "role": role},
        )
        assert resp.status_code == 201, resp.text

    assert await _policy_count("minor") == 1
    assert await _policy_count("major") == 1
    assert await _role_count(incident_id, "commander") == 1
    assert await _role_count(incident_id, "comms") == 1
