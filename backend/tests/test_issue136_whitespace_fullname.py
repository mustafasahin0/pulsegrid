"""Regression tests for #136: whitespace-only ``full_name`` 500s on registration.

``POST /api/v1/auth/register`` derives the new workspace name from the first
word of ``full_name`` when the client sends no ``org_name``::

    org_name = body.org_name or (
        f"{body.full_name.split()[0]}'s Workspace" if body.full_name
        else f"{body.email.split('@')[0]} Workspace"
    )

``RegisterRequest.full_name`` defaults to ``""`` and carries no minimum length,
so a form that submits spaces (or tabs/newlines) passes schema validation with a
*truthy* string whose ``.split()`` is ``[]``. Indexing ``[0]`` then raises
``IndexError`` before the row is ever added to the session, so an unhandled 500
comes back from a **public unauthenticated** endpoint and the signup simply
fails — deterministically, no race needed.

Expected behaviour (from the issue): a 201 whose workspace name falls back to
the email local part, exactly as if the field had been omitted. These tests pin
that from both sides — a real name still derives ``"<First>'s Workspace"``, and
an explicit ``org_name`` still wins over everything.
"""
from sqlalchemy import select

from app.api.v1.auth import register
from app.core.database import AsyncSessionLocal
from app.models import Organization, User
from app.schemas import RegisterRequest

BASE = "/api/v1"


def _register_payload(email: str, full_name: str | None, org_name: str | None = None):
    """Register body; ``full_name=None`` omits the field entirely."""
    payload = {"email": email, "password": "supersecret1"}
    if full_name is not None:
        payload["full_name"] = full_name
    if org_name is not None:
        payload["org_name"] = org_name
    return payload


async def _stored_org() -> tuple[str, str]:
    """The single (name, slug) row created by the registration."""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(Organization.name, Organization.slug))).all()
    assert len(rows) == 1, f"expected exactly one org, got {rows}"
    return rows[0][0], rows[0][1]


async def _stored_full_name(email: str) -> str:
    async with AsyncSessionLocal() as db:
        value = await db.scalar(select(User.full_name).where(User.email == email))
    assert value is not None, f"no user row for {email}"
    return value


# --- The reported crash: whitespace-only full_name must not 500 ----------------


async def test_register_whitespace_full_name_falls_back_to_email_workspace(client):
    """Three spaces and no ``org_name`` must 201 with the email-local-part name.

    This is the issue's own expected outcome: the whitespace string wrongly
    pre-empts the email fallback, so the fix must let it fall through.
    """
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("blankname@test.io", "   "),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["token_type"] == "bearer"

    name, slug = await _stored_org()
    assert name == "blankname Workspace"
    assert slug == "blankname-workspace"


async def test_register_tab_and_newline_only_full_name_falls_back_to_email(client):
    """Tabs/newlines are whitespace too — a textarea form can submit those."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("tabbed@test.io", " \t\n "),
    )
    assert resp.status_code == 201, resp.text

    name, slug = await _stored_org()
    assert name == "tabbed Workspace"
    assert slug == "tabbed-workspace"


async def test_register_whitespace_full_name_is_not_persisted_as_blanks(client):
    """The stored ``full_name`` must be blank, not ``"   "``.

    Every display path falls back with ``user.full_name or user.email``
    (incidents.py, action_items.py, analytics.py). A whitespace-only name is
    truthy, so persisting it verbatim would render a blank label where the
    email should have been shown.
    """
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("stored@test.io", "   "),
    )
    assert resp.status_code == 201, resp.text
    assert await _stored_full_name("stored@test.io") == ""


# --- Both sides pinned: the fix must not change the healthy path ---------------


async def test_register_normal_full_name_still_derives_first_name_workspace(client):
    """A real name still derives ``"<First>'s Workspace"`` — no regression."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("ada@example.com", "Ada Lovelace"),
    )
    assert resp.status_code == 201, resp.text

    name, slug = await _stored_org()
    assert name == "Ada's Workspace"
    assert slug == "ada-s-workspace"
    assert await _stored_full_name("ada@example.com") == "Ada Lovelace"


async def test_register_padded_full_name_still_derives_first_name(client):
    """Leading/trailing spaces around a real name were always fine; keep them."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("ada@example.com", "  Ada  "),
    )
    assert resp.status_code == 201, resp.text

    name, _ = await _stored_org()
    assert name == "Ada's Workspace"
    assert await _stored_full_name("ada@example.com") == "Ada"


async def test_register_omitted_full_name_uses_email_fallback(client):
    """Omitting the field is the already-correct baseline the bug diverges from."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("omitted@test.io", None),
    )
    assert resp.status_code == 201, resp.text

    name, slug = await _stored_org()
    assert name == "omitted Workspace"
    assert slug == "omitted-workspace"


async def test_register_explicit_org_name_wins_over_whitespace_full_name(client):
    """An explicit ``org_name`` still beats a blank-ish ``full_name``."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("explicit@test.io", "   ", org_name="Explicit Org"),
    )
    assert resp.status_code == 201, resp.text

    name, slug = await _stored_org()
    assert name == "Explicit Org"
    assert slug == "explicit-org"


async def test_register_explicit_org_name_wins_over_normal_full_name(client):
    """And over a real name — the derivation is only ever a fallback."""
    resp = await client.post(
        f"{BASE}/auth/register",
        json=_register_payload("explicit2@test.io", "Ada Lovelace", org_name="Chosen Org"),
    )
    assert resp.status_code == 201, resp.text

    name, slug = await _stored_org()
    assert name == "Chosen Org"
    assert slug == "chosen-org"


# --- The handler guard is pinned on its own ------------------------------------


async def test_register_handler_guard_holds_without_schema_stripping(client):
    """Pin the handler's derivation guard, which the schema validator masks.

    ``RegisterRequest`` now strips ``full_name``, so no HTTP request can deliver
    a whitespace-only name any more — verified by mutation, the tests above all
    still pass with the handler's guard deleted. The guard is the defence that
    keeps #136 fixed if the schema ever stops stripping (or a new caller builds
    a body without validation), so it must not ride on an untestable claim: this
    drives the handler directly with an unvalidated body.

    The ``client`` fixture is requested only for its schema setup; the request
    itself goes through the handler, not the ASGI transport.
    """
    body = RegisterRequest.model_construct(
        email="guard@test.io",
        password="supersecret1",
        full_name="   ",
        org_name=None,
    )
    async with AsyncSessionLocal() as db:
        tokens = await register(body, db)

    assert tokens.access_token
    assert tokens.refresh_token

    name, slug = await _stored_org()
    assert name == "guard Workspace"
    assert slug == "guard-workspace"
