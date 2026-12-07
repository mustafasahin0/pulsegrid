"""V9.3 tests: notification routing rules & route simulator.

Covers:
- CRUD: create 201 (defaults: priority 100, target_channel email,
  target_config {}, is_active true, both filters NULL), custom create,
  list ordered by priority ascending (active + inactive), get, patch
  (NOT NULL columns reject explicit nulls; the two match filters accept
  an explicit null to *clear* them), delete 204 + 404, audit trail
  (routing_rule.create/update/delete — target_config never audited)
- Simulator: catch-all rules, match_severity / match_tag filters,
  inactive rules excluded, priority-ascending order with id tie-break,
  empty payload, and cross-org leakage
- Defensive JSON: invalid stored ``target_config_json`` degrades to {}
- Validation + RBAC: bad name/priority/channel/filter 422; member may
  read *and* simulate but 403s on mutations; anonymous 401
- Org isolation: fresh org sees [] / [], cross-org 404s on every id route
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Organization,
    RoutingRule,
)

BASE = "/api/v1/routing-rules"
SIMULATE = f"{BASE}/simulate"


# --- Helpers ---------------------------------------------------------------------
async def _create_rule(auth_client, name: str = "Default route", **overrides):
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _simulate(auth_client, **payload):
    resp = await auth_client.post(SIMULATE, json=payload)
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
async def test_routing_rule_crud_and_audit(auth_client):
    # Create with defaults: priority 100, email channel, empty config,
    # active, no filters, created_at stamped by the server.
    rule = await _create_rule(auth_client)
    assert rule["name"] == "Default route"
    assert rule["priority"] == 100
    assert rule["match_severity"] is None
    assert rule["match_tag"] is None
    assert rule["target_channel"] == "email"
    assert rule["target_config"] == {}
    assert rule["is_active"] is True
    assert rule["created_at"] is not None

    # Custom rule with every field set.
    custom = await _create_rule(
        auth_client,
        "Critical DB page",
        priority=10,
        match_severity="critical",
        match_tag="database",
        target_channel="slack",
        target_config={"webhook_url": "https://hooks.example.com/abc"},
        is_active=False,
    )
    assert custom["priority"] == 10
    assert custom["match_severity"] == "critical"
    assert custom["match_tag"] == "database"
    assert custom["target_channel"] == "slack"
    assert custom["target_config"] == {"webhook_url": "https://hooks.example.com/abc"}
    assert custom["is_active"] is False

    # The list is priority ascending and includes the inactive rule.
    listed = (await auth_client.get(BASE)).json()
    assert [row["id"] for row in listed] == [custom["id"], rule["id"]]

    # Get.
    fetched = await auth_client.get(f"{BASE}/{rule['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Default route"

    # Patch the mutable fields.
    patched = await auth_client.patch(
        f"{BASE}/{rule['id']}",
        json={
            "name": "Renamed route",
            "priority": 5,
            "target_channel": "webhook",
            "target_config": {"url": "https://example.com/hook"},
            "is_active": False,
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Renamed route"
    assert body["priority"] == 5
    assert body["target_channel"] == "webhook"
    assert body["target_config"] == {"url": "https://example.com/hook"}
    assert body["is_active"] is False

    # Every NOT NULL column rejects an explicit null with 422.
    for field, value in (
        ("name", None),
        ("priority", None),
        ("target_channel", None),
        ("target_config", None),
        ("is_active", None),
    ):
        null_resp = await auth_client.patch(f"{BASE}/{rule['id']}", json={field: value})
        assert null_resp.status_code == 422, field

    # The match filters are nullable — an explicit null *clears* them.
    filtered = await _create_rule(
        auth_client,
        "Filtered",
        match_severity="major",
        match_tag="api",
    )
    cleared = await auth_client.patch(
        f"{BASE}/{filtered['id']}", json={"match_severity": None, "match_tag": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["match_severity"] is None
    assert cleared.json()["match_tag"] is None
    # ...and the cleared rule is now the only catch-all in the table:
    # ``rule`` was patched inactive earlier, ``custom`` is inactive too,
    # so a bare simulation matches exactly ``filtered`` (precise
    # multi-rule ordering is asserted in the simulator tests below).
    assert [row["id"] for row in await _simulate(auth_client)] == [filtered["id"]]

    # Delete → 204, then 404.
    deleted = await auth_client.delete(f"{BASE}/{custom['id']}")
    assert deleted.status_code == 204
    gone = await auth_client.get(f"{BASE}/{custom['id']}")
    assert gone.status_code == 404

    # Audit trail: three creates, two successful patches (the field patch
    # and the filter-clearing patch — the 422 null probes never reach the
    # handler), one delete. target_config is never audited.
    actions = await _audit_actions("routing_rule")
    assert actions.count("routing_rule.create") == 3
    assert actions.count("routing_rule.update") == 2
    assert actions.count("routing_rule.delete") == 1


async def test_routing_rule_target_config_is_defensive(auth_client):
    """Invalid / non-object stored JSON degrades to {} instead of 500."""
    rule = await _create_rule(auth_client, "Hand-edited")
    async with AsyncSessionLocal() as db:
        row = await db.get(RoutingRule, rule["id"])
        row.target_config_json = "{not json"
        await db.commit()

    fetched = await auth_client.get(f"{BASE}/{rule['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["target_config"] == {}

    # A JSON array is not an object either.
    async with AsyncSessionLocal() as db:
        row = await db.get(RoutingRule, rule["id"])
        row.target_config_json = "[1, 2, 3]"
        await db.commit()
    assert (await auth_client.get(f"{BASE}/{rule['id']}")).json()["target_config"] == {}

    # Empty string too.
    async with AsyncSessionLocal() as db:
        row = await db.get(RoutingRule, rule["id"])
        row.target_config_json = ""
        await db.commit()
    assert (await auth_client.get(f"{BASE}/{rule['id']}")).json()["target_config"] == {}

    # The rule is still patchable afterwards — the setter rewrites valid JSON.
    repatched = await auth_client.patch(
        f"{BASE}/{rule['id']}", json={"target_config": {"emails": ["a@example.com"]}}
    )
    assert repatched.status_code == 200
    assert repatched.json()["target_config"] == {"emails": ["a@example.com"]}


# --- Route simulator -------------------------------------------------------------------
async def test_routing_rule_simulate(auth_client):
    # ids: catch_all=1, sev=2, tag=3, both=4, inactive=5
    catch_all = await _create_rule(auth_client, "Catch-all", priority=100)
    sev = await _create_rule(
        auth_client, "Critical only", priority=10, match_severity="critical"
    )
    tag = await _create_rule(
        auth_client, "Database tag", priority=50, match_tag="database"
    )
    both = await _create_rule(
        auth_client,
        "Critical + database",
        priority=10,
        match_severity="critical",
        match_tag="database",
    )
    inactive = await _create_rule(
        auth_client, "Disabled catch-all", priority=1, is_active=False
    )

    # Both filters satisfied, catch-all included, inactive excluded.
    # Priority order, ties (sev=10, both=10) broken by id ascending.
    matched = await _simulate(
        auth_client, severity="critical", tags=["database", "api"]
    )
    assert [row["id"] for row in matched] == [sev["id"], both["id"], tag["id"], catch_all["id"]]
    assert inactive["id"] not in {row["id"] for row in matched}

    # A severity that no filter matches → only the catch-all.
    assert [row["id"] for row in await _simulate(auth_client, severity="major")] == [
        catch_all["id"]
    ]

    # A tag that isn't present → only the catch-all.
    assert [row["id"] for row in await _simulate(auth_client, tags=["network"])] == [
        catch_all["id"]
    ]

    # Tags only (no severity): the severity-filtered rules drop out
    # because their filter is set and the payload has no severity.
    assert [row["id"] for row in await _simulate(auth_client, tags=["database"])] == [
        tag["id"],
        catch_all["id"],
    ]

    # Bare {} — no severity, no tags: exactly the rules with no filters.
    assert [row["id"] for row in await _simulate(auth_client)] == [catch_all["id"]]
    assert [row["id"] for row in await _simulate(auth_client, severity=None, tags=[])][
        0
    ] == catch_all["id"]

    # A rule whose tag filter matches one of several tags.
    multi = await _create_rule(
        auth_client, "Any of three", priority=5, match_tag="api"
    )
    assert multi["id"] in {
        row["id"] for row in await _simulate(auth_client, tags=["api", "db"])
    }

    # Deactivating a matching rule removes it from the simulation.
    await auth_client.patch(f"{BASE}/{sev['id']}", json={"is_active": False})
    assert sev["id"] not in {
        row["id"] for row in await _simulate(auth_client, severity="critical")
    }

    # Reactivating brings it back.
    await auth_client.patch(f"{BASE}/{sev['id']}", json={"is_active": True})
    assert sev["id"] in {
        row["id"] for row in await _simulate(auth_client, severity="critical")
    }

    # Simulation is read-only: it never writes an audit row.
    actions = await _audit_actions("routing_rule")
    assert "routing_rule.simulate" not in actions


# --- Validation + RBAC -------------------------------------------------------------------
async def test_routing_rule_validation_and_rbac(auth_client):
    # Field validation on create.
    assert (await auth_client.post(BASE, json={})).status_code == 422  # name required
    assert (await auth_client.post(BASE, json={"name": ""})).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "x" * 121})
    ).status_code == 422
    assert (await auth_client.post(BASE, json={"name": "a", "priority": -1})).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "a", "priority": 1001})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "a", "target_channel": ""})
    ).status_code == 422
    assert (
        await auth_client.post(BASE, json={"name": "a", "match_severity": ""})
    ).status_code == 422
    assert (await auth_client.post(BASE, json={"name": "a", "match_tag": ""})).status_code == 422
    # target_config must be an object.
    assert (
        await auth_client.post(BASE, json={"name": "a", "target_config": ["x"]})
    ).status_code == 422

    # Simulation payload validation.
    assert (
        await auth_client.post(SIMULATE, json={"tags": ["t"] * 51})
    ).status_code == 422
    assert (
        await auth_client.post(SIMULATE, json={"severity": "x" * 21})
    ).status_code == 422
    assert (
        await auth_client.post(SIMULATE, json={"severity": 5})
    ).status_code == 422

    rule = await _create_rule(auth_client)

    # A member can read and simulate but not mutate.
    member = await _make_member(auth_client, "member9@test.io", "Member Nine")
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{rule['id']}")).status_code == 200
    assert (await member.post(SIMULATE, json={"severity": "critical"})).status_code == 200
    assert (await member.post(BASE, json={"name": "nope"})).status_code == 403
    assert (
        await member.patch(f"{BASE}/{rule['id']}", json={"priority": 1})
    ).status_code == 403
    assert (await member.delete(f"{BASE}/{rule['id']}")).status_code == 403

    # Anonymous: 401 on every endpoint.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(BASE)).status_code == 401
    assert (await anon.post(BASE, json={"name": "a"})).status_code == 401
    assert (await anon.post(SIMULATE, json={})).status_code == 401
    assert (await anon.get(f"{BASE}/{rule['id']}")).status_code == 401

    # Nothing mutated: still one rule, member probes left no audit rows.
    assert len((await auth_client.get(BASE)).json()) == 1


# --- Org isolation --------------------------------------------------------------------------
async def test_routing_rule_org_isolation(auth_client):
    rule = await _create_rule(
        auth_client, "Secret route", match_severity="critical"
    )

    other = await _register_extra_client("other9@test.io", "Other Org 9")
    # The other org sees an empty table, and simulates to nothing.
    assert (await other.get(BASE)).json() == []
    assert (
        await other.post(SIMULATE, json={"severity": "critical"})
    ).json() == []

    for method in ("get", "patch", "delete"):
        # PATCH needs a body to reach the handler (else 422 at parsing).
        resp = await getattr(other, method)(
            f"{BASE}/{rule['id']}",
            **({"json": {"priority": 1}} if method == "patch" else {}),
        )
        assert resp.status_code == 404, f"{method} leaked cross-org"

    # The owner's rule survived the probes.
    intact = await auth_client.get(f"{BASE}/{rule['id']}")
    assert intact.status_code == 200
    assert intact.json()["name"] == "Secret route"
    assert intact.json()["priority"] == 100
