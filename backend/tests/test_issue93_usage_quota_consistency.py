"""Regression tests for #93: usage quotas diverged from the enforced limit.

Issue text: registration creates the org with ``plan="free"`` and
``max_monitors=3`` (auth.py), and monitor creation enforces that column
(monitors.py) — but the usage summary read a separate auto-provisioned
``org_quotas`` row whose hardcoded defaults were ``plan_tier="pro"`` /
``max_monitors=50``. A fresh free org was therefore told it was on the pro
tier with a 50-monitor limit, right up until the 4th monitor creation failed
with an upgrade-plan error. ``PATCH /usage/quotas`` additionally let tenant
admins write ``plan_tier`` and the limits on that row — fields no
enforcement ever read — reintroducing the tenant-writable plan fields #61
made billing-owned.

The fix makes ``Organization.plan`` / ``Organization.max_monitors`` — the
columns enforcement already reads — the single source of truth:

* ``GET /usage/summary`` derives ``plan_tier`` and the monitors limit from
  the org row (same values both enforcement points check).
* ``PATCH /usage/quotas`` rejects ``plan_tier`` / ``max_monitors`` (422 via
  ``extra="forbid"``, the #61 pattern); only the informational metering
  limits (members / webhooks / status subscribers) stay tenant-writable.
* The dead ``org_quotas`` mirror columns are dropped (migration 0054).

The tests below are derived from the issue's reproduction chain and its two
requested regression assertions:

1. A freshly registered org's summary monitor limit equals the limit monitor
   creation actually enforces (and the summary plan tier equals the org's).
2. ``PATCH /usage/quotas`` is rejected for the billing-owned fields, so a
   tenant caller cannot move the displayed-or-enforced plan/monitor limits.
"""

SUMMARY = "/api/v1/usage/summary"
QUOTAS = "/api/v1/usage/quotas"


def _resource(summary: dict, name: str) -> dict:
    return next(r for r in summary["resources"] if r["resource"] == name)


async def _create_monitor(auth_client, name: str):
    return await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": f"https://{name}.test.io/health"},
    )


async def test_fresh_org_summary_matches_enforced_monitor_limit(auth_client):
    """Issue #93 regression 1: the summary must not contradict the org row
    it meters — for a freshly registered org the displayed plan tier and
    monitors limit are exactly the ones creation enforces."""
    # Registration creates the org as plan=free / max_monitors=3 (auth.py).
    org = (await auth_client.get("/api/v1/orgs/current")).json()
    assert org["plan"] == "free"
    assert org["max_monitors"] == 3

    summary = (await auth_client.get(SUMMARY)).json()
    assert summary["plan_tier"] == org["plan"]
    monitors = _resource(summary, "monitors")
    assert monitors["limit"] == org["max_monitors"]
    assert monitors["used"] == 0
    assert monitors["utilization_pct"] == 0.0

    # Enforcement: the first three creates succeed, the fourth is rejected
    # at exactly the limit the summary advertised.
    for i in range(3):
        resp = await _create_monitor(auth_client, f"m{i}")
        assert resp.status_code == 201, resp.text
    fourth = await _create_monitor(auth_client, "overflow")
    assert fourth.status_code == 400
    assert f"max {org['max_monitors']}" in fourth.json()["detail"]

    # The summary now agrees with the enforced state: full and saturated.
    summary = (await auth_client.get(SUMMARY)).json()
    assert _resource(summary, "monitors") == {
        "resource": "monitors",
        "used": 3,
        "limit": 3,
        "utilization_pct": 100.0,
    }


async def test_config_import_enforces_the_same_displayed_limit(auth_client):
    """Issue #93 regression 1b: the second enforcement point named in the
    issue (config import) stops at the same limit the summary displays."""
    summary = (await auth_client.get(SUMMARY)).json()
    limit = _resource(summary, "monitors")["limit"]

    resp = await auth_client.post(
        "/api/v1/config/import",
        json={
            "name": "overflow-doc",
            "dry_run": False,
            "monitors": [
                {"name": f"M{i}", "url": f"https://m{i}.test.io/health"}
                for i in range(limit + 2)
            ],
            "slos": [],
        },
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["monitors_created"] == limit
    errors = [item for item in result["items"] if item["action"] == "error"]
    assert len(errors) == 2
    assert all(f"max {limit}" in item["detail"] for item in errors)


async def test_patch_quotas_rejects_billing_owned_fields(auth_client):
    """Issue #93 regression 2: a tenant caller cannot change the plan tier
    or the enforced monitor limit through PATCH /usage/quotas (#61 made
    them billing-owned); the informational metering limits stay writable
    and consistent."""
    # Provision the quotas row first (auto-provisioning on first read).
    assert (await auth_client.get(SUMMARY)).status_code == 200

    for payload in (
        {"plan_tier": "enterprise"},
        {"max_monitors": 100},
        {"plan_tier": "pro", "max_monitors": 50},
    ):
        resp = await auth_client.patch(QUOTAS, json=payload)
        assert resp.status_code == 422, payload

    # The org row — and therefore both the display and the enforcement —
    # is untouched by the rejected attempts.
    summary = (await auth_client.get(SUMMARY)).json()
    assert summary["plan_tier"] == "free"
    assert _resource(summary, "monitors")["limit"] == 3

    # The informational metering limits remain tenant-writable and stay
    # consistent: patch one, the summary reports the new limit.
    patched = await auth_client.patch(QUOTAS, json={"max_members": 7})
    assert patched.status_code == 200, patched.text
    summary = (await auth_client.get(SUMMARY)).json()
    assert _resource(summary, "members")["limit"] == 7

    # ...and a mixed payload still cannot smuggle a billing-owned field.
    resp = await auth_client.patch(
        QUOTAS, json={"max_members": 9, "plan_tier": "scale"}
    )
    assert resp.status_code == 422
