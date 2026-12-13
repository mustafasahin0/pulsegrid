"""Issue #157: config import must not convert an agent-assigned monitor to DNS.

The import update path matches an existing monitor by name and setattr-applies
the spec values, including ``monitor_type``. ``ConfigMonitorImport`` carries no
probe-agent field, so a ``dns`` spec matching a stored agent-assigned monitor
would commit ``monitor_type=dns`` with ``probe_agent_id`` left set — the exact
effective (dns, assigned) pair the create schema and the monitors PATCH
endpoint (422) both reject. Nothing in the system checks such a row: the cloud
worker skips agent-assigned monitors, ``/me/jobs`` has no type filter, and the
agent runner refuses dns — so the monitor is checked by nobody and posts a
permanent false-DOWN every interval instead of the 422 the PATCH path returns
for the identical end state.

Fix: the update branch validates the effective (imported type, stored agent)
pair exactly like the PATCH endpoint and reports the spec as a per-item
``error`` — the row stays unchanged, no revision is recorded for it, and the
rest of the payload still applies.

Covers:
- apply: dns spec for an EXISTING AGENT-ASSIGNED monitor → per-item error,
  row unchanged (type http, assignment preserved), no new revision
- dry run: the same spec previews as an error item (plan mirrors apply)
- control: the same dns spec for an UNASSIGNED monitor updates it to dns
  (the guard does not over-reach)
- an error item never blocks the rest of the payload
"""
from httpx import AsyncClient

IMPORT = "/api/v1/config/import"


# --- Helpers ---------------------------------------------------------------------


async def _create_agent(auth_client: AsyncClient, name: str = "Office runner") -> dict:
    resp = await auth_client.post("/api/v1/probe-agents", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client: AsyncClient, name: str, **overrides) -> dict:
    payload = {
        "name": name,
        "url": f"https://{name.lower().replace(' ', '-')}.test.io/health",
    }
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_monitor(auth_client: AsyncClient, monitor_id: int) -> dict:
    resp = await auth_client.get(f"/api/v1/monitors/{monitor_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _revisions(auth_client: AsyncClient, monitor_id: int) -> list[dict]:
    resp = await auth_client.get(f"/api/v1/monitors/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _dns_spec(name: str) -> dict:
    """An import spec converting ``name`` to a cloud-resolved DNS monitor."""
    return {"name": name, "url": "example.com", "monitor_type": "dns"}


async def _import_cfg(auth_client: AsyncClient, payload: dict) -> dict:
    resp = await auth_client.post(IMPORT, json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- The bug: apply converts an agent-assigned monitor to DNS --------------------


async def test_apply_dns_spec_for_agent_monitor_is_error_row_unchanged(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, "Assigned API", probe_agent_id=agent["id"]
    )
    assert monitor["monitor_type"] == "http"
    assert monitor["probe_agent_id"] == agent["id"]
    revisions_before = await _revisions(auth_client, monitor["id"])

    result = await _import_cfg(
        auth_client,
        {
            "name": "issue157-doc",
            "dry_run": False,
            "monitors": [_dns_spec(monitor["name"])],
        },
    )

    # The spec is reported as a per-item error, not applied.
    assert result["monitors_updated"] == 0
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["kind"] == "monitor"
    assert item["action"] == "error"
    assert "probe agent" in item["detail"].lower()

    # The stored row is untouched: still http, still agent-assigned.
    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]

    # No revision for the rejected conversion (#144 timeline stays clean).
    assert await _revisions(auth_client, monitor["id"]) == revisions_before


async def test_dry_run_dns_spec_for_agent_monitor_previews_error(auth_client):
    agent = await _create_agent(auth_client)
    monitor = await _create_monitor(
        auth_client, "Assigned API", probe_agent_id=agent["id"]
    )

    result = await _import_cfg(
        auth_client,
        {
            "name": "issue157-doc",
            "dry_run": True,
            "monitors": [_dns_spec(monitor["name"])],
        },
    )

    # The dry-run plan mirrors the apply: error item, nothing written.
    assert result["dry_run"] is True
    assert result["monitors_updated"] == 0
    assert result["items"][0]["action"] == "error"
    assert "probe agent" in result["items"][0]["detail"].lower()

    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]


# --- Control: the guard must not over-reach --------------------------------------


async def test_dns_spec_for_unassigned_monitor_updates(auth_client):
    monitor = await _create_monitor(auth_client, "Plain Cloud")
    assert monitor["monitor_type"] == "http"
    assert monitor["probe_agent_id"] is None

    result = await _import_cfg(
        auth_client,
        {
            "name": "issue157-doc",
            "dry_run": False,
            "monitors": [_dns_spec(monitor["name"])],
        },
    )

    assert result["monitors_updated"] == 1
    assert result["items"][0]["action"] == "update"

    after = await _get_monitor(auth_client, monitor["id"])
    assert after["monitor_type"] == "dns"
    assert after["probe_agent_id"] is None


async def test_error_item_does_not_block_rest_of_payload(auth_client):
    agent = await _create_agent(auth_client)
    assigned = await _create_monitor(
        auth_client, "Assigned API", probe_agent_id=agent["id"]
    )

    result = await _import_cfg(
        auth_client,
        {
            "name": "issue157-doc",
            "dry_run": False,
            "monitors": [
                _dns_spec(assigned["name"]),
                {"name": "Fresh DNS", "url": "fresh.example.com", "monitor_type": "dns"},
            ],
        },
    )

    actions = {item["name"]: item["action"] for item in result["items"]}
    assert actions[assigned["name"]] == "error"
    assert actions["Fresh DNS"] == "create"
    assert result["monitors_created"] == 1

    after = await _get_monitor(auth_client, assigned["id"])
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]
