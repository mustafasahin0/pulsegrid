"""Issue #380: a masked ``request_headers_json`` round-trip must not destroy headers.

``GET /monitors`` masks **every** value in ``request_headers_json`` with
``********`` while deliberately keeping the keys — ``app/core/redact.py`` states
the design outright ("Every value is masked rather than just a known-secret
deny-list"), because header names are arbitrary and a deny-list of
credential-ish names is bypassed by the first non-standard one. ``PATCH``/``POST``
used to accept that document back and store it verbatim, so any API client doing
read-modify-write destroyed every custom header value it carried — credential or
not, ``X-Trace`` included. That is the ordinary ops workflow for a monitoring
SaaS (IaC/Terraform-style config management, backup-and-restore, promoting
config between environments), the same workflow class #228's docstring names for
the config-import surface.

The principal that makes it trivially reachable is an API key: a ``write``-scoped
key resolves to a synthetic ``admin`` membership so it passes every ``WriterRole``
gate, while ``can_reveal_credentials`` never reveals to a key of either scope —
so the same caller can both *obtain* the mask and *write it back*.

The fix is preserve-on-write, never un-mask-on-read; the read-side all-values
mask is unchanged. Semantics follow #228's settled rule for the config-import
surface — a value equal to ``REDACTED_VALUE`` means "no change supplied", not
"this is the new value" — applied **per value**, with the field dropped entirely
when nothing supplied contradicts the stored row so the column is not rewritten
and no spurious ``MonitorRevision`` is filed.

Every assertion goes through the shipped HTTP endpoints. The stored column is
read directly in two places only to prove the mask never reached the database,
which is invisible to the very principal that produced it (an API key cannot be
shown the real value by any endpoint).

Why this test is held out: each case below is written so that a *different*
plausible fix fails it —

* a fix that **rejects** any body containing a sentinel fails
  :func:`test_write_scoped_key_round_trip_is_200_and_preserves_every_value`
  (it asserts 200, and rejecting would also "preserve" ``X-Trace``);
* a fix that **skips the whole field** when any value is masked fails
  :func:`test_masked_value_preserves_stored_sibling_but_applies_real_one`;
* a fix that **unconditionally rewrites** the preserved document fails
  :func:`test_round_trip_records_no_revision` (revision-history noise);
* a fix that reinterprets ``None`` as "no change supplied" fails
  :func:`test_explicit_null_still_clears_the_column`;
* a fix that **stops masking on read** fails the "the read really is masked"
  precondition in the round-trip tests;
* a fix applied only to ``PATCH`` fails
  :func:`test_create_rejects_a_submitted_sentinel`.
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Monitor

MONITORS = "/api/v1/monitors"
API_KEYS = "/api/v1/api-keys"
#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

#: A *mixed* header set: one credential-named header and one plainly
#: non-credential one. The bug destroys both, and only the mixed set proves the
#: fix is not simply "protect credentials".
TRACE_VALUE = "abc123"
API_KEY_SECRET = "sk-live-PULSEGRID380"
LIVE_HEADERS = {"X-API-Key": API_KEY_SECRET, "X-Trace": TRACE_VALUE}
#: The same key set exactly as a masked read hands it back.
MASKED_HEADERS = {"X-API-Key": MASK, "X-Trace": MASK}


# --- Harness guards ----------------------------------------------------------------
def _assert_reached_app(resp) -> None:
    """Fail loudly when the client never got a real application response.

    A harness that never reached the app (a module load error, an ASGI transport
    that short-circuited) would surface as a 5xx or a non-JSON body, and an
    assertion built on that would read as a pass. This is the in-process
    equivalent of the ``_HARNESS_BREAKAGE`` fragment list
    ``test_issue263_alembic_percent_encoded_url`` uses around its subprocesses.
    """
    assert resp.status_code < 500, (
        f"the app raised instead of answering: {resp.status_code} {resp.text[:400]}"
    )
    try:
        resp.json()
    except ValueError as exc:
        raise AssertionError(
            f"response was not JSON ({exc}) — the harness never reached the "
            f"app:\n{resp.text[:400]}"
        ) from exc


async def _create_monitor(auth_client, name: str, headers: dict | None) -> dict:
    resp = await auth_client.post(
        MONITORS,
        json={
            "name": name,
            "url": f"https://{name.lower()}.test.io/health",
            "request_headers_json": json.dumps(headers) if headers else None,
        },
    )
    _assert_reached_app(resp)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_key(auth_client, name: str, scopes: list[str]) -> dict:
    resp = await auth_client.post(
        API_KEYS, json={"name": name, "scopes": scopes}
    )
    _assert_reached_app(resp)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _keyed_client(raw_key: str) -> AsyncClient:
    """A client authenticating as an API-key principal (``X-API-Key``)."""
    client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    client.headers["X-API-Key"] = raw_key
    return client


async def _stored_headers(name: str) -> str | None:
    """The raw ``request_headers_json`` column, read straight off the row.

    Only used to prove the sentinel never reached the database: the principal
    that produced the mask is by policy never shown the real value, so no
    endpoint can answer that question for it.
    """
    async with AsyncSessionLocal() as session:
        row = (await session.scalars(select(Monitor).where(Monitor.name == name))).first()
        assert row is not None, f"monitor {name!r} was not created"
        return row.request_headers_json


async def _revisions(auth_client, monitor_id: int) -> list[int]:
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text
    return [row["version"] for row in resp.json()]


async def _masked_read(auth_client, monitor_id: int) -> dict:
    """The monitor exactly as a ``write``-scoped API key reads it."""
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}")
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- The reproduced vector: read-modify-write by the principal that cannot reveal ----
async def test_write_scoped_key_round_trip_is_200_and_preserves_every_value(
    auth_client,
):
    """The issue's reproduction, and the load-bearing case.

    A ``write``-scoped key reads the monitor (every value masked, keys kept),
    then PATCHes that body back **unchanged**. Before the fix this returned 200
    and persisted ``{"X-API-Key": "********", "X-Trace": "********"}`` — silent,
    total loss of the monitor's headers, including the non-credential ``X-Trace``
    the probe never needed as a secret.

    Two assertions carry the weight:

    * **200.** A fix that merely rejects any body containing a sentinel would
      also leave ``X-Trace`` intact, so preserving the value is not sufficient
      evidence of a correct fix — the round trip has to stay a success, because
      the caller did nothing wrong.
    * **``X-Trace`` still ``abc123``.** A fix that only un-masks credential-named
      headers would pass a credential-only fixture and fail here.
    """
    monitor = await _create_monitor(auth_client, "RoundTrip", LIVE_HEADERS)
    before = await _stored_headers("RoundTrip")
    assert before is not None and API_KEY_SECRET in before, before

    key = await _create_key(auth_client, "Key 380 round trip", ["read", "write"])
    keyed = _keyed_client(key["key"])
    try:
        read = await _masked_read(keyed, monitor["id"])
        # Precondition: the read really is masked, or this test proves nothing.
        # It also rules out a "fix" that stopped masking on the read side.
        assert json.loads(read["request_headers_json"]) == MASKED_HEADERS, read
        assert API_KEY_SECRET not in json.dumps(read), read
        assert TRACE_VALUE not in json.dumps(read), read

        patched = await keyed.patch(
            f"{MONITORS}/{monitor['id']}",
            json={"request_headers_json": read["request_headers_json"]},
        )
        _assert_reached_app(patched)
    finally:
        await keyed.aclose()

    # The round trip stays a success: the client submitted only what it was
    # shown, and that is not an error.
    assert patched.status_code == 200, patched.text

    after = await _stored_headers("RoundTrip")
    assert after == before, (before, after)
    assert json.loads(after) == LIVE_HEADERS, after
    # The sentinel never reached the column, and neither value was lost.
    assert MASK not in after, after
    assert API_KEY_SECRET in after, after
    assert TRACE_VALUE in after, after

    # The owner (a human writer) reads the live values back through the API too.
    owner_view = await _masked_read(auth_client, monitor["id"])
    assert json.loads(owner_view["request_headers_json"]) == LIVE_HEADERS, owner_view


async def test_round_trip_records_no_revision(auth_client):
    """A fully masked round-trip is a no-op, not a silent credential write.

    ``monitor_revisions`` is a change log: a PATCH that changes nothing files
    nothing. Before the fix the masked document was guaranteed to differ from
    the stored row, so every read-modify-write appended a revision — history
    noise at best, and a snapshot that differs from the stored row at worst.
    Withheld fields now mean "no change supplied", so the field is dropped from
    the update entirely and the column is never rewritten.
    """
    monitor = await _create_monitor(auth_client, "Noisy", LIVE_HEADERS)
    seeded = await _revisions(auth_client, monitor["id"])
    assert seeded == [1], seeded  # the "Initial configuration" snapshot only

    key = await _create_key(auth_client, "Key 380 revisions", ["read", "write"])
    keyed = _keyed_client(key["key"])
    try:
        read = await _masked_read(keyed, monitor["id"])
        for _ in range(2):  # idempotent: a second round trip adds nothing either
            patched = await keyed.patch(
                f"{MONITORS}/{monitor['id']}",
                json={"request_headers_json": read["request_headers_json"]},
            )
            _assert_reached_app(patched)
            assert patched.status_code == 200, patched.text
    finally:
        await keyed.aclose()

    assert await _revisions(auth_client, monitor["id"]) == seeded
    assert await _stored_headers("Noisy") == json.dumps(LIVE_HEADERS)


# --- Per-value semantics: the heart of #228's rule ----------------------------------
async def test_masked_value_preserves_stored_sibling_but_applies_real_one(auth_client):
    """A document mixing a sentinel with a real value applies the real one.

    Stored ``{"X-API-Key": "secret", "X-Trace": "abc123"}``, submitted
    ``{"X-API-Key": "********", "X-Trace": "new"}``. The withheld key keeps the
    stored credential; the real value lands. This separates per-value
    preservation from both a whole-body reject and a whole-body skip — either of
    those would leave ``X-Trace`` at ``abc123``.
    """
    monitor = await _create_monitor(auth_client, "Mixed", LIVE_HEADERS)
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}",
        json={
            "request_headers_json": json.dumps(
                {"X-API-Key": MASK, "X-Trace": "new"}
            )
        },
    )
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text

    after = await _stored_headers("Mixed")
    assert json.loads(after) == {
        "X-API-Key": API_KEY_SECRET,
        "X-Trace": "new",
    }, after
    # The owner sees the real credential, so the rotation surface still works.
    owner_view = await _masked_read(auth_client, monitor["id"])
    assert json.loads(owner_view["request_headers_json"]) == {
        "X-API-Key": API_KEY_SECRET,
        "X-Trace": "new",
    }, owner_view
    # A real change *was* supplied, so the history records exactly one new
    # revision (the endpoint lists newest-first, hence the sort).
    assert sorted(await _revisions(auth_client, monitor["id"])) == [1, 2]


async def test_partially_masked_document_still_adds_a_new_key(auth_client):
    """A withheld key does not block a genuine addition to the header map.

    Stored ``{"X-API-Key": "secret"}``, submitted
    ``{"X-API-Key": "********", "X-Trace": "abc123"}`` — the caller was shown
    only ``X-API-Key`` and is adding one. The union is written, so a monitor
    cannot be stuck with a header set it can never grow past a masked read.
    """
    monitor = await _create_monitor(
        auth_client, "Union", {"X-API-Key": API_KEY_SECRET}
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}",
        json={
            "request_headers_json": json.dumps(
                {"X-API-Key": MASK, "X-Trace": TRACE_VALUE}
            )
        },
    )
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text
    after = await _stored_headers("Union")
    assert json.loads(after) == {
        "X-API-Key": API_KEY_SECRET,
        "X-Trace": TRACE_VALUE,
    }, after


# --- Shipped behaviours the guard must not break -------------------------------------
async def test_explicit_null_still_clears_the_column(auth_client):
    """``None`` is a documented clear, not "no change supplied" (#135).

    Reinterpreting an explicit null as a withheld value would make every
    nullable clear a silent no-op — ``test_issue135_explicit_null_patch_422``
    calls over-rejecting those "a silent regression of the documented
    convention". Only a masked value *inside a dict* means "no change".
    """
    monitor = await _create_monitor(auth_client, "Clears", LIVE_HEADERS)
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"request_headers_json": None}
    )
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # The owner is a human writer and submitted the field, so it is echoed.
    assert body["request_headers_json"] is None, body
    assert await _stored_headers("Clears") is None
    # The empty string means the same thing and must keep doing so.
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"request_headers_json": ""}
    )
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text
    assert await _stored_headers("Clears") == ""


async def test_fully_revealed_document_round_trips_every_credential(auth_client):
    """No over-preservation: a human writer's own values still land verbatim.

    A fix that treated *any* dict as potentially masked would drop a real
    rotation. The owner reads the live values (``can_reveal_credentials`` is
    true for a human writer) and PATCHes them straight back — every credential
    must survive, and the response must echo them, because that is the
    rotation surface #70 pins.
    """
    monitor = await _create_monitor(auth_client, "Revealed", LIVE_HEADERS)
    read = await _masked_read(auth_client, monitor["id"])
    assert json.loads(read["request_headers_json"]) == LIVE_HEADERS, read

    resp = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}",
        json={"request_headers_json": read["request_headers_json"]},
    )
    _assert_reached_app(resp)
    assert resp.status_code == 200, resp.text
    assert json.loads(resp.json()["request_headers_json"]) == LIVE_HEADERS, resp.text
    after = await _stored_headers("Revealed")
    assert json.loads(after) == LIVE_HEADERS, after
    # Nothing was withheld, so nothing was masked: the sentinel appears nowhere.
    assert MASK not in after, after
    # Unchanged content records no revision (the history stays a change log).
    assert await _revisions(auth_client, monitor["id"]) == [1]


async def test_bare_mask_is_still_rejected_not_stored(auth_client):
    """A *bare* sentinel is not a header document and stays a 422.

    ``redact_headers_json`` masks a corrupt row **whole**, returning the bare
    string ``********`` rather than a JSON object. That shape cannot be
    submitted back: ``_valid_headers_json`` rejects it before any guard runs.
    The defensive parse inside the guard must not swallow it into a silent
    store — #228 rules the same way for the config vector
    (``test_snapshot_payload_bare_mask_is_rejected_not_stored``).
    """
    monitor = await _create_monitor(auth_client, "Bare", LIVE_HEADERS)
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"request_headers_json": MASK}
    )
    _assert_reached_app(resp)
    assert resp.status_code == 422, resp.text
    assert await _stored_headers("Bare") == json.dumps(LIVE_HEADERS)


# --- The create site: nothing to preserve from ---------------------------------------
async def test_create_rejects_a_submitted_sentinel(auth_client):
    """``POST`` has no stored row, so a sentinel there cannot mean "no change".

    Storing it would give the new monitor a literal star as its credential:
    every check fails 401/403 with no visible cause, which is unrecoverable in
    a way a 422 naming the withheld keys is not. This also pins the guard to
    *both* write sites — a fix applied only to ``PATCH`` passes every test
    above and fails here.
    """
    resp = await auth_client.post(
        MONITORS,
        json={
            "name": "Created Masked",
            "url": "https://masked.test.io/health",
            "request_headers_json": json.dumps(
                {"X-API-Key": MASK, "X-Trace": TRACE_VALUE}
            ),
        },
    )
    _assert_reached_app(resp)
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    # The keys are named so the caller can act; no value is quoted (keys are
    # already public by policy — the mask keeps them deliberately).
    assert "X-API-Key" in detail, detail
    assert API_KEY_SECRET not in resp.text, resp.text

    listing = await auth_client.get(MONITORS)
    _assert_reached_app(listing)
    assert [row["name"] for row in listing.json()] == [] or all(
        row["name"] != "Created Masked" for row in listing.json()
    ), listing.text

    # Control: the same body with real values still creates, so the rejection is
    # about the sentinel and not about the endpoint.
    created = await _create_monitor(
        auth_client, "Created Real", {"X-API-Key": API_KEY_SECRET, "X-Trace": TRACE_VALUE}
    )
    assert json.loads(created["request_headers_json"]) == LIVE_HEADERS, created


async def test_create_by_api_key_with_real_headers_still_works(auth_client):
    """The guard is sentinel-specific: a key creating a monitor is unaffected.

    #70 pins that a key's create echoes the *masked* map while storing the real
    values. A guard that rejected every key-submitted header document — or one
    that rejected any body it could not "preserve" — would break that.
    """
    key = await _create_key(auth_client, "Key 380 create", ["read", "write"])
    keyed = _keyed_client(key["key"])
    try:
        resp = await keyed.post(
            MONITORS,
            json={
                "name": "ByKey380",
                "url": "https://bykey380.test.io/health",
                "request_headers_json": json.dumps(LIVE_HEADERS),
            },
        )
        _assert_reached_app(resp)
    finally:
        await keyed.aclose()

    assert resp.status_code == 201, resp.text
    # The key is never shown what it just wrote (#70/#227).
    assert API_KEY_SECRET not in resp.text, resp.text
    assert await _stored_headers("ByKey380") == json.dumps(LIVE_HEADERS)
