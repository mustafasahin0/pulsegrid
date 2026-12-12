"""Issue #144: config import must record monitor revisions like the monitors API.

``POST /config/import`` upserts monitors — creating new ``Monitor`` rows
and ``setattr``ing changed fields onto existing ones — and commits, but
never calls ``record_revision``. Two harms follow:

1. An imported monitor starts with an **empty** revision history: no
   version 1 exists, so ``GET /monitors/{id}/revisions`` returns ``[]``
   for a monitor that does exist, and there is no first snapshot to diff
   or restore against.
2. A re-import that changes fields updates the row with no revision
   recorded, so the change appears in no diff and cannot be restored from.

``monitor_revisions.py`` documents the contract that *every* monitor
create, effective update and restore records one row so the history stays
a truthful timeline, and it grants bulk pause/resume/tags an explicit
exemption — import is given no such exemption anywhere, yet it is a
first-class create/update path (one call can create most of an org's
monitor fleet).

The fix stages a revision for every imported create (``Initial
configuration``, version 1) and every *effective* import update
(``Changed: <fields>``), using the same helpers and change-summary
conventions as ``app.api.v1.monitors``. The writes sit inside the same
``if not body.dry_run`` guards as the rest of the apply, and are staged
after the new rows have been flushed (a created monitor has no PK until
then, and a revision must reference one) and after the #78 plan-quota
abort check, so an import that rolls back leaves no revisions behind.

Covers:
- Imported create records version 1 with the full config snapshot, keyed
  to the monitor's real PK (never NULL)
- Effective re-import records the next version with a "Changed: …" summary
  that the diff endpoint agrees with
- Versions chain across create → update → update without restarting
- An idempotent re-import records nothing (the history stays a change log,
  not an access log), including a header map that differs only in key order
- ``dry_run`` (the default) stages zero revision rows — the inverse would be
  a new defect introduced by this fix
- Imported snapshots follow the #112 credential rule: header values are
  masked on a member read and the mask stays response-only, so import adds
  no second credential store and a restore still re-applies the real value
- Only committed monitors are revised — a plan-limit ``error`` item records
  none, and no revision carries a NULL ``monitor_id`` (which is what a
  revision staged before the create-path flush would produce)
- One payload that names the same monitor more than once still records a
  *distinct* snapshot per version. ``ConfigImportRequest.monitors`` carries
  no name-uniqueness validator, so a later spec resolves against the row an
  earlier one created; every one of those revisions is deferred, and
  deferring the live ORM object instead of the snapshot captured at that
  moment collapses them all onto the payload's final state — identical
  snapshots, an empty diff, and a restore of an early version that returns
  200 while changing nothing
- Version order survives an intervening update to a *stored* monitor.
  ``record_revision`` reads ``max(version)`` with a SELECT and autoflush is
  not disabled, so that update flushes the session and hands a PK to a
  monitor an earlier spec created; PK presence is therefore not a sound
  proxy for "created by this payload", and the deferral is keyed on payload
  provenance instead. Otherwise the re-match is filed as version 1 ahead of
  the deferred "Initial configuration" and the timeline runs backwards
- Every field import can change is one a revision snapshot captures, so the
  change gate (``_monitor_values`` keys) and the diff predicate
  (``MONITOR_CONFIG_FIELDS``) cannot drift apart silently
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.api.v1.config_as_code import _monitor_values
from app.api.v1.monitor_revisions import MONITOR_CONFIG_FIELDS
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Monitor, MonitorRevision, Organization
from app.schemas import ConfigMonitorImport

CONFIG_IMPORT = "/api/v1/config/import"
BASE = "/api/v1/monitors"
#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

IMPORTED_SECRET = "sk-live-IMPORTED144"
IMPORT_HEADERS = {"X-API-Key": IMPORTED_SECRET, "Accept": "application/json"}
#: The same key set masked — a member may still see which headers a
#: monitor sends, never any of their values.
EXPECTED_MASKED = {"X-API-Key": MASK, "Accept": MASK}


# --- Helpers ---------------------------------------------------------------------
def _spec(name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    return payload


async def _import(auth_client, monitors: list[dict], *, dry_run: bool = False) -> dict:
    resp = await auth_client.post(
        CONFIG_IMPORT,
        json={"name": "import", "dry_run": dry_run, "monitors": monitors, "slos": []},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _list_revisions(auth_client, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(f"{BASE}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _monitor_id(auth_client, name: str) -> int:
    """The id of *name* — the import result carries item names, not ids."""
    resp = await auth_client.get(f"{BASE}")
    assert resp.status_code == 200, resp.text
    for row in resp.json():
        if row["name"] == name:
            return row["id"]
    raise AssertionError(f"monitor {name!r} was not created")


async def _me_id(auth_client) -> int:
    resp = await auth_client.get("/api/v1/auth/me")
    assert resp.status_code == 200, resp.text
    return resp.json()["user"]["id"]


async def _count(model) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model))


async def _revision_count() -> int:
    """Committed revision rows — stronger evidence than an empty API list."""
    return await _count(MonitorRevision)


async def _orphan_revisions() -> int:
    """Revision rows whose ``monitor_id`` is NULL.

    The column is NOT NULL, so this pins the *observable contract* — no
    committed revision lacks a monitor — rather than asserting a mechanism.
    Mutation M4 showed the ordering is not load-bearing for that: ``record
    _revision`` autoflushes before it reads ``monitor.id``, so a revision
    staged ahead of the create-path flush still receives a PK. The explicit
    flush documents the dependency; this helper is what would catch it if a
    future refactor ever made the NULL claim real.
    """
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(func.count())
            .select_from(MonitorRevision)
            .where(MonitorRevision.monitor_id.is_(None))
        )


async def _org_max_monitors() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.max_monitors))


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    """Invite + accept as the given role; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


# --- Harm 1: an imported create records version 1 ---------------------------------
async def test_import_create_records_initial_revision(auth_client):
    """``POST /config/import`` with ``dry_run=false`` must leave a version 1."""
    owner_id = await _me_id(auth_client)
    result = await _import(
        auth_client,
        [
            _spec(
                "Imported",
                interval_seconds=120,
                timeout_ms=5000,
                tags=["imported"],
                regions=["us-east", "eu-west"],
            )
        ],
    )
    assert result["monitors_created"] == 1, result
    assert [item["action"] for item in result["items"]] == ["create"], result
    monitor_id = await _monitor_id(auth_client, "Imported")

    revisions = await _list_revisions(auth_client, monitor_id)
    # Harm 1 was: this list was empty for a monitor that exists.
    assert len(revisions) == 1, revisions
    rev = revisions[0]
    assert rev["version"] == 1
    assert rev["change_summary"] == "Initial configuration"
    assert rev["changed_by_id"] == owner_id
    assert rev["monitor_id"] == monitor_id
    snap = rev["snapshot"]
    assert snap["name"] == "Imported"
    assert snap["url"] == "https://imported.test.io/health"
    assert snap["interval_seconds"] == 120
    assert snap["timeout_ms"] == 5000
    assert snap["tags"] == ["imported"]
    # regions round-trips through the ORM property setter into the snapshot.
    assert snap["regions"] == ["us-east", "eu-west"]
    assert snap["is_active"] is True
    # Runtime/state fields are not part of a config snapshot (V11.1).
    assert "last_status" not in snap and "created_at" not in snap
    # The revision references a real PK — staged after the create flush.
    assert await _orphan_revisions() == 0


async def test_import_create_revision_snapshot_matches_api_created_monitor(
    auth_client,
):
    """Import and ``POST /monitors`` write the same snapshot shape.

    The history is one timeline, not two: a monitor created by import must
    be diffable and restorable exactly like one created through the
    monitors API, so the captured field set may not drift.
    """
    api = await auth_client.post(
        f"{BASE}",
        json={
            "name": "Parity",
            "url": "https://parity.test.io/health",
            "interval_seconds": 120,
            "timeout_ms": 5000,
            "tags": ["parity"],
            "regions": ["us-east", "eu-west"],
        },
    )
    assert api.status_code == 201, api.text
    await _import(
        auth_client,
        [
            _spec(
                "Imported",
                interval_seconds=120,
                timeout_ms=5000,
                tags=["parity"],
                regions=["us-east", "eu-west"],
            )
        ],
    )
    api_revs = await _list_revisions(auth_client, api.json()["id"])
    imported_revs = await _list_revisions(
        auth_client, await _monitor_id(auth_client, "Imported")
    )
    assert len(api_revs) == 1 and len(imported_revs) == 1
    api_snap = api_revs[0]["snapshot"]
    imported_snap = imported_revs[0]["snapshot"]
    assert set(api_snap) == set(imported_snap), set(api_snap) ^ set(imported_snap)
    # name/url identify the row; every configured field must agree.
    differing = {
        field
        for field in api_snap
        if field not in ("name", "url") and api_snap[field] != imported_snap[field]
    }
    assert not differing, differing


# --- Harm 2: an effective re-import records the next version ----------------------
async def test_import_update_records_revision_with_changed_fields(auth_client):
    """A re-import that changes fields must append a revision, not setattr silently."""
    await _import(auth_client, [_spec("API", interval_seconds=60)])
    monitor_id = await _monitor_id(auth_client, "API")

    result = await _import(
        auth_client, [_spec("API", interval_seconds=300, timeout_ms=5000)]
    )
    assert result["monitors_updated"] == 1, result
    assert [item["action"] for item in result["items"]] == ["update"], result

    revisions = await _list_revisions(auth_client, monitor_id)
    # Newest first — harm 2 was: v2 simply did not exist.
    assert [r["version"] for r in revisions] == [2, 1], revisions
    v2 = revisions[0]
    assert v2["change_summary"] == "Changed: interval_seconds, timeout_ms", v2
    assert v2["snapshot"]["interval_seconds"] == 300
    assert v2["snapshot"]["timeout_ms"] == 5000
    assert v2["changed_by_id"] == await _me_id(auth_client)
    # v1 is untouched by the import update.
    assert revisions[1]["snapshot"]["interval_seconds"] == 60

    # The change is now visible through the diff endpoint the issue names.
    diff = await auth_client.get(
        f"{BASE}/{monitor_id}/revisions/diff", params={"from": 1, "to": 2}
    )
    assert diff.status_code == 200, diff.text
    fields = [change["field"] for change in diff.json()["changes"]]
    assert "interval_seconds" in fields and "timeout_ms" in fields, fields


async def test_import_revision_versions_chain_across_applies(auth_client):
    """Versions stay 1-based per monitor across create → update → update."""
    await _import(auth_client, [_spec("Chain", keyword=None)])
    monitor_id = await _monitor_id(auth_client, "Chain")
    await _import(auth_client, [_spec("Chain", keyword="ok")])
    await _import(auth_client, [_spec("Chain", keyword="healthy")])
    revisions = await _list_revisions(auth_client, monitor_id)
    assert [r["version"] for r in revisions] == [3, 2, 1], revisions
    assert revisions[0]["change_summary"] == "Changed: keyword"
    assert revisions[1]["change_summary"] == "Changed: keyword"
    assert revisions[2]["change_summary"] == "Initial configuration"


async def test_import_update_is_restorable(auth_client):
    """The recorded update can be restored — harm 2's 'cannot be restored from'."""
    await _import(auth_client, [_spec("Back", interval_seconds=60)])
    monitor_id = await _monitor_id(auth_client, "Back")
    await _import(auth_client, [_spec("Back", interval_seconds=300)])
    revisions = await _list_revisions(auth_client, monitor_id)
    v1 = next(r for r in revisions if r["version"] == 1)

    restore = await auth_client.post(
        f"{BASE}/{monitor_id}/revisions/{v1['id']}/restore"
    )
    assert restore.status_code == 200, restore.text
    monitor = await auth_client.get(f"{BASE}/{monitor_id}")
    assert monitor.status_code == 200, monitor.text
    assert monitor.json()["interval_seconds"] == 60
    # The restore itself is a new revision (V11.1 timeline contract).
    assert [r["version"] for r in await _list_revisions(auth_client, monitor_id)] == [
        3,
        2,
        1,
    ]


# --- No noise: an idempotent re-import records nothing ----------------------------
async def test_import_unchanged_reimport_records_no_revision(auth_client):
    """A no-op re-import must not append a revision (history != access log)."""
    await _import(auth_client, [_spec("Idem", interval_seconds=90, tags=["x"])])
    monitor_id = await _monitor_id(auth_client, "Idem")
    assert len(await _list_revisions(auth_client, monitor_id)) == 1
    assert await _revision_count() == 1

    # Byte-identical payload twice over: neither is an effective change.
    for _ in range(2):
        result = await _import(
            auth_client, [_spec("Idem", interval_seconds=90, tags=["x"])]
        )
        assert result["monitors_updated"] == 0, result
        assert [item["action"] for item in result["items"]] == ["unchanged"], result
    assert await _revision_count() == 1


async def test_import_header_reorder_is_not_an_update(auth_client):
    """``_monitor_changed`` compares headers as parsed dicts — pin that gate.

    A revision is recorded only for an *effective* change, so a header map
    differing only in key order stays "unchanged" and records nothing (the
    idempotence the import already promises); a real value change does.
    """
    await _import(
        auth_client, [_spec("Order", request_headers={"A": "1", "B": "2"})]
    )
    monitor_id = await _monitor_id(auth_client, "Order")
    result = await _import(
        auth_client, [_spec("Order", request_headers={"B": "2", "A": "1"})]
    )
    assert result["monitors_updated"] == 0, result
    assert [r["version"] for r in await _list_revisions(auth_client, monitor_id)] == [1]

    result = await _import(
        auth_client, [_spec("Order", request_headers={"B": "2", "A": "3"})]
    )
    assert result["monitors_updated"] == 1, result
    revisions = await _list_revisions(auth_client, monitor_id)
    assert [r["version"] for r in revisions] == [2, 1], revisions
    assert revisions[0]["change_summary"] == "Changed: request_headers_json"


# --- Trap 1: dry_run must stage nothing -------------------------------------------
async def test_dry_run_create_records_no_revision(auth_client):
    """The default dry run reports a create plan but writes no revision row."""
    result = await _import(auth_client, [_spec("Preview")], dry_run=True)
    assert result["dry_run"] is True, result
    assert result["monitors_created"] == 1, result
    assert [item["action"] for item in result["items"]] == ["create"], result
    # Nothing was persisted at all — monitor or revision.
    assert await _count(Monitor) == 0
    assert await _revision_count() == 0


async def test_dry_run_update_records_no_revision(auth_client):
    """A dry run over an existing monitor must not rewrite it or revise it."""
    await _import(auth_client, [_spec("Live", interval_seconds=60)])
    monitor_id = await _monitor_id(auth_client, "Live")
    assert await _revision_count() == 1

    result = await _import(
        auth_client, [_spec("Live", interval_seconds=900)], dry_run=True
    )
    assert result["dry_run"] is True, result
    assert result["monitors_updated"] == 1, result
    assert [item["action"] for item in result["items"]] == ["update"], result
    # The plan says "update"; the row and the history must be untouched.
    assert await _revision_count() == 1
    revisions = await _list_revisions(auth_client, monitor_id)
    assert [r["version"] for r in revisions] == [1], revisions
    assert revisions[0]["snapshot"]["interval_seconds"] == 60

    # And the same payload applied for real records exactly one more.
    result = await _import(auth_client, [_spec("Live", interval_seconds=900)])
    assert result["monitors_updated"] == 1, result
    assert await _revision_count() == 2
    assert [r["version"] for r in await _list_revisions(auth_client, monitor_id)] == [
        2,
        1,
    ]


async def test_dry_run_is_the_default(auth_client):
    """An omitted ``dry_run`` must not write anything (safe default)."""
    resp = await auth_client.post(
        CONFIG_IMPORT,
        json={"name": "implicit", "monitors": [_spec("Implicit")]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["dry_run"] is True, resp.text
    assert await _count(Monitor) == 0
    assert await _revision_count() == 0


# --- Trap 2: imported snapshots add no new credential sink ------------------------
async def test_imported_revision_headers_masked_for_member(auth_client):
    """Import stores the snapshot like the monitors API and #112 masks it on read.

    ``record_revision`` persists ``request_headers_json`` verbatim — the
    established convention (the mask is response-only, so a later restore
    still re-applies the real credential). What import must not do is
    create a *second* credential store: the revision reads it adds stay
    masked for a member exactly as the monitors API's do.
    """
    await _import(
        auth_client, [_spec("Cred", request_headers=dict(IMPORT_HEADERS))]
    )
    monitor_id = await _monitor_id(auth_client, "Cred")
    revisions = await _list_revisions(auth_client, monitor_id)
    assert len(revisions) == 1, revisions
    # The human writer that imported sees the credential it just submitted.
    assert json.loads(revisions[0]["snapshot"]["request_headers_json"]) == IMPORT_HEADERS

    member = await _make_teammate(auth_client, "reader144@test.io", role="member")
    try:
        resp = await member.get(f"{BASE}/{monitor_id}/revisions")
        assert resp.status_code == 200, resp.text
        # The imported secret must not leak to a member read.
        assert IMPORTED_SECRET not in resp.text, resp.text
        body = resp.json()
        assert len(body) == 1
        assert json.loads(body[0]["snapshot"]["request_headers_json"]) == (
            EXPECTED_MASKED
        )
        # A single-revision GET masks too.
        one = await member.get(f"{BASE}/{monitor_id}/revisions/{body[0]['id']}")
        assert one.status_code == 200, one.text
        assert IMPORTED_SECRET not in one.text, one.text
        # And so does the diff, which stays truthful about *which* field changed.
    finally:
        await member.aclose()


async def test_imported_revision_restore_reapplies_real_credential(auth_client):
    """The response-only mask must not corrupt the stored snapshot.

    If import (or a read path) wrote ``********`` back into the row, a
    restore would re-apply a masked credential. Pins that a snapshot a
    member sees masked still restores the real value.
    """
    await _import(
        auth_client, [_spec("Restore", request_headers=dict(IMPORT_HEADERS))]
    )
    monitor_id = await _monitor_id(auth_client, "Restore")
    revisions = await _list_revisions(auth_client, monitor_id)
    rev_id = revisions[0]["id"]
    # Rotate the credential away, then restore v1.
    await _import(
        auth_client,
        [
            _spec(
                "Restore",
                request_headers={"X-API-Key": "rotated-away", "Accept": "text/plain"},
            )
        ],
    )
    assert await _revision_count() == 2
    restore = await auth_client.post(f"{BASE}/{monitor_id}/revisions/{rev_id}/restore")
    assert restore.status_code == 200, restore.text
    monitor = await auth_client.get(f"{BASE}/{monitor_id}")
    assert monitor.status_code == 200, monitor.text
    assert json.loads(monitor.json()["request_headers_json"]) == IMPORT_HEADERS


# --- Only committed monitors are revised ------------------------------------------
async def test_import_at_plan_limit_revises_only_created_monitors(auth_client):
    """A skipped (``error``) item records no revision — only committed rows do.

    The plan limit skips the excess monitors instead of failing the whole
    import (issue #78: import is never a quota bypass). A revision must be
    staged for the monitor that was actually created, never for one that
    was skipped, and none may carry a NULL ``monitor_id`` — a revision
    staged before the create-path flush would.
    """
    limit = await _org_max_monitors()
    for i in range(limit - 1):
        resp = await auth_client.post(
            f"{BASE}", json={"name": f"pre-{i}", "url": "https://pre.test.io/h"}
        )
        assert resp.status_code == 201, resp.text
    assert await _revision_count() == limit - 1

    result = await _import(auth_client, [_spec("Fill-1"), _spec("Fill-2")])
    assert result["monitors_created"] == 1, result
    actions = {(item["name"], item["action"]) for item in result["items"]}
    assert ("Fill-1", "create") in actions, actions
    assert ("Fill-2", "error") in actions, actions
    assert await _count(Monitor) == limit
    # limit-1 pre-existing + exactly one for the monitor that was created.
    assert await _revision_count() == limit
    assert await _orphan_revisions() == 0


# --- One payload may name the same monitor more than once ------------------------
async def test_import_duplicate_name_in_one_payload_records_distinct_versions(
    auth_client,
):
    """Create-then-change inside ONE import must not collapse onto the final state.

    ``ConfigImportRequest.monitors`` has no name-uniqueness validator and the
    create path joins ``existing``, so a payload may name the same monitor
    three times: the first spec creates it, the next two update it. All three
    revisions are deferred — a monitor this payload created has no PK until
    the create-path flush — so if the deferral carried the live ORM object
    instead of the snapshot taken at that moment, every row would capture the
    payload's FINAL state. That failure is silent, not loud: the history still
    has three versions with plausible "Changed: …" summaries, the diff between
    consecutive versions reports nothing, and restoring an early version
    returns 200 while leaving the live row untouched.

    Every spec states a *complete* config, so each carries ``interval_seconds``
    and ``timeout_ms`` explicitly: an omitted field falls back to its schema
    default rather than to the previous spec's value, which is itself why the
    per-moment snapshot matters here — spec 3 below is a full re-statement
    that happens to move only ``timeout_ms``.
    """
    result = await _import(
        auth_client,
        [
            _spec("Dup", interval_seconds=60, timeout_ms=10000),
            _spec("Dup", interval_seconds=300, timeout_ms=10000),
            _spec("Dup", interval_seconds=300, timeout_ms=5000),
        ],
    )
    assert result["monitors_created"] == 1, result
    assert result["monitors_updated"] == 2, result
    monitor_id = await _monitor_id(auth_client, "Dup")

    revisions = await _list_revisions(auth_client, monitor_id)
    assert [r["version"] for r in revisions] == [3, 2, 1], revisions
    v1, v2, v3 = revisions[2], revisions[1], revisions[0]

    # Each version records the state at ITS OWN moment in the payload.
    assert v1["change_summary"] == "Initial configuration", v1
    assert v1["snapshot"]["interval_seconds"] == 60, v1
    assert v1["snapshot"]["timeout_ms"] == 10000, v1
    assert v2["change_summary"] == "Changed: interval_seconds", v2
    assert v2["snapshot"]["interval_seconds"] == 300, v2
    assert v2["snapshot"]["timeout_ms"] == 10000, v2
    assert v3["change_summary"] == "Changed: timeout_ms", v3
    assert v3["snapshot"]["interval_seconds"] == 300, v3
    assert v3["snapshot"]["timeout_ms"] == 5000, v3

    # The live row ends at the last spec's value, not the first's.
    monitor = await auth_client.get(f"{BASE}/{monitor_id}")
    assert monitor.status_code == 200, monitor.text
    assert monitor.json()["interval_seconds"] == 300, monitor.text
    assert monitor.json()["timeout_ms"] == 5000, monitor.text

    # Consecutive versions genuinely differ — the assertion that fails when
    # the deferred snapshot is taken at staging time instead of at append time.
    for lo, hi, expected in ((1, 2, ["interval_seconds"]), (2, 3, ["timeout_ms"])):
        diff = await auth_client.get(
            f"{BASE}/{monitor_id}/revisions/diff", params={"from": lo, "to": hi}
        )
        assert diff.status_code == 200, diff.text
        fields = [change["field"] for change in diff.json()["changes"]]
        assert fields == expected, fields

    # And the earliest version really restores — a silent 200 no-op is the
    # harm this test exists to catch. The live row differs from v1 in BOTH
    # tracked fields, so a collapse would leave neither restored.
    restore = await auth_client.post(
        f"{BASE}/{monitor_id}/revisions/{v1['id']}/restore"
    )
    assert restore.status_code == 200, restore.text
    monitor = await auth_client.get(f"{BASE}/{monitor_id}")
    assert monitor.status_code == 200, monitor.text
    assert monitor.json()["interval_seconds"] == 60, monitor.text
    assert monitor.json()["timeout_ms"] == 10000, monitor.text
    # The restore is itself a revision, so the history stays a timeline.
    assert [r["version"] for r in await _list_revisions(auth_client, monitor_id)] == [
        4,
        3,
        2,
        1,
    ]


async def test_import_duplicate_name_with_intervening_update_keeps_version_order(
    auth_client,
):
    """A monitor this payload created must defer even once it has a PK.

    The shape review cycle 2 found uncovered: a payload that names a new
    monitor twice AND makes an effective update to a pre-existing monitor
    in between. ``record_revision`` reads ``max(version)`` with a SELECT and
    autoflush is not disabled on ``AsyncSessionLocal``, so that intervening
    update flushes the session and assigns a PK to the monitor an earlier
    spec created. PK presence is therefore *not* a reliable proxy for "this
    payload created it" — the discriminator has to be payload provenance.

    Keyed on the PK, the re-match takes the immediate branch and is filed as
    version 1 while the deferred "Initial configuration" lands after it as
    version 2: the timeline runs backwards and ``diff?from=1&to=2`` reports
    the monitor moving 300 -> 100 when the payload moved it 100 -> 300. The
    live row is correct either way, so the damage is history-only — which is
    what makes it silent, and why asserting a row count proves nothing here.
    """
    # "Pre" must already be stored, so spec 2 below takes the immediate
    # branch and its max(version) SELECT is what autoflushes the session.
    await _import(
        auth_client, [_spec("Pre", interval_seconds=200, timeout_ms=10000)]
    )

    result = await _import(
        auth_client,
        [
            _spec("New", interval_seconds=100, timeout_ms=10000),
            _spec("Pre", interval_seconds=300, timeout_ms=10000),
            _spec("New", interval_seconds=300, timeout_ms=10000),
        ],
    )
    assert result["monitors_created"] == 1, result
    assert result["monitors_updated"] == 2, result
    monitor_id = await _monitor_id(auth_client, "New")

    revisions = await _list_revisions(auth_client, monitor_id)
    assert [r["version"] for r in revisions] == [2, 1], revisions
    v1, v2 = revisions[1], revisions[0]

    # Version 1 is the payload's FIRST state, version 2 its LAST. The
    # inverted history also has exactly two versions, so only the contents
    # and ordering distinguish it from the correct one.
    assert v1["change_summary"] == "Initial configuration", v1
    assert v1["snapshot"]["interval_seconds"] == 100, v1
    assert v2["change_summary"] == "Changed: interval_seconds", v2
    assert v2["snapshot"]["interval_seconds"] == 300, v2

    # The diff direction follows the version numbers, so an inverted history
    # also inverts what the API asserts happened.
    diff = await auth_client.get(
        f"{BASE}/{monitor_id}/revisions/diff", params={"from": 1, "to": 2}
    )
    assert diff.status_code == 200, diff.text
    changes = diff.json()["changes"]
    assert [c["field"] for c in changes] == ["interval_seconds"], changes
    assert changes[0]["from_value"] == 100, changes
    assert changes[0]["to_value"] == 300, changes

    # The live row is unaffected by either branch — history-only damage.
    monitor = await auth_client.get(f"{BASE}/{monitor_id}")
    assert monitor.status_code == 200, monitor.text
    assert monitor.json()["interval_seconds"] == 300, monitor.text

    # Restoring the true version 1 re-applies the payload's first state; on
    # an inverted history v1 is the *last* state and this would be a no-op.
    restore = await auth_client.post(
        f"{BASE}/{monitor_id}/revisions/{v1['id']}/restore"
    )
    assert restore.status_code == 200, restore.text
    monitor = await auth_client.get(f"{BASE}/{monitor_id}")
    assert monitor.status_code == 200, monitor.text
    assert monitor.json()["interval_seconds"] == 100, monitor.text


def test_import_changeable_fields_are_all_revision_tracked():
    """Every field import can change is one a revision snapshot captures.

    The import's own gate (``_monitor_changed``, which iterates the keys
    ``_monitor_values`` returns) and the revision summary's predicate
    (``changed_fields``, which iterates ``MONITOR_CONFIG_FIELDS``) agree only
    implicitly. A key added to one and not the other would report ``update``
    in the import plan while recording nothing in the history — a silently
    under-delivered audit trail. This pins the containment so that drift
    fails a test instead.
    """
    produced = set(_monitor_values(ConfigMonitorImport(**_spec("Coverage"))))
    tracked = set(MONITOR_CONFIG_FIELDS)
    assert produced <= tracked, sorted(produced - tracked)
