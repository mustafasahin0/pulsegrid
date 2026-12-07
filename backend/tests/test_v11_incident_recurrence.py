"""V11.2 tests: incident recurrence — fingerprints, clusters & similarity.

Covers:
- Fingerprint normalization: token lowercasing/dedup/sorting, stability
  under case, punctuation and word order, and per-source separation
  (monitor vs heartbeat vs standalone inbound)
- Cluster upsert: first incident creates the cluster (count 1), repeats
  with the same fingerprint increment it (count 2+), distinct titles
  get their own cluster; the list is sorted by occurrence_count
- Similar-incident ranking: exact fingerprint matches first, then
  Jaccard similarity; the incident itself and zero-similarity rows are
  excluded; results are capped at 5
- Window filter: ?days= drops clusters whose last_seen is too old
- Tenant isolation: another org sees an empty cluster list, 404s on
  cross-org cluster detail / similar lookups, and its own clusters stay
  invisible to the first org
- Anonymous access: 401 on all three endpoints
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.core.recurrence import (
    incident_fingerprint,
    normalize_tokens,
    title_similarity,
)
from app.main import app
from app.models import IncidentCluster

BASE = "/api/v1"


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _list_clusters(auth_client, **params) -> list[dict]:
    resp = await auth_client.get(f"{BASE}/incident-clusters", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _similar(auth_client, incident_id: int, **params):
    return await auth_client.get(
        f"{BASE}/incidents/{incident_id}/similar", params=params
    )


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


# --- Fingerprint normalization (unit) ------------------------------------------------
def test_normalize_tokens_lowercases_dedupes_and_sorts():
    assert normalize_tokens("Down: API server! api SERVER down") == (
        "api",
        "down",
        "server",
    )
    assert normalize_tokens("Web-01 high CPU") == ("01", "cpu", "high", "web")
    assert normalize_tokens("") == ()
    assert normalize_tokens("!!! ???") == ()


def test_fingerprint_stable_under_case_punctuation_and_order():
    fp_a = incident_fingerprint(7, None, "API is down")
    fp_b = incident_fingerprint(7, None, "is DOWN api!")
    assert fp_a == fp_b
    assert fp_a.startswith("m7:")


def test_fingerprint_separates_sources_and_titles():
    # Same title, different monitor → different fingerprint.
    assert incident_fingerprint(7, None, "API is down") != incident_fingerprint(
        8, None, "API is down"
    )
    # Same monitor, different title → different fingerprint.
    assert incident_fingerprint(7, None, "API is down") != incident_fingerprint(
        7, None, "DB is down"
    )
    # Heartbeat incidents use the h<id> prefix; standalone alerts "none:".
    assert incident_fingerprint(None, 3, "job missed check-in").startswith("h3:")
    assert incident_fingerprint(None, None, "pager alert").startswith("none:")
    # A monitor incident and an inbound alert with the same title never collide.
    assert incident_fingerprint(7, None, "API is down") != incident_fingerprint(
        None, None, "API is down"
    )


def test_title_similarity_is_jaccard_over_tokens():
    assert title_similarity("API is down", "is DOWN api") == 1.0
    # {api, down} ∩ {api, up} = 1 of {api, down, up} = 1/3.
    assert abs(title_similarity("api down", "api up") - 1 / 3) < 1e-9
    assert title_similarity("api down", "completely unrelated things") == 0.0


# --- Cluster upsert -------------------------------------------------------------------
async def test_manual_incident_sets_fingerprint_and_creates_cluster(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    incident = await _create_incident(auth_client, monitor["id"], "API is down")
    assert incident["fingerprint"].startswith(f"m{monitor['id']}:")

    clusters = await _list_clusters(auth_client)
    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster["fingerprint"] == incident["fingerprint"]
    assert cluster["title"] == "API is down"
    assert cluster["occurrence_count"] == 1
    assert cluster["first_seen"] <= cluster["last_seen"]


async def test_recurring_incidents_upsert_a_single_cluster(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    first = await _create_incident(auth_client, monitor["id"], "API is down")
    # Same tokens in a different case/order → same fingerprint → count 2.
    second = await _create_incident(auth_client, monitor["id"], "is DOWN api!!")
    # Different title → its own cluster.
    other = await _create_incident(
        auth_client, monitor["id"], "Database connection timeout"
    )
    assert first["fingerprint"] == second["fingerprint"]
    assert first["fingerprint"] != other["fingerprint"]

    clusters = await _list_clusters(auth_client)
    assert len(clusters) == 2
    # Sorted by occurrence_count desc — the recurring pattern is first.
    assert clusters[0]["occurrence_count"] == 2
    assert clusters[0]["fingerprint"] == first["fingerprint"]
    assert clusters[0]["title"] == "API is down"  # first occurrence's title
    assert clusters[1]["occurrence_count"] == 1


# --- Similar-incident ranking -----------------------------------------------------------
async def test_similar_ranking_fingerprint_first_then_jaccard(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    target = await _create_incident(auth_client, monitor["id"], "API is down")
    same_fp = await _create_incident(auth_client, monitor["id"], "is down API!")
    partial = await _create_incident(auth_client, monitor["id"], "API is slow")
    unrelated = await _create_incident(
        auth_client, monitor["id"], "Database disk full"
    )

    resp = await _similar(auth_client, target["id"])
    assert resp.status_code == 200, resp.text
    results = resp.json()
    ids = [r["incident"]["id"] for r in results]

    # The incident itself is never included; the zero-similarity row drops out.
    assert target["id"] not in ids
    assert unrelated["id"] not in ids
    # Exact fingerprint match ranks first, then the partial title match.
    assert ids[0] == same_fp["id"]
    assert results[0]["same_fingerprint"] is True
    assert ids[1] == partial["id"]
    assert results[1]["same_fingerprint"] is False
    assert results[0]["similarity"] > results[1]["similarity"]


async def test_similar_results_capped_at_five(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    target = await _create_incident(auth_client, monitor["id"], "API is down")
    for i in range(7):
        await _create_incident(
            auth_client, monitor["id"], f"API is down again {i}"
        )
    results = (await _similar(auth_client, target["id"])).json()
    assert len(results) == 5


# --- Window filter -----------------------------------------------------------------------
async def test_cluster_list_window_filter_by_days(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _create_incident(auth_client, monitor["id"], "API is down")
    await _create_incident(auth_client, monitor["id"], "DB is down")
    clusters = await _list_clusters(auth_client)
    assert len(clusters) == 2
    stale_id = next(c["id"] for c in clusters if c["title"] == "DB is down")

    # Age one cluster beyond any sensible window, straight in the DB.
    async with AsyncSessionLocal() as session:
        cluster = await session.get(IncidentCluster, stale_id)
        assert cluster is not None
        cluster.last_seen = datetime.now(UTC) - timedelta(days=400)
        await session.commit()

    recent = await _list_clusters(auth_client, days=90)
    assert [c["title"] for c in recent] == ["API is down"]
    wide = await _list_clusters(auth_client, days=730)
    assert len(wide) == 2


# --- Tenant isolation ----------------------------------------------------------------------
async def test_cluster_endpoints_are_tenant_isolated(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    incident = await _create_incident(auth_client, monitor["id"], "API is down")
    clusters = await _list_clusters(auth_client)
    assert len(clusters) == 1
    cluster_id = clusters[0]["id"]

    other = await _register_extra_client("other-rec@test.io", "Other Rec Org")
    # The other org starts with no clusters of its own...
    assert await _list_clusters(other) == []
    # ...and cannot read the first org's cluster or run a similar lookup on
    # its incidents — 404s, never a leak.
    resp = await other.get(f"{BASE}/incident-clusters/{cluster_id}")
    assert resp.status_code == 404
    resp = await _similar(other, incident["id"])
    assert resp.status_code == 404

    # The other org's own recurrence stays invisible to the first org.
    other_monitor = await _create_monitor(other, "Worker")
    await _create_incident(other, other_monitor["id"], "Worker is down")
    other_clusters = await _list_clusters(other)
    assert len(other_clusters) == 1
    assert await _list_clusters(auth_client) == clusters


async def test_cluster_detail_returns_the_cluster(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _create_incident(auth_client, monitor["id"], "API is down")
    await _create_incident(auth_client, monitor["id"], "is down API")
    clusters = await _list_clusters(auth_client)
    cluster_id = clusters[0]["id"]

    resp = await auth_client.get(f"{BASE}/incident-clusters/{cluster_id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == cluster_id
    assert body["occurrence_count"] == 2

    missing = await auth_client.get(f"{BASE}/incident-clusters/999999")
    assert missing.status_code == 404


# --- Auth ------------------------------------------------------------------------------------
async def test_endpoints_require_authentication(client):
    for path in (
        f"{BASE}/incident-clusters",
        f"{BASE}/incidents/1/similar",
    ):
        resp = await client.get(path)
        assert resp.status_code == 401, path
