"""Issue #228: a masked config document must not clobber live credentials.

``GET /config/export`` masks every ``request_headers`` value for callers
who may not reveal credentials (:func:`~app.core.redact.can_reveal_credentials`)
— that is every org *member* and every API key of either scope, so the
masked document is the ordinary one a backup/restore or
promote-config-between-environments workflow carries. ``POST /config/import``
accepted that document back as machine input and treated the placeholder
string ``********`` as an ordinary header value, persisting it over the
live credential. Because ``_monitor_changed`` diffs headers as *parsed
dicts*, a masked document is guaranteed to differ from the stored real
headers, so the import did not skip it — it issued an ``update`` and
returned ``200`` with no warning. Every authenticated probe for those
monitors then fails 401/403 and the secret is gone from the live row.

The fix follows the issue's first suggested direction: an incoming header
value equal to ``REDACTED_VALUE`` means **"no change supplied"**, not
"this is the new value". The stored value is left untouched — the column
is not even rewritten, so a withheld field cannot dirty the ORM row or
leak into a ``monitor_revisions`` snapshot — and the import plan reports
the withheld fields so the operator can see that N credential values were
not applied. ``EXPORT_VERSION`` is deliberately *not* bumped: the document
shape is unchanged and the guard is per-value, so a masked document is now
merely non-destructive instead of a wire-contract break.

The second vector the issue body does not mention — ``_mask_snapshot_payload``
returning a *bare* ``REDACTED_VALUE`` string where ``import_config`` expects
a header map — is measured and ruled on in
:func:`test_snapshot_payload_bare_mask_is_rejected_not_stored`:
``ConfigMonitorImport.request_headers`` is typed ``dict[str, str] | None``,
so a string is a clean ``422`` and never reaches the column. The snapshot
vector that *is* reachable is the masked-dict one, and it is the same root
cause as the export vector; it gets its own test below.
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Monitor

CONFIG_BASE = "/api/v1/config"
MONITORS_BASE = "/api/v1/monitors"
#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

LIVE_SECRET = "sk-live-PULSEGRID228"
LIVE_HEADERS = {"X-API-Key": LIVE_SECRET, "Accept": "application/json"}
#: The same key set exactly as ``/config/export`` hands a member.
MASKED_HEADERS = {"X-API-Key": MASK, "Accept": MASK}


# --- Helpers ---------------------------------------------------------------------
async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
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


async def _stored_headers(name: str) -> str | None:
    """The raw ``request_headers_json`` column — read straight off the row.

    The API masks header values on member reads, so the assertion has to be
    made against the stored column: that is the credential the bug destroys.
    """
    async with AsyncSessionLocal() as session:
        row = (
            await session.scalars(select(Monitor).where(Monitor.name == name))
        ).first()
        assert row is not None, f"monitor {name!r} was not created"
        return row.request_headers_json


async def _monitor_id(auth_client, name: str) -> int:
    """The id of *name* — an import result carries item names, not ids."""
    resp = await auth_client.get(MONITORS_BASE)
    assert resp.status_code == 200, resp.text
    for row in resp.json():
        if row["name"] == name:
            return row["id"]
    raise AssertionError(f"monitor {name!r} was not created")


async def _import(auth_client, monitors: list[dict], *, dry_run: bool = False) -> dict:
    resp = await auth_client.post(
        f"{CONFIG_BASE}/import",
        json={"name": "import228", "dry_run": dry_run, "monitors": monitors, "slos": []},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _spec(name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    return payload


async def _seed_monitor(auth_client, name: str = "API") -> None:
    await _import(
        auth_client, [_spec(name, request_headers=dict(LIVE_HEADERS), interval_seconds=60)]
    )


# --- The reproduced vector: masked export fed back to import ----------------------
async def test_masked_export_round_trip_preserves_stored_credentials(auth_client):
    """The issue's reproduction: member export → owner import → secret survives.

    Every step is the documented workflow — a member pulls the export (masked,
    because ``can_reveal_credentials`` excludes members), an owner applies it.
    The stored credential must come out byte-identical, and the mask must not
    appear anywhere in the column.
    """
    await _seed_monitor(auth_client)
    before = await _stored_headers("API")
    assert before is not None and LIVE_SECRET in before, before

    member = await _make_teammate(auth_client, "reader228@test.io", role="member")
    try:
        export = await member.get(f"{CONFIG_BASE}/export")
        assert export.status_code == 200, export.text
        document = export.json()
        # The export really is masked — otherwise this test proves nothing.
        assert document["monitors"][0]["request_headers"] == MASKED_HEADERS, document
        assert LIVE_SECRET not in export.text

        result = await _import(
            auth_client, document["monitors"], dry_run=False
        )
    finally:
        await member.aclose()

    assert result["dry_run"] is False, result
    after = await _stored_headers("API")
    # The credential is untouched: same secret, and no sentinel anywhere.
    # This is the assertion the issue's reproduction [3] fails — it reads the
    # row back as ``{"X-API-Key": "********", "Accept": "********"}``.
    assert after == before, (before, after)
    assert LIVE_SECRET in after, after
    assert MASK not in after, after


async def test_masked_round_trip_is_unchanged_and_records_no_revision(auth_client):
    """A fully masked re-import is a no-op, not a silent credential write.

    ``_monitor_changed`` diffs parsed dicts, so before the fix a masked
    document *always* looked like a change and always produced an ``update``
    — the "200 OK with no warning" the issue describes. Withheld fields now
    mean "no change supplied", so the round trip is idempotent and records no
    ``monitor_revisions`` row (a revision of nothing is history noise, and
    #144 only records an *effective* change).
    """
    await _seed_monitor(auth_client)
    monitor_id = await _monitor_id(auth_client, "API")
    seeded = await auth_client.get(f"{MONITORS_BASE}/{monitor_id}/revisions")
    assert seeded.status_code == 200, seeded.text
    # The seed import already filed the "Initial configuration" revision; the
    # masked re-import must add nothing on top of it.
    seeded_versions = [r["version"] for r in seeded.json()]
    assert seeded_versions == [1], seeded_versions

    member = await _make_teammate(auth_client, "reader228b@test.io", role="member")
    try:
        export = await member.get(f"{CONFIG_BASE}/export")
        document = export.json()
    finally:
        await member.aclose()

    result = await _import(auth_client, document["monitors"], dry_run=False)

    assert result["monitors_updated"] == 0, result
    assert result["monitors_created"] == 0, result
    assert [item["action"] for item in result["items"]] == ["unchanged"], result
    revisions = await auth_client.get(f"{MONITORS_BASE}/{monitor_id}/revisions")
    assert revisions.status_code == 200, revisions.text
    assert [r["version"] for r in revisions.json()] == seeded_versions, revisions.text


async def test_import_plan_reports_the_withheld_credential_fields(auth_client):
    """The operator sees *which* values were withheld, in both plan modes.

    The issue asks that the substitution be surfaced "in the import plan /
    ``dry_run`` output so the operator sees that N credential fields were
    withheld". A masked import that silently no-ops would be a different
    silent failure, so the plan names the withheld header keys — keys are
    already public by policy (``redact_headers`` keeps them deliberately so a
    member can see which headers a monitor sends), only values are masked.
    """
    await _seed_monitor(auth_client)

    member = await _make_teammate(auth_client, "reader228c@test.io", role="member")
    try:
        document = (await member.get(f"{CONFIG_BASE}/export")).json()
    finally:
        await member.aclose()

    for dry_run in (True, False):
        result = await _import(auth_client, document["monitors"], dry_run=dry_run)
        assert result["dry_run"] is dry_run, result
        (item,) = result["items"]
        assert item["name"] == "API", item
        detail = item["detail"] or ""
        assert "2" in detail, detail
        for key in ("X-API-Key", "Accept"):
            assert key in detail, detail
        # The notice must never quote a credential value.
        assert LIVE_SECRET not in detail, detail


async def test_partially_masked_document_preserves_only_the_withheld_keys(auth_client):
    """The guard is per value, not all-or-nothing.

    A hand-edited or partially revealed document can carry real values next
    to masked ones. The real values must still apply and the masked ones must
    still be preserved from the stored row — dropping the whole header map
    would destroy a credential the operator *did* supply.
    """
    await _seed_monitor(auth_client, "Mixed")

    result = await _import(
        auth_client,
        [
            _spec(
                "Mixed",
                # Accept is a real new value; X-API-Key arrived masked.
                request_headers={"X-API-Key": MASK, "Accept": "text/plain"},
                interval_seconds=60,
            )
        ],
        dry_run=False,
    )

    assert result["monitors_updated"] == 1, result
    stored = json.loads(await _stored_headers("Mixed"))
    assert stored["X-API-Key"] == LIVE_SECRET, stored
    assert stored["Accept"] == "text/plain", stored
    assert MASK not in stored.values(), stored


async def test_masked_document_create_path_never_persists_the_sentinel(auth_client):
    """A masked document for an unknown monitor must not seed a star credential.

    There is no stored value to preserve on the create path, so "no change
    supplied" has nowhere to resolve to: the withheld keys are simply not
    written. Persisting ``********`` would give the new monitor a literal
    credential header and every probe would 401 with no visible cause.
    """
    result = await _import(
        auth_client,
        [_spec("Fresh", request_headers=dict(MASKED_HEADERS))],
        dry_run=False,
    )

    assert result["monitors_created"] == 1, result
    assert await _stored_headers("Fresh") is None, await _stored_headers("Fresh")
    (item,) = result["items"]
    assert item["detail"], result
    assert "X-API-Key" in item["detail"], item


async def test_masked_snapshot_payload_fed_back_to_import_preserves_credentials(
    auth_client,
):
    """The #117 interaction: a member's masked snapshot payload is not writable.

    ``GET /config/snapshots`` masks the stored import document's header values
    for members (#117) and the config page offers "Load into import" on it, so
    a masked document reaches the importer through a second route as well as
    the export. Both routes are the same root cause and both must be inert.
    """
    await _seed_monitor(auth_client, "Snap")
    before = await _stored_headers("Snap")

    member = await _make_teammate(auth_client, "reader228d@test.io", role="member")
    try:
        snapshots = await member.get(f"{CONFIG_BASE}/snapshots")
        assert snapshots.status_code == 200, snapshots.text
        payload = json.loads(snapshots.json()["items"][0]["payload_json"])
        # The member's view is masked — otherwise this proves nothing.
        assert payload["monitors"][0]["request_headers"] == MASKED_HEADERS, payload
    finally:
        await member.aclose()

    result = await _import(
        auth_client, payload["monitors"], dry_run=False
    )

    assert await _stored_headers("Snap") == before, (before, await _stored_headers("Snap"))
    assert result["monitors_updated"] == 0, result


# --- The second vector, measured and ruled on -------------------------------------
async def test_snapshot_payload_bare_mask_is_rejected_not_stored(auth_client):
    """Ruling on the vector the issue body does not mention.

    ``_mask_snapshot_payload`` returns a *bare* ``REDACTED_VALUE`` string —
    not a dict — for a malformed stored payload (unparseable text, a non-object
    root, a ``monitors`` value that is not a list, an entry that is not an
    object), and ``_mask_payload_entry`` does the same when ``headers`` is not
    a dict. So the snapshot path can hand the importer a ``str`` where
    ``import_config`` expects a header map.

    It cannot clobber: ``ConfigMonitorImport.request_headers`` is typed
    ``dict[str, str] | None``, so pydantic rejects the string with a ``422``
    before any column is touched. This test pins that ruling — a clean 422 and
    an unchanged stored credential — so a future loosening of the field type
    (which would turn this into a real clobber) fails here instead.
    """
    await _seed_monitor(auth_client, "Bare")
    before = await _stored_headers("Bare")

    resp = await auth_client.post(
        f"{CONFIG_BASE}/import",
        json={
            "name": "bare228",
            "dry_run": False,
            "monitors": [_spec("Bare", request_headers=MASK)],
            "slos": [],
        },
    )

    assert resp.status_code == 422, resp.text
    assert await _stored_headers("Bare") == before, (before, await _stored_headers("Bare"))
    assert LIVE_SECRET in await _stored_headers("Bare"), "credential was destroyed"


# --- Boundaries the guard must not move -------------------------------------------
async def test_empty_header_map_still_clears_stored_headers(auth_client):
    """``request_headers: {}`` keeps its documented "no headers" meaning.

    The guard must only fire on values that *are* the sentinel. An empty map
    means "no headers" (``ConfigMonitorImport``'s own docstring, and the same
    as ``null``), so it still clears the column — otherwise the fix would
    quietly turn every "remove these headers" import into a no-op.
    """
    await _seed_monitor(auth_client, "Clear")

    result = await _import(
        auth_client, [_spec("Clear", request_headers={})], dry_run=False
    )

    assert result["monitors_updated"] == 1, result
    assert await _stored_headers("Clear") is None, await _stored_headers("Clear")


async def test_null_headers_still_clear_stored_headers(auth_client):
    """Same boundary for ``null``: an explicit clear is still a clear."""
    await _seed_monitor(auth_client, "Null")

    result = await _import(
        auth_client, [_spec("Null", request_headers=None)], dry_run=False
    )

    assert result["monitors_updated"] == 1, result
    assert await _stored_headers("Null") is None, await _stored_headers("Null")


async def test_owner_export_round_trip_still_writes_real_credentials(auth_client):
    """The authorized promote-config workflow is unchanged.

    A human writer's export carries the real values, so the guard never fires
    and a cross-environment promote still applies every credential. This is
    the regression that would matter most if the guard were made too broad.
    """
    await _seed_monitor(auth_client, "Source")

    document = (await auth_client.get(f"{CONFIG_BASE}/export")).json()
    assert document["monitors"][0]["request_headers"] == LIVE_HEADERS, document

    # Promote it under a new name — the create path, with real values.
    result = await _import(
        auth_client,
        [
            _spec(
                "Promoted",
                request_headers=dict(document["monitors"][0]["request_headers"]),
            )
        ],
        dry_run=False,
    )

    assert result["monitors_created"] == 1, result
    stored = json.loads(await _stored_headers("Promoted"))
    assert stored == LIVE_HEADERS, stored
    assert LIVE_SECRET in json.dumps(stored), stored


async def test_write_scoped_api_key_export_is_masked_and_import_inert(auth_client):
    """A ``write``-scoped key is masked on export, and inert on import.

    ``can_reveal_credentials`` excludes API-key principals regardless of
    scope, so a ``write``-scoped key — which passes every ``WriterRole`` gate
    and may therefore import — still receives a masked document. That is the
    most dangerous combination in the issue: the caller is fully entitled to
    write, and the document it is handed back cannot carry the credentials.
    """
    await _seed_monitor(auth_client, "Keyed")
    before = await _stored_headers("Keyed")

    created = await auth_client.post(
        "/api/v1/api-keys", json={"name": "ci228", "scopes": ["write"]}
    )
    assert created.status_code == 201, created.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    ac.headers["X-API-Key"] = created.json()["key"]
    try:
        export = await ac.get(f"{CONFIG_BASE}/export")
        assert export.status_code == 200, export.text
        assert export.json()["monitors"][0]["request_headers"] == MASKED_HEADERS, export.text
        assert LIVE_SECRET not in export.text, export.text
        result = await _import(ac, export.json()["monitors"], dry_run=False)
    finally:
        await ac.aclose()

    assert result["monitors_updated"] == 0, result
    assert await _stored_headers("Keyed") == before, (
        before,
        await _stored_headers("Keyed"),
    )
