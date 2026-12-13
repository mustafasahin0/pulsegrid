"""Issue #177 regression tests: PATCH /orgs/current must 422 on an explicit-null
or empty ``name``, not return a misleading 200 no-op.

The bug, as reported in the issue: ``PATCH /api/v1/orgs/current`` with
``{"name": null}`` returns **200 with the unchanged org** — and still commits an
``org.update`` audit row claiming ``fields=["name"]`` — instead of the 422 every
guarded PATCH schema in this codebase returns for an explicit null on a NOT NULL
column. ``Organization.name`` is a ``String(120)`` NOT NULL column, but
``OrgUpdateRequest.name`` was typed ``str | None`` with only ``max_length=120``:
no ``min_length`` and no ``_no_null_*`` validator. The handler then guards the
assignment with ``if body.name is not None``, so the null falls through to a
clean 200 that lies (the rename did not happen, yet the audit trail says it
did). The same schema line also accepted ``{"name": ""}``, blanking the org name
(rendered blank on the public status page and in report headers) while every
other name field in the API requires ``min_length=1``.

This is the *silent-ignore* failure mode of the explicit-null-PATCH class — the
same shape #156 fixed for probe agents / escalation policies (a clean 200 that
still writes a bogus audit row) and #133/#135 for the 500 / silent-data-loss
variants.

The fix mirrors the repo's own convention — ``ProbeAgentUpdateRequest`` (#156) /
``MonitorGroupPatchRequest`` (#133) add ``min_length=1`` plus a ``_no_null_*``
``model_validator`` to the request schema, 422ing the payload before the handler
runs. There is no global ``IntegrityError`` handler and none is added.

The nullable-field trap is load-bearing and must keep working: ``brand_color``,
``logo_url`` and ``announcement_banner`` are ``nullable=True`` columns whose
explicit null is the documented "clear this branding field" path (the handler
assigns them via ``model_fields_set``, not ``is not None``). A blanket
"reject every explicit null" on ``OrgUpdateRequest`` would be a silent
regression, so ``test_org_branding_null_still_clears`` pins it. ``name`` is the
only NOT NULL field on the schema, so it is the only one guarded.

Seed conventions follow ``test_api.py`` / ``test_issue156_*.py``.
"""

from app.core.database import AsyncSessionLocal
from app.models import Organization

ORG_CURRENT = "/api/v1/orgs/current"


# --- Helpers ---------------------------------------------------------------------


async def _snapshot(model, row_id: int) -> dict:
    """Every mapped column of a stored row, read straight from the ORM.

    Comparing the whole row (not a hand-picked subset) means a rejected
    patch cannot slip a collateral write past the assertion.
    """
    attrs = [a.key for a in model.__mapper__.column_attrs]
    async with AsyncSessionLocal() as db:
        row = await db.get(model, row_id)
        assert row is not None, f"{model.__name__} {row_id} vanished"
        return {name: getattr(row, name) for name in attrs}


async def _org_update_audit_count(auth_client) -> int:
    """Number of ``org.update`` audit rows recorded for the current org.

    The listing is org-scoped and the ``action`` filter is exact-match, so this
    counts only the audit rows this endpoint's own patches could have written.
    """
    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "org.update", "limit": 200}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["total"]


def _assert_422(resp, field: str) -> None:
    """The rejection must be a 422 that names the field that was rejected.

    Asserting the field appears in the body ties the 422 to *this* guard
    rather than to some unrelated schema error that happens to reject the
    payload. (A ``mode="after"`` model validator reports ``loc: ["body"]`` —
    the offending field only reaches the client inside the ``msg``; a field
    constraint such as ``min_length`` reports it inside ``loc``.)
    """
    assert resp.status_code == 422, f"{field} -> {resp.status_code}: {resp.text}"
    assert field in resp.text, f"{field} -> 422 but the body never names it: {resp.text}"


async def _current_org(auth_client) -> dict:
    resp = await auth_client.get(ORG_CURRENT)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- explicit null name: 422, not a 200 no-op -------------------------------------


async def test_org_name_explicit_null_422_and_row_and_audit_unchanged(auth_client):
    """``{"name": null}`` must 422 — the org row AND the audit trail stay put.

    The reported bug was a clean 200 that left the name unchanged *and* still
    committed an ``org.update`` row with ``fields=["name"]``. Both halves are
    pinned: the row snapshot proves no silent write, and the audit count proves
    no bogus audit row is created for the rejected no-op.
    """
    me = await _current_org(auth_client)
    org_id = me["id"]

    before_row = await _snapshot(Organization, org_id)
    before_audit = await _org_update_audit_count(auth_client)

    resp = await auth_client.patch(ORG_CURRENT, json={"name": None})
    _assert_422(resp, "name")

    assert await _snapshot(Organization, org_id) == before_row, (
        "name=null wrote to the org row"
    )
    assert await _org_update_audit_count(auth_client) == before_audit, (
        "a rejected name=null must not write an org.update audit row"
    )
    # Explicitly: the value the client thinks it renamed is still the old one.
    assert (await _current_org(auth_client))["name"] == me["name"]


async def test_org_name_empty_string_422_and_row_unchanged(auth_client):
    """``{"name": ""}`` must 422 (``min_length=1``) — it must not blank the org.

    An empty name renders blank on the public status page and in report headers;
    every other name field in the API requires ``min_length=1``.
    """
    me = await _current_org(auth_client)
    org_id = me["id"]
    before_row = await _snapshot(Organization, org_id)

    resp = await auth_client.patch(ORG_CURRENT, json={"name": ""})
    _assert_422(resp, "name")

    assert await _snapshot(Organization, org_id) == before_row, (
        'name="" wrote to the org row'
    )
    assert (await _current_org(auth_client))["name"] == me["name"]


# --- omitted name: the documented no-op must survive ------------------------------


async def test_org_empty_patch_still_noop_200(auth_client):
    """Omitted fields must keep the documented empty-body no-op convention.

    The guards only fire on a field that is *present and invalid*
    (``model_fields_set``), so a bare ``{}`` must not start 422ing — the
    mutation guard against ``if self.name is None`` without the
    ``model_fields_set`` check.
    """
    me = await _current_org(auth_client)
    org_id = me["id"]
    before_row = await _snapshot(Organization, org_id)

    resp = await auth_client.patch(ORG_CURRENT, json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == me["name"]
    assert await _snapshot(Organization, org_id) == before_row


# --- control: a valid rename must still work -------------------------------------


async def test_org_valid_rename_still_works(auth_client):
    """Control: a populated name must still apply (the guards did not over-reject).

    Proves the new guards did not accidentally reject a real value — the failure
    mode where a validator lists the wrong attribute name and the field is
    skipped, or ``min_length`` is applied to the omitted default.
    """
    org_id = (await _current_org(auth_client))["id"]

    resp = await auth_client.patch(ORG_CURRENT, json={"name": "Renamed Org"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Renamed Org"
    stored = await _snapshot(Organization, org_id)
    assert stored["name"] == "Renamed Org"


# --- nullable-field trap: branding fields must stay clear-to-null ----------------


async def test_org_branding_null_still_clears(auth_client):
    """The critical non-regression pin: the three branding fields are nullable.

    ``brand_color`` / ``logo_url`` / ``announcement_banner`` map to
    ``nullable=True`` columns and the handler clears them through
    ``model_fields_set`` (not ``is not None``), so an explicit null is the
    documented "clear this branding field" path and must stay a 200. Rejecting
    it would be the blanket-null silent regression this issue warns against.
    The NOT NULL ``name`` must survive a branding-only patch untouched.
    """
    # Seed each branding field to a non-null value so "clear" is observable.
    seed = await auth_client.patch(
        ORG_CURRENT,
        json={
            "brand_color": "#10b981",
            "logo_url": "https://example.com/logo.png",
            "announcement_banner": "Scheduled maintenance Sunday",
        },
    )
    assert seed.status_code == 200, seed.text
    me = await _current_org(auth_client)
    assert me["brand_color"] == "#10b981"
    assert me["logo_url"] == "https://example.com/logo.png"
    assert me["announcement_banner"] == "Scheduled maintenance Sunday"
    org_id = me["id"]
    name_before = me["name"]

    resp = await auth_client.patch(
        ORG_CURRENT,
        json={"brand_color": None, "logo_url": None, "announcement_banner": None},
    )
    assert resp.status_code == 200, resp.text
    updated = resp.json()
    assert updated["brand_color"] is None
    assert updated["logo_url"] is None
    assert updated["announcement_banner"] is None
    stored = await _snapshot(Organization, org_id)
    assert stored["brand_color"] is None
    assert stored["logo_url"] is None
    assert stored["announcement_banner"] is None
    # The NOT NULL name is untouched by a branding-only clear.
    assert stored["name"] == name_before


async def test_org_mixed_null_body_is_rejected_wholesale(auth_client):
    """Request validation is all-or-nothing: one invalid field 422s the body.

    ``{"name": null, "brand_color": null}`` must NOT half-apply — pydantic
    rejects the whole request before the handler runs, so the legitimate
    ``brand_color`` clear does not happen either. This pins the semantics a
    field-by-field loop would get wrong.
    """
    seed = await auth_client.patch(ORG_CURRENT, json={"brand_color": "#10b981"})
    assert seed.status_code == 200, seed.text
    org_id = (await _current_org(auth_client))["id"]
    before_row = await _snapshot(Organization, org_id)

    resp = await auth_client.patch(
        ORG_CURRENT, json={"name": None, "brand_color": None}
    )
    _assert_422(resp, "name")
    assert await _snapshot(Organization, org_id) == before_row, (
        "a rejected body must not write anything — brand_color was not cleared"
    )
