"""Issue #132 regression tests: org ``logo_url`` must be an http(s) URL.

The bug, as reported in the issue: ``OrgUpdateRequest.logo_url`` is a plain
``str | None`` carrying only ``max_length=2048``, so an org owner/admin can
store *any* string — an external tracking URL, a scheme-relative ``//host``
URL, a ``data:`` URI, or an internal-looking address — and the **public,
unauthenticated** status page (``GET /api/v1/status/{slug}``, which takes no
auth dependency) echoes it back as ``logo_url``. The public page then renders
it directly as ``<img src={data.logo_url}>`` for every visitor.

Concrete impact, stated as the issue states it: arbitrary-URL loading and
visitor tracking rather than script execution — ``javascript:`` does not run
in an ``<img src>`` in modern browsers — which is why the severity is low.
The real exposure is that every status-page visitor's IP / User-Agent /
referrer is sent to a host the org writer chose, with no consent, plus
``data:`` and ``file:`` URIs being fetched from visitor browsers.

The issue's own test direction, implemented here: "Add API tests asserting
non-http(s) logo_url values (data:, javascript:, scheme-relative) are 422 on
PATCH /orgs/current."

``test_non_http_scheme_logo_urls_rejected`` and
``test_rejected_logo_url_never_reaches_public_status_page`` are the bug
provers: they fail at the merge-base and pass after the fix. The remaining
tests pin behavior that must NOT change, so the fix cannot over-reject or
migrate the check to the wrong side of the boundary:

- valid http(s) URLs are still accepted and still reach the public page
- the documented "empty string clears a branding field" contract survives
- a value already stored in the DB is still served as-is on the public page:
  validation is write-side only, because a read-side validator would turn any
  pre-existing bad value into a 500 on an unauthenticated page

Seed conventions follow ``test_api.py`` / ``test_issue129_*.py``.
"""
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Organization

ORG_SLUG = "test-org"
PATCH_URL = "/api/v1/orgs/current"
PUBLIC_URL = f"/api/v1/status/{ORG_SLUG}"

#: Non-http(s) values the issue says must not be storable. ``data:``,
#: ``javascript:`` and the scheme-relative form are named in the issue text;
#: the rest are the same "any scheme / not what actually navigates" class.
REJECTED_LOGO_URLS = [
    "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
    "javascript:alert(1)",
    "//attacker.example/track.gif",
    "file:///etc/passwd",
    "vbscript:msgbox(1)",
    "https://",
    "DATA:text/html,<b>beacon</b>",
    "java\nscript:alert(1)",
    "  https://example.com/logo.png  ",
]

#: Legitimate values that must keep working.
VALID_LOGO_URLS = [
    "https://example.com/logo.png",
    "http://example.com/logo.png",
]


# --- Helpers ---------------------------------------------------------------------
def _public_client() -> AsyncClient:
    """An unauthenticated client: the status page must be reachable by anyone."""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _patch_logo(auth_client, value: str | None):
    return await auth_client.patch(PATCH_URL, json={"logo_url": value})


async def _stored_logo_url() -> str | None:
    """Read the persisted value straight off the row, bypassing the API."""
    async with AsyncSessionLocal() as db:
        org = (
            await db.scalars(select(Organization).where(Organization.slug == ORG_SLUG))
        ).one()
        return org.logo_url


# --- The bug: non-http(s) values must be rejected --------------------------------
@pytest.mark.parametrize("value", REJECTED_LOGO_URLS)
async def test_non_http_scheme_logo_urls_rejected(auth_client, value):
    """The issue's core ask: non-http(s) ``logo_url`` is a 422 on PATCH."""
    resp = await _patch_logo(auth_client, value)
    assert resp.status_code == 422, (
        f"logo_url={value!r} was accepted (HTTP {resp.status_code}); the public, "
        "unauthenticated status page would serve it as an <img src> to every "
        "visitor"
    )
    # A rejected write must not reach the row either.
    assert await _stored_logo_url() is None


async def test_rejected_logo_url_never_reaches_public_status_page(auth_client):
    """The observable boundary the issue describes.

    Also pins that ``GET /api/v1/status/{slug}`` is served to an
    *unauthenticated* caller — that is what makes a stored bad ``logo_url``
    reach every visitor's browser rather than only org members.
    """
    resp = await _patch_logo(auth_client, "//attacker.example/track.gif")
    assert resp.status_code == 422, (
        "scheme-relative logo_url was accepted; it resolves against the status "
        "page origin in the visitor's browser"
    )

    async with _public_client() as pub:  # no Authorization header
        page = await pub.get(PUBLIC_URL)
    assert page.status_code == 200, page.text
    payload = page.json()
    assert payload["org_slug"] == ORG_SLUG
    assert payload["logo_url"] is None


# --- Guards: the fix must not over-reject or move to the read side ---------------
@pytest.mark.parametrize("value", VALID_LOGO_URLS)
async def test_http_and_https_logo_urls_still_accepted(auth_client, value):
    """Over-rejection guard: legitimate logos keep working end to end."""
    resp = await _patch_logo(auth_client, value)
    assert resp.status_code == 200, resp.text
    assert resp.json()["logo_url"] == value

    async with _public_client() as pub:
        page = await pub.get(PUBLIC_URL)
    assert page.status_code == 200, page.text
    assert page.json()["logo_url"] == value


@pytest.mark.parametrize("value", ["", "   ", None])
async def test_logo_url_clear_semantics_preserved(auth_client, value):
    """The documented clear sentinel keeps working.

    ``schemas.py`` documents "empty string clears a branding field back to
    NULL" and ``orgs.py`` implements it with ``(body.logo_url or "").strip()
    or None``. Rejecting the sentinel would be a behavior regression
    unrelated to the scheme bug, so the fix passes it through as NULL.
    """
    seeded = await _patch_logo(auth_client, "https://example.com/logo.png")
    assert seeded.status_code == 200, seeded.text
    assert await _stored_logo_url() == "https://example.com/logo.png"

    resp = await _patch_logo(auth_client, value)
    assert resp.status_code == 200, (
        f"clearing logo_url with {value!r} returned HTTP {resp.status_code}; "
        "the documented empty-string-clears contract regressed"
    )
    assert resp.json()["logo_url"] is None
    assert await _stored_logo_url() is None


async def test_stored_legacy_value_still_served_without_read_side_validation(
    auth_client,
):
    """Write-side-only scope, pinned.

    Validation belongs on the request schema, not on ``OrgRead`` /
    ``StatusPageResponse``. A read-side validator would turn any *already
    stored* bad value into a 500 on the public, unauthenticated status page —
    strictly worse than serving it today. This test fails if the check moves
    to the response side.
    """
    legacy = "//attacker.example/track.gif"
    async with AsyncSessionLocal() as db:
        org = (
            await db.scalars(select(Organization).where(Organization.slug == ORG_SLUG))
        ).one()
        org.logo_url = legacy
        await db.commit()

    async with _public_client() as pub:
        page = await pub.get(PUBLIC_URL)
    assert page.status_code == 200, (
        "public status page failed on a legacy stored logo_url — the validator "
        "must stay on the request schema, not the response schema"
    )
    assert page.json()["logo_url"] == legacy
