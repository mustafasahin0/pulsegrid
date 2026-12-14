"""Issue #205: revision restore must not convert an agent-assigned monitor to DNS.

``restore_revision`` re-applies a snapshot field by field and leaves every
field the snapshot does not carry UNTOUCHED. ``probe_agent_id`` only joined
``MONITOR_CONFIG_FIELDS`` in V16.2 (commit 26c3f1a), so a snapshot written by
an older release has no such key at all: restoring one of those legacy
snapshots flips ``monitor_type`` to ``dns`` while the monitor's stored agent
assignment survives — the exact effective (dns, assigned) pair that create
(``MonitorCreateRequest``) and PATCH (``monitors.update_monitor``) both reject
with a 422.

Nothing downstream checks such a row, so the failure is silent rather than
loud: the cloud worker skips agent-assigned monitors, ``/me/jobs`` carries no
``monitor_type`` filter, and the shipped agent runner refuses dns jobs — the
monitor is checked by nobody and posts a permanent false DOWN (plus incidents
and alerts) instead of the clean 422 PATCH returns for the identical end
state.

Fix: restore validates the *effective* (monitor_type, probe_agent_id) pair —
the same snapshot-or-stored fallback the SSRF guard already used — before
applying anything, and rejects it with the same 422 and message as the other
two write paths. The check runs ahead of the setattr loop and the commit, so a
rejected restore cannot half-apply.

Covers:
- Case A: a legacy dns snapshot (no ``probe_agent_id`` key) restored onto an
  http monitor WITH an agent → 422, and the row is completely unchanged
  (type, url, dns fields, assignment) with no new revision and no audit row
- Case B: the same legacy snapshot onto an UNASSIGNED monitor → 200, and the
  row really becomes dns with a null agent (the guard does not over-reach)
- Case C: a snapshot that DOES carry ``probe_agent_id`` alongside dns → 422
  as well, so the guard cannot be bypassed by key presence
- Parity: a modern snapshot carrying an explicit ``probe_agent_id: null`` is a
  legitimate clear — PATCH accepts that pair — and still restores to 200
- Control: an ordinary agent-assigned http restore is unaffected
"""
import json
from typing import Any

from httpx import AsyncClient

from app.core.database import AsyncSessionLocal
from app.models import MonitorRevision

MONITORS = "/api/v1/monitors"
DNS_TARGET = "example.com"

#: The message create and PATCH already return for this pair; restore must
#: not diverge from it.
DNS_AGENT_DETAIL = (
    "DNS monitors cannot be assigned to a probe agent "
    "(only http/tcp monitors can in V16)"
)

#: Sentinel for "the snapshot has no ``probe_agent_id`` key at all" — the
#: legacy shape, distinct from an explicit ``None``.
OMIT = object()


# --- Helpers ---------------------------------------------------------------------


async def _create_agent(auth_client: AsyncClient, name: str) -> dict:
    resp = await auth_client.post("/api/v1/probe-agents", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(
    auth_client: AsyncClient, name: str, **overrides
) -> dict:
    payload = {
        "name": name,
        "url": f"https://{name.lower().replace(' ', '-')}.test.io/health",
    }
    payload.update(overrides)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_monitor(auth_client: AsyncClient, monitor_id: int) -> dict:
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _revisions(auth_client: AsyncClient, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _revision_id(
    auth_client: AsyncClient, monitor_id: int, version: int
) -> int:
    for rev in await _revisions(auth_client, monitor_id):
        if rev["version"] == version:
            return rev["id"]
    raise AssertionError(f"monitor {monitor_id} has no revision v{version}")


async def _restore(auth_client: AsyncClient, monitor_id: int, rev_id: int):
    return await auth_client.post(f"{MONITORS}/{monitor_id}/revisions/{rev_id}/restore")


async def _restore_count(auth_client: AsyncClient) -> int:
    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "monitor.restore"}
    )
    assert resp.status_code == 200, resp.text
    return len(resp.json()["items"])


async def _stage_dns_snapshot(
    revision_id: int, *, agent_id: Any = OMIT
) -> None:
    """Rewrite a recorded snapshot into a dns one (as a stored row would be).

    ``agent_id`` selects how ``probe_agent_id`` appears in the snapshot,
    which is the whole point of the test:

    - ``OMIT`` (default) drops the key entirely — the shape every revision
      written before V16.2 has, and the only shape that can flip an
      agent-assigned monitor to dns without carrying the assignment.
    - an id keeps the key at that id (a dns snapshot that names an agent).
    - ``None`` keeps the key at ``None`` — PATCH reads an explicit null as
      "unassign", so restore has to agree.

    Mirrors ``tests/test_v16_agent_ssrf.py::_edit_snapshot_url``: no API
    path can produce these snapshots any more, which is exactly why the
    guard has to live in restore.
    """

    async with AsyncSessionLocal() as db:
        row = await db.get(MonitorRevision, revision_id)
        assert row is not None
        snapshot = dict(row.snapshot)
        snapshot["monitor_type"] = "dns"
        snapshot["url"] = DNS_TARGET
        snapshot["dns_record_type"] = "A"
        snapshot["dns_expected_value"] = None
        if agent_id is OMIT:
            snapshot.pop("probe_agent_id", None)
        else:
            snapshot["probe_agent_id"] = agent_id
        row.snapshot_json = json.dumps(snapshot)
        await db.commit()


async def _agent_assigned_monitor(
    auth_client: AsyncClient, name: str, agent_name: str
) -> tuple[dict, dict]:
    """An http monitor assigned to a fresh probe agent, with its v1 snapshot."""
    agent = await _create_agent(auth_client, agent_name)
    monitor = await _create_monitor(
        auth_client, name, probe_agent_id=agent["id"]
    )
    assert monitor["monitor_type"] == "http"
    assert monitor["probe_agent_id"] == agent["id"]
    return monitor, agent


# --- Case A: legacy dns snapshot onto an agent-assigned monitor -------------------


async def test_restore_legacy_dns_snapshot_onto_agent_monitor_rejected(
    auth_client,
):
    monitor, agent = await _agent_assigned_monitor(
        auth_client, "Assigned API", "Office runner"
    )
    before = await _get_monitor(auth_client, monitor["id"])
    rev_id = await _revision_id(auth_client, monitor["id"], 1)
    v1_snapshot = next(
        rev["snapshot"]
        for rev in await _revisions(auth_client, monitor["id"])
        if rev["version"] == 1
    )
    assert "probe_agent_id" in v1_snapshot, (
        "the v1 snapshot must carry the key before the legacy rewrite"
    )

    # Rewrite it to the pre-V16.2 shape: a dns target, no agent key.
    await _stage_dns_snapshot(rev_id)

    resp = await _restore(auth_client, monitor["id"], rev_id)
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == DNS_AGENT_DETAIL

    # The row is untouched — the guard runs before anything is applied.
    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]
    assert after["url"] == before["url"]
    assert after["dns_record_type"] == before["dns_record_type"]
    assert after["dns_expected_value"] == before["dns_expected_value"]
    # And the rejected restore wrote nothing: no new revision, no audit row.
    assert len(await _revisions(auth_client, monitor["id"])) == 1
    assert await _restore_count(auth_client) == 0


# --- Case B: the same snapshot onto an unassigned monitor -------------------------


async def test_restore_legacy_dns_snapshot_onto_unassigned_monitor_succeeds(
    auth_client,
):
    monitor = await _create_monitor(auth_client, "Cloud API")
    assert monitor["probe_agent_id"] is None
    rev_id = await _revision_id(auth_client, monitor["id"], 1)
    await _stage_dns_snapshot(rev_id)

    resp = await _restore(auth_client, monitor["id"], rev_id)
    assert resp.status_code == 200, resp.text

    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "dns"
    assert after["probe_agent_id"] is None
    assert after["url"] == DNS_TARGET
    revisions = await _revisions(auth_client, monitor["id"])
    assert [r["version"] for r in revisions] == [2, 1]
    assert revisions[0]["change_summary"] == "Restored from v1"
    assert await _restore_count(auth_client) == 1


# --- Case C: a snapshot that DOES carry the agent key ------------------------------


async def test_restore_dns_snapshot_carrying_agent_key_rejected(auth_client):
    monitor, agent = await _agent_assigned_monitor(
        auth_client, "Assigned API 2", "Second runner"
    )
    rev_id = await _revision_id(auth_client, monitor["id"], 1)
    await _stage_dns_snapshot(rev_id, agent_id=agent["id"])

    resp = await _restore(auth_client, monitor["id"], rev_id)
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == DNS_AGENT_DETAIL

    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]
    assert len(await _revisions(auth_client, monitor["id"])) == 1
    assert await _restore_count(auth_client) == 0


# --- Parity with PATCH: an explicit null agent is a legal clear -------------------


async def test_restore_dns_snapshot_with_cleared_agent_succeeds(auth_client):
    """A dns snapshot whose ``probe_agent_id`` is explicitly null still restores.

    Built entirely through the API so the snapshot is a real one: switch an
    agent-assigned http monitor to dns (PATCH accepts ``probe_agent_id:
    null`` as an unassign), switch it back, then restore the dns revision.
    Restore must agree with PATCH here or the guard would reject a
    configuration the API itself can produce.
    """
    monitor, agent = await _agent_assigned_monitor(
        auth_client, "Assigned API 3", "Third runner"
    )

    patched = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}",
        json={
            "monitor_type": "dns",
            "url": DNS_TARGET,
            "probe_agent_id": None,
        },
    )
    assert patched.status_code == 200, patched.text
    dns_revisions = await _revisions(auth_client, monitor["id"])
    dns_revision = next(
        rev["id"] for rev in dns_revisions if rev["version"] == 2
    )
    assert dns_revisions[0]["snapshot"]["probe_agent_id"] is None

    # Back to http + assigned, so the restore below would otherwise have a
    # live agent assignment to collide with.
    back = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}",
        json={
            "monitor_type": "http",
            "url": f"https://{monitor['name'].lower()}.test.io/health",
            "probe_agent_id": agent["id"],
        },
    )
    assert back.status_code == 200, back.text

    resp = await _restore(auth_client, monitor["id"], dns_revision)
    assert resp.status_code == 200, resp.text
    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "dns"
    assert after["probe_agent_id"] is None


# --- Control: the ordinary agent-assigned restore path is unaffected ---------------


async def test_restore_http_snapshot_onto_agent_monitor_still_succeeds(
    auth_client,
):
    monitor, agent = await _agent_assigned_monitor(
        auth_client, "Assigned API 4", "Fourth runner"
    )
    patched = await auth_client.patch(
        f"{MONITORS}/{monitor['id']}", json={"interval_seconds": 300}
    )
    assert patched.status_code == 200, patched.text
    v1 = await _revision_id(auth_client, monitor["id"], 1)

    resp = await _restore(auth_client, monitor["id"], v1)
    assert resp.status_code == 200, resp.text
    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]
    assert after["interval_seconds"] == 60
