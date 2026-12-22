"""V10.2 tests: config-as-code — JSON export, import & snapshots.

Covers:
- Export: full-field round-trip (exact portable shape, headers parsed to
  a dict, SLOs referencing monitors by name), runtime/org-local fields
  excluded, empty org → empty document, version stamp
- Dry-run import: per-item create/update/unchanged preview (monitors by
  name, SLOs by monitor+SLO name), nothing written (no monitors, no
  SLOs, no snapshot), dry_run defaults to true
- Apply import: creates land with every configured field, SLOs attach
  by name, snapshot row recorded (name/format/counts/author/re-importable
  payload), idempotent re-apply (all unchanged, no duplicate rows,
  still snapshotted), changed payload updates in place, export reflects
  the applied config, audit trail (config.import / config_snapshot)
- Snapshot listing: newest first, payload round-trips
- Quota: plan monitor limit enforced per item (error, not fatal) — in
  both dry run and apply; snapshot counts record the payload size
- Validation + RBAC: bad payloads 422 (name/url/interval/regions/type/
  tcp target/tags/SLO target); member 403 on import (even dry run) but
  200 on reads, anonymous 401 everywhere
- Org isolation: fresh org exports empty + sees no snapshots; same-name
  monitor creates locally; SLO referencing another org's monitor name
  errors — resolution never crosses orgs
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Organization,
)

BASE = "/api/v1/config"


# --- Helpers ---------------------------------------------------------------------
async def _raise_monitor_limit(auth_client, n: int = 10) -> None:
    """Free plan caps at 3 monitors — tests need more headroom.

    Direct DB write (#61): plan/quota are no longer tenant-writable via
    PATCH /orgs/current, so tests raise the limit the way billing would.
    """
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.plan = "pro"
        org.max_monitors = n
        await db.commit()


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_slo(auth_client, monitor_id: int, name: str, **overrides) -> dict:
    payload = {"name": name, "monitor_id": monitor_id, "target_pct": 99.9}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/slos", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _export(auth_client) -> dict:
    resp = await auth_client.get(f"{BASE}/export")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _import_cfg(auth_client, payload: dict) -> dict:
    resp = await auth_client.post(f"{BASE}/import", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _snapshots(auth_client) -> list[dict]:
    resp = await auth_client.get(f"{BASE}/snapshots")
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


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


#: Every configurable field set to a non-default value — the round-trip
#: probe. ``is_active`` stays False so a re-apply diff can't be masked
#: by the create endpoint's True default.
FULL_MONITOR = {
    "name": "API",
    "url": "https://api.test.io/health",
    "method": "POST",
    "interval_seconds": 120,
    "timeout_ms": 5000,
    "expected_status": 201,
    "keyword": "ok",
    "monitor_type": "http",
    "ssl_expiry_warn_days": 30,
    "request_headers": {"X-Env": "prod"},
    "request_body": '{"ping": true}',
    "json_path_assertion": "$.status",
    "degraded_threshold_ms": 800,
    "regions": ["us-east", "eu-west"],
    "failure_threshold": 2,
    "tags": ["core", "api"],
    "is_active": False,
}


# --- Export ----------------------------------------------------------------------
async def test_export_serializes_config(auth_client):
    await _raise_monitor_limit(auth_client)
    api = await _create_monitor(
        auth_client,
        "API",
        keyword="ok",
        tags=["core", "api"],
        regions=["us-east", "eu-west"],
        degraded_threshold_ms=800,
        failure_threshold=2,
        request_headers_json='{"X-Env": "prod"}',
        request_body='{"ping": true}',
        json_path_assertion="$.status",
        ssl_expiry_warn_days=30,
    )
    await _create_monitor(auth_client, "Worker")  # plain defaults
    await _create_slo(auth_client, api["id"], "99.9 availability")

    doc = await _export(auth_client)
    assert doc["version"] == 1
    assert doc["exported_at"]
    assert [m["name"] for m in doc["monitors"]] == ["API", "Worker"]

    # Exact portable shape — every field that defines *how* the monitor checks.
    assert doc["monitors"][0] == {
        "name": "API",
        "url": "https://api.test.io/health",
        "method": "GET",
        "interval_seconds": 60,
        "timeout_ms": 10000,
        "expected_status": 200,
        "keyword": "ok",
        "monitor_type": "http",
        "dns_record_type": "A",
        "dns_expected_value": None,
        # V17: grpc/udp fields ride along in the portable shape.
        "grpc_method": None,
        "grpc_use_tls": None,
        "udp_payload": None,
        "udp_expected_response": None,
        # V18: browser steps ride along in the portable shape.
        "browser_steps": None,
        "ssl_expiry_warn_days": 30,
        "request_headers": {"X-Env": "prod"},
        "request_body": '{"ping": true}',
        "json_path_assertion": "$.status",
        "degraded_threshold_ms": 800,
        "regions": ["us-east", "eu-west"],
        "failure_threshold": 2,
        "tags": ["core", "api"],
        "is_active": True,
    }
    # No ids, no org-local references, no runtime state — the export
    # cannot travel with anything that is not portable config.
    for forbidden in (
        "id",
        "org_id",
        "group_id",
        "escalation_policy_id",
        "last_status",
        "last_latency_ms",
        "last_checked_at",
        "created_at",
    ):
        assert forbidden not in doc["monitors"][0]
        assert forbidden not in doc["monitors"][1]

    plain = doc["monitors"][1]
    assert plain["tags"] == []
    assert plain["regions"] == ["us-east"]
    assert plain["request_headers"] is None
    assert plain["keyword"] is None
    assert plain["is_active"] is True

    # SLOs reference their monitor by name (portable, not by id).
    assert doc["slos"] == [
        {
            "monitor": "API",
            "name": "99.9 availability",
            "target_pct": 99.9,
            "window_days": 30,
            "burn_rate_threshold": 2.0,
        }
    ]


async def test_export_empty_org(auth_client):
    doc = await _export(auth_client)
    assert doc["version"] == 1
    assert doc["exported_at"]
    assert doc["monitors"] == []
    assert doc["slos"] == []


# --- Dry-run import ----------------------------------------------------------------
async def test_import_dry_run_previews_without_writing(auth_client):
    await _raise_monitor_limit(auth_client)
    existing = await _create_monitor(auth_client, "API")
    await _create_slo(auth_client, existing["id"], "avail", target_pct=99.5)

    payload = {
        "name": "preview",
        "dry_run": True,
        "monitors": [
            # Existing name, changed fields → update.
            {**FULL_MONITOR, "interval_seconds": 300, "tags": ["changed"]},
            # New name → create.
            {**FULL_MONITOR, "name": "Worker", "url": "https://worker.test.io/health"},
        ],
        "slos": [
            # Existing SLO, changed target → update.
            {"monitor": "API", "name": "avail", "target_pct": 99.9},
            # References a monitor that is itself in the payload → create.
            {"monitor": "Worker", "name": "fresh", "target_pct": 99.0},
        ],
    }
    result = await _import_cfg(auth_client, payload)
    assert result["dry_run"] is True
    assert result["snapshot_id"] is None
    assert (result["monitors_created"], result["monitors_updated"]) == (1, 1)
    assert (result["slos_created"], result["slos_updated"]) == (1, 1)
    assert [(i["kind"], i["name"], i["action"]) for i in result["items"]] == [
        ("monitor", "API", "update"),
        ("monitor", "Worker", "create"),
        ("slo", "avail", "update"),
        ("slo", "fresh", "create"),
    ]

    # Nothing was written: monitors, SLOs and snapshots all unchanged.
    monitors = (await auth_client.get("/api/v1/monitors")).json()
    assert [m["name"] for m in monitors] == ["API"]
    assert monitors[0]["interval_seconds"] == 60
    assert monitors[0]["tags"] == []
    slos = (await auth_client.get("/api/v1/slos")).json()
    assert [(s["name"], s["target_pct"]) for s in slos] == [("avail", 99.5)]
    assert await _snapshots(auth_client) == []

    # dry_run is the default — omitting it previews too.
    implicit = await _import_cfg(auth_client, {"name": "again", "monitors": []})
    assert implicit["dry_run"] is True
    assert implicit["snapshot_id"] is None


# --- Apply import ------------------------------------------------------------------
async def test_import_apply_creates_updates_and_snapshots(auth_client):
    await _raise_monitor_limit(auth_client)
    payload = {
        "name": "initial apply",
        "dry_run": False,
        "monitors": [FULL_MONITOR],
        "slos": [{"monitor": "API", "name": "avail", "target_pct": 99.9}],
    }
    result = await _import_cfg(auth_client, payload)
    assert result["dry_run"] is False
    assert result["snapshot_id"] is not None
    assert (result["monitors_created"], result["monitors_updated"]) == (1, 0)
    assert (result["slos_created"], result["slos_updated"]) == (1, 0)
    assert [i["action"] for i in result["items"]] == ["create", "create"]

    # The monitor landed with every configured field...
    monitors = (await auth_client.get("/api/v1/monitors")).json()
    assert len(monitors) == 1
    m = monitors[0]
    assert m["name"] == "API"
    assert m["method"] == "POST"
    assert m["interval_seconds"] == 120
    assert m["timeout_ms"] == 5000
    assert m["expected_status"] == 201
    assert m["keyword"] == "ok"
    assert m["ssl_expiry_warn_days"] == 30
    assert json.loads(m["request_headers_json"]) == {"X-Env": "prod"}
    assert m["request_body"] == '{"ping": true}'
    assert m["json_path_assertion"] == "$.status"
    assert m["degraded_threshold_ms"] == 800
    assert m["regions"] == ["us-east", "eu-west"]
    assert m["failure_threshold"] == 2
    assert m["tags"] == ["core", "api"]
    assert m["is_active"] is False
    # ...and the SLO attached to it by name.
    slos = (await auth_client.get("/api/v1/slos")).json()
    assert [(s["name"], s["monitor_name"], s["target_pct"]) for s in slos] == [
        ("avail", "API", 99.9)
    ]

    # Snapshot recorded: name, format, counts, author, re-importable payload.
    snaps = await _snapshots(auth_client)
    assert len(snaps) == 1
    snap = snaps[0]
    assert snap["name"] == "initial apply"
    assert snap["format"] == "json"
    assert snap["monitors_count"] == 1
    assert snap["slos_count"] == 1
    assert snap["created_by_id"] is not None
    assert snap["created_at"]
    stored = json.loads(snap["payload_json"])
    assert stored["version"] == 1
    assert stored["monitors"][0]["name"] == "API"
    assert stored["monitors"][0]["request_headers"] == {"X-Env": "prod"}
    assert stored["slos"][0]["monitor"] == "API"

    # Re-apply the identical payload: idempotent — everything unchanged,
    # no duplicate rows, but the apply is still snapshotted (history).
    again = await _import_cfg(auth_client, payload)
    assert again["monitors_created"] == 0 and again["monitors_updated"] == 0
    assert again["slos_created"] == 0 and again["slos_updated"] == 0
    assert {i["action"] for i in again["items"]} == {"unchanged"}
    assert len((await auth_client.get("/api/v1/monitors")).json()) == 1
    assert len((await auth_client.get("/api/v1/slos")).json()) == 1
    assert len(await _snapshots(auth_client)) == 2

    # Changed payload updates in place (interval + SLO target).
    changed = await _import_cfg(
        auth_client,
        {
            "name": "tweak",
            "dry_run": False,
            "monitors": [{**FULL_MONITOR, "interval_seconds": 300}],
            "slos": [{"monitor": "API", "name": "avail", "target_pct": 99.5}],
        },
    )
    assert (changed["monitors_created"], changed["monitors_updated"]) == (0, 1)
    assert (changed["slos_created"], changed["slos_updated"]) == (0, 1)
    m = (await auth_client.get("/api/v1/monitors")).json()[0]
    assert m["interval_seconds"] == 300
    s = (await auth_client.get("/api/v1/slos")).json()[0]
    assert s["target_pct"] == 99.5

    # Round trip: the export now reflects the applied config.
    doc = await _export(auth_client)
    assert doc["monitors"][0]["interval_seconds"] == 300
    assert doc["slos"][0]["target_pct"] == 99.5

    # Audit trail: one config.import per applied import (dry runs write none).
    assert await _audit_actions("config_snapshot") == ["config.import"] * 3


# --- Snapshot history ----------------------------------------------------------------
async def test_snapshot_history_newest_first(auth_client):
    for i in range(3):
        result = await _import_cfg(
            auth_client,
            {"name": f"apply {i}", "dry_run": False, "monitors": [], "slos": []},
        )
        assert result["snapshot_id"] is not None
        assert result["items"] == []
    snaps = await _snapshots(auth_client)
    # Same-second applies fall back to the id tie-break.
    assert [s["name"] for s in snaps] == ["apply 2", "apply 1", "apply 0"]
    assert all(s["format"] == "json" for s in snaps)
    assert all(s["monitors_count"] == 0 and s["slos_count"] == 0 for s in snaps)
    assert all(json.loads(s["payload_json"])["version"] == 1 for s in snaps)


# --- Quota ---------------------------------------------------------------------------
async def test_import_respects_monitor_quota(auth_client):
    # No limit bump here on purpose — the free plan caps at 3 monitors.
    doc_payload = {
        "name": "overflow",
        "monitors": [
            {**FULL_MONITOR, "name": f"M{i}", "url": f"https://m{i}.test.io/health"}
            for i in range(5)
        ],
        "slos": [],
    }
    # Dry run on the empty org: first 3 would create, the rest hit the limit.
    dry = await _import_cfg(auth_client, {**doc_payload, "dry_run": True})
    assert [i["action"] for i in dry["items"]] == [
        "create",
        "create",
        "create",
        "error",
        "error",
    ]
    assert dry["monitors_created"] == 3
    assert dry["items"][3]["detail"] == "Plan monitor limit reached (max 3)"
    assert (await auth_client.get("/api/v1/monitors")).json() == []

    # The apply behaves the same — errors are skipped, not fatal, and the
    # snapshot still records the full payload size.
    result = await _import_cfg(auth_client, {**doc_payload, "dry_run": False})
    assert [i["action"] for i in result["items"]] == [
        "create",
        "create",
        "create",
        "error",
        "error",
    ]
    assert result["monitors_created"] == 3
    assert len((await auth_client.get("/api/v1/monitors")).json()) == 3
    snaps = await _snapshots(auth_client)
    assert len(snaps) == 1
    assert snaps[0]["monitors_count"] == 5


# --- Validation + RBAC -----------------------------------------------------------------
async def test_import_validation(auth_client):
    # name required (and non-blank).
    assert (await auth_client.post(f"{BASE}/import", json={})).status_code == 422
    assert (await auth_client.post(f"{BASE}/import", json={"name": ""})).status_code == 422

    def monitor_payload(**overrides):
        return {
            "name": "x",
            "monitors": [{"name": "A", "url": "https://a.test.io/health", **overrides}],
        }

    # Monitor bounds mirror the regular monitor API.
    assert (await auth_client.post(f"{BASE}/import", json=monitor_payload(url="short"))).status_code == 422
    assert (await auth_client.post(f"{BASE}/import", json=monitor_payload(interval_seconds=5))).status_code == 422
    assert (await auth_client.post(f"{BASE}/import", json=monitor_payload(regions=["moon"]))).status_code == 422
    assert (await auth_client.post(f"{BASE}/import", json=monitor_payload(regions=[]))).status_code == 422
    assert (await auth_client.post(f"{BASE}/import", json=monitor_payload(monitor_type="ftp"))).status_code == 422
    assert (
        await auth_client.post(
            f"{BASE}/import", json=monitor_payload(monitor_type="tcp", url="https://nope")
        )
    ).status_code == 422
    assert (await auth_client.post(f"{BASE}/import", json=monitor_payload(tags=["  "]))).status_code == 422

    # SLO bounds.
    bad_slo = {"name": "x", "slos": [{"monitor": "A", "name": "n", "target_pct": 50}]}
    assert (await auth_client.post(f"{BASE}/import", json=bad_slo)).status_code == 422
    over_slo = {
        "name": "x",
        "slos": [{"monitor": "A", "name": "n", "target_pct": 100}],
    }
    assert (await auth_client.post(f"{BASE}/import", json=over_slo)).status_code == 422

    # A valid minimal payload passes — and previews by default.
    ok = await _import_cfg(
        auth_client,
        {"name": "minimal", "monitors": [{"name": "A", "url": "https://a.test.io/health"}]},
    )
    assert ok["dry_run"] is True
    assert ok["items"] == [{"kind": "monitor", "name": "A", "action": "create", "detail": None}]


async def test_config_rbac(auth_client):
    await _raise_monitor_limit(auth_client)
    await _import_cfg(
        auth_client,
        {"name": "seed", "dry_run": False, "monitors": [FULL_MONITOR], "slos": []},
    )

    member = await _make_member(auth_client, "member11@test.io", "Member Eleven")
    # Reads are open to members...
    assert (await member.get(f"{BASE}/export")).status_code == 200
    assert (await member.get(f"{BASE}/snapshots")).status_code == 200
    # ...but the import mutates: 403, even for a preview.
    assert (
        await member.post(f"{BASE}/import", json={"name": "sneaky", "dry_run": False})
    ).status_code == 403
    assert (await member.post(f"{BASE}/import", json={"name": "sneaky"})).status_code == 403

    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(f"{BASE}/export")).status_code == 401
    assert (await anon.get(f"{BASE}/snapshots")).status_code == 401
    assert (await anon.post(f"{BASE}/import", json={"name": "x"})).status_code == 401

    # Nothing was mutated by the probes.
    assert len((await auth_client.get("/api/v1/monitors")).json()) == 1
    assert len(await _snapshots(auth_client)) == 1


# --- Org isolation ----------------------------------------------------------------------
async def test_config_org_isolation(auth_client):
    await _create_monitor(auth_client, "API")
    await _create_monitor(auth_client, "Ghost")
    await _import_cfg(
        auth_client, {"name": "owner apply", "dry_run": False, "monitors": [], "slos": []}
    )

    other = await _register_extra_client("other11@test.io", "Other Org 11")
    # Fresh org: empty export, empty snapshot history.
    doc = await _export(other)
    assert doc["monitors"] == [] and doc["slos"] == []
    assert await _snapshots(other) == []

    # Monitor names are org-scoped: importing the owner's "API" name
    # creates a *local* monitor — and the payload SLO resolves against
    # it, never against the other org's row.
    result = await _import_cfg(
        other,
        {
            "name": "cross",
            "dry_run": False,
            "monitors": [FULL_MONITOR],
            "slos": [{"monitor": "API", "name": "avail", "target_pct": 99.9}],
        },
    )
    assert result["monitors_created"] == 1
    assert result["slos_created"] == 1
    other_doc = await _export(other)
    assert [m["name"] for m in other_doc["monitors"]] == ["API"]
    assert [s["monitor"] for s in other_doc["slos"]] == ["API"]

    # An SLO referencing a monitor that exists only in the *owner's* org
    # errors — resolution never crosses orgs.
    stranded = await _import_cfg(
        other,
        {
            "name": "stranded",
            "dry_run": False,
            "monitors": [],
            "slos": [{"monitor": "Ghost", "name": "nope", "target_pct": 99.9}],
        },
    )
    assert stranded["items"] == [
        {
            "kind": "slo",
            "name": "nope",
            "action": "error",
            "detail": "Monitor 'Ghost' not found",
        }
    ]

    # The owner's rows and history are untouched by all of the above.
    owner_monitors = (await auth_client.get("/api/v1/monitors")).json()
    assert [m["name"] for m in owner_monitors] == ["API", "Ghost"]
    assert [s["name"] for s in await _snapshots(auth_client)] == ["owner apply"]
