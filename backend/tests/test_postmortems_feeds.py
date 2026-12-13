"""V4.4 tests: postmortem CRUD & audit, Markdown export, the public RSS 2.0
feed, and published postmortems on the public status page payload."""
import itertools
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

# Issue #180: monitor names are unique per org now, and several tests here
# create more than one monitor — hand each call a distinct default name.
_MONITOR_NAMES = itertools.count(1)


async def _create_monitor(client, name=None, url="https://example.com"):
    if name is None:
        name = f"Website {next(_MONITOR_NAMES)}"
    resp = await client.post("/api/v1/monitors", json={"name": name, "url": url})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _resolved_incident(client, title="Database outage", severity="critical"):
    """Create an incident and resolve it (postmortems target resolved ones)."""
    monitor = await _create_monitor(client)
    created = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": title, "severity": severity},
    )
    assert created.status_code == 201, created.text
    incident = created.json()
    resolved = await client.patch(
        f"/api/v1/incidents/{incident['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200, resolved.text
    return incident


SAMPLE_ITEMS = [
    {"title": "Add read replicas", "owner": "dana", "done": True},
    {"title": "Write runbook"},  # no owner, done defaults to False
]


# --- CRUD & published_at lifecycle ---------------------------------------------------
async def test_postmortem_crud_roundtrip(auth_client):
    incident = await _resolved_incident(auth_client)
    incident_id = incident["id"]

    created = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem",
        json={
            "summary": "Primary DB failed over after disk exhaustion.",
            "root_cause": "WAL growth filled the volume; no alerting on disk usage.",
            "impact": "Checkout degraded for ~40 minutes.",
            "action_items": SAMPLE_ITEMS,
            "is_public": False,
        },
    )
    assert created.status_code == 200, created.text
    pm = created.json()
    assert pm["incident_id"] == incident_id
    assert pm["summary"].startswith("Primary DB failed over")
    assert pm["root_cause"] and pm["impact"]
    assert pm["is_public"] is False
    assert pm["published_at"] is None  # internal — nothing published yet
    assert pm["action_items"] == [
        {"title": "Add read replicas", "owner": "dana", "done": True},
        {"title": "Write runbook", "owner": None, "done": False},
    ]

    # GET returns the same row.
    fetched = await auth_client.get(f"/api/v1/incidents/{incident_id}/postmortem")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == pm["id"]
    assert fetched.json()["action_items"] == pm["action_items"]

    # Second PUT updates the same row (upsert) and publishes it.
    updated = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem",
        json={"summary": "Updated summary.", "is_public": True},
    )
    assert updated.status_code == 200
    pm2 = updated.json()
    assert pm2["id"] == pm["id"]  # same row, not a second postmortem
    assert pm2["summary"] == "Updated summary."
    assert pm2["is_public"] is True
    assert pm2["published_at"] is not None

    # Un-publishing keeps the original publish timestamp.
    hidden = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem",
        json={"summary": "Updated summary.", "is_public": False},
    )
    assert hidden.status_code == 200
    assert hidden.json()["is_public"] is False
    assert hidden.json()["published_at"] == pm2["published_at"]


async def test_postmortem_audit_logged(auth_client):
    incident = await _resolved_incident(auth_client, title="Audited outage")
    incident_id = incident["id"]

    first = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem",
        json={"summary": "v1", "is_public": False},
    )
    assert first.status_code == 200
    second = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem",
        json={"summary": "v2", "is_public": True},
    )
    assert second.status_code == 200

    logs = await auth_client.get(
        "/api/v1/audit-logs", params={"resource_type": "postmortem"}
    )
    assert logs.status_code == 200
    actions = [item["action"] for item in logs.json()["items"]]
    assert "postmortem.create" in actions
    assert "postmortem.update" in actions
    entry = next(i for i in logs.json()["items"] if i["action"] == "postmortem.create")
    assert entry["metadata"]["incident_id"] == incident_id
    assert entry["resource_id"] == str(incident_id)


async def test_postmortem_not_found(auth_client):
    incident = await _resolved_incident(auth_client, title="No postmortem here")
    incident_id = incident["id"]

    missing = await auth_client.get(f"/api/v1/incidents/{incident_id}/postmortem")
    assert missing.status_code == 404

    missing_md = await auth_client.get(f"/api/v1/incidents/{incident_id}/postmortem.md")
    assert missing_md.status_code == 404

    ghost = await auth_client.put(
        "/api/v1/incidents/99999/postmortem", json={"summary": "x"}
    )
    assert ghost.status_code == 404


async def test_postmortem_validation_rejects_empty_item_title(auth_client):
    incident = await _resolved_incident(auth_client, title="Validation check")
    resp = await auth_client.put(
        f"/api/v1/incidents/{incident['id']}/postmortem",
        json={"action_items": [{"title": ""}]},
    )
    assert resp.status_code == 422


# --- Markdown export --------------------------------------------------------------------
async def test_postmortem_markdown_export(auth_client):
    incident = await _resolved_incident(auth_client, title="Checkout degradation")
    incident_id = incident["id"]
    await auth_client.post(
        f"/api/v1/incidents/{incident_id}/updates",
        json={"message": "Rolling back the migrator deploy."},
    )
    saved = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem",
        json={
            "summary": "Migrator locked the orders table.",
            "root_cause": "Missing lock_timeout on the migration.",
            "impact": "Checkout failed for 22 minutes.",
            "action_items": SAMPLE_ITEMS,
            "is_public": True,
        },
    )
    assert saved.status_code == 200

    resp = await auth_client.get(f"/api/v1/incidents/{incident_id}/postmortem.md")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/markdown")
    assert (
        resp.headers["content-disposition"]
        == f'attachment; filename="postmortem-{incident_id}.md"'
    )
    body = resp.text
    assert "# Postmortem: Checkout degradation" in body
    assert "## Summary" in body and "Migrator locked the orders table." in body
    assert "## Root cause" in body and "Missing lock_timeout" in body
    assert "## Impact" in body and "22 minutes" in body
    assert "## Timeline" in body
    assert "Rolling back the migrator deploy." in body  # incident update included
    assert "Monitor: Website" in body  # incident source label
    # Action items render as a checklist with owner suffixes.
    assert "- [x] Add read replicas — dana" in body
    assert "- [ ] Write runbook" in body
    assert "Visibility:** public" in body


# --- Public RSS 2.0 feed ------------------------------------------------------------------
async def test_rss_feed_valid_rss2_with_postmortems(auth_client, client):
    incident = await _resolved_incident(auth_client, title="Feed outage")
    published = await auth_client.put(
        f"/api/v1/incidents/{incident['id']}/postmortem",
        json={"summary": "Published summary.", "is_public": True},
    )
    assert published.status_code == 200
    pm_id = published.json()["id"]

    # A second, internal postmortem must NOT appear in the feed.
    other = await _resolved_incident(auth_client, title="Private outage")
    hidden = await auth_client.put(
        f"/api/v1/incidents/{other['id']}/postmortem",
        json={"summary": "Internal only.", "is_public": False},
    )
    assert hidden.status_code == 200

    # The feed is public — drop the auth header the fixture set on the client.
    client.headers.pop("Authorization", None)
    resp = await client.get("/api/v1/status/test-org/feed.xml")
    assert resp.status_code == 200
    assert "application/rss+xml" in resp.headers["content-type"]

    root = ET.fromstring(resp.content)
    assert root.tag == "rss"
    assert root.attrib["version"] == "2.0"
    channel = root.find("channel")
    assert channel is not None
    assert "Test Org" in (channel.findtext("title") or "")
    assert (channel.findtext("link") or "").endswith("/status/test-org")
    assert channel.findtext("language") == "en"

    items = channel.findall("item")
    titles = [item.findtext("title") or "" for item in items]
    # Incidents started within the 30-day window appear...
    assert any(t.startswith("Incident: ") for t in titles)
    # ...but only the published postmortem, exactly once.
    pm_titles = [t for t in titles if t.startswith("Postmortem: ")]
    assert pm_titles == ["Postmortem: Feed outage"]
    # The internal postmortem's summary never leaks (the incident itself is
    # still a feed item — only published postmortems are gated).
    descriptions = [item.findtext("description") or "" for item in items]
    assert not any("Internal only." in d for d in descriptions)

    pm_item = next(item for item in items if (item.findtext("title") or "").startswith("Postmortem:"))
    guid = pm_item.find("guid")
    assert guid is not None
    assert guid.text == f"pulsegrid:postmortem:{pm_id}"
    assert guid.attrib["isPermaLink"] == "false"
    # pubDate is a parseable RFC 822 timestamp.
    parsed = parsedate_to_datetime(pm_item.findtext("pubDate"))
    assert parsed is not None and parsed.tzinfo is not None


async def test_rss_feed_unknown_slug_404(client):
    resp = await client.get("/api/v1/status/nope/feed.xml")
    assert resp.status_code == 404


# --- Published postmortems on the public status page ------------------------------------
async def test_status_page_lists_published_postmortems_only(auth_client, client):
    incident = await _resolved_incident(auth_client, title="Public postmortem outage")
    published = await auth_client.put(
        f"/api/v1/incidents/{incident['id']}/postmortem",
        json={
            "summary": "What happened.",
            "root_cause": "Why it happened.",
            "impact": "Who was hurt.",
            "action_items": SAMPLE_ITEMS,
            "is_public": True,
        },
    )
    assert published.status_code == 200

    other = await _resolved_incident(auth_client, title="Internal postmortem outage")
    hidden = await auth_client.put(
        f"/api/v1/incidents/{other['id']}/postmortem",
        json={"summary": "Internal only.", "is_public": False},
    )
    assert hidden.status_code == 200

    resp = await client.get("/api/v1/status/test-org")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["postmortems"]) == 1
    pm = body["postmortems"][0]
    assert pm["incident_id"] == incident["id"]
    assert pm["incident_title"] == "Public postmortem outage"
    assert pm["severity"] == "critical"
    assert pm["summary"] == "What happened."
    assert pm["root_cause"] == "Why it happened."
    assert pm["impact"] == "Who was hurt."
    assert pm["action_items"] == [
        {"title": "Add read replicas", "owner": "dana", "done": True},
        {"title": "Write runbook", "owner": None, "done": False},
    ]
    assert pm["published_at"] is not None


async def test_status_page_postmortems_empty_by_default(auth_client, client):
    await _resolved_incident(auth_client, title="Nothing published")
    resp = await client.get("/api/v1/status/test-org")
    assert resp.status_code == 200
    assert resp.json()["postmortems"] == []
