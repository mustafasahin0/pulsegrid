"""Credential redaction for member-facing reads (issue #70).

Custom monitor request headers and remediation-action headers are
free-form, user-named maps whose values routinely carry credentials for
third-party systems the org configured for probing/remediation — the
monitor schema's own example is literally an ``X-API-Key`` secret
header. Every endpoint that reads them back is open to *any* org member
while all mutations are owner/admin-only (``WriterRole``), so without
redaction a read-only member can harvest credentials for systems they
have no business reaching.

Redaction mirrors the two existing credential patterns: the webhook
signing secret (reads expose a hint only, reveal is human-JWT-only) and
alert-channel config (``webhook_url`` / ``bot_token`` masked for
non-writers). Full values go only to a *human* writer-role caller — the
tier that creates and rotates these credentials — and everyone else,
API keys of either scope included, receives a mask. See
:func:`can_reveal_credentials` for the single policy every surface
shares.

Every value is masked rather than just a known-secret deny-list: header
names are arbitrary and chosen by the user (``X-Auth-Token``,
``X-Hub-Signature``, ``Apikey`` …), so any deny-list of header *names*
would be bypassed by the first non-standard name. Masking values while
keeping the keys preserves the response shape, so a member can still
see which headers a monitor sends without learning any of them.
"""
import json
from collections.abc import Mapping
from typing import Any

#: Roles that may see full credential values — the tier ``WriterRole``
#: gates mutations at (see ``app.api.deps.WriterRole``). Kept as a
#: literal tuple so this module stays dependency-free.
WRITER_ROLES = ("owner", "admin")

#: Stand-in for a redacted credential value.
REDACTED_VALUE = "********"


def is_writer_role(role: str | None) -> bool:
    """True when *role* is one of the writer roles.

    A role-level test only — it says nothing about the *principal type*.
    Read :func:`can_reveal_credentials` for the actual reveal policy: an
    API key's synthetic ``admin`` membership passes this test and must
    still be masked.
    """
    return role in WRITER_ROLES


def can_reveal_credentials(role: str | None, *, is_api_key: bool) -> bool:
    """True when the caller may receive full credential values on a read.

    Only a **human** writer role. ``None`` (no resolvable role) is never
    a writer, and API-key principals are excluded regardless of scope: a
    ``write``-scoped key resolves to a synthetic ``admin`` membership and
    so passes :func:`is_writer_role` (and every ``WriterRole`` gate), but
    a key is a stored, shareable integration credential and must never be
    able to harvest the org's *other* stored credentials. This mirrors the
    two existing rules — alert-channel config masks ``webhook_url`` /
    ``bot_token`` for API keys of either scope (#69), and webhook
    signing-secret reveal is human-JWT-only (#64).

    Writer-gated ``create``/``update`` responses are a separate case and
    deliberately do not use this: they echo back credentials the caller
    itself just submitted, so they pass ``reveal_secrets=True``.
    """
    return is_writer_role(role) and not is_api_key


def redact_headers(headers: Mapping[str, Any] | None) -> dict[str, str]:
    """Mask every value of a header map, keeping the keys.

    A non-mapping or empty input yields ``{}`` — the same defensive
    fallback the ORM ``headers`` property uses for corrupt rows.
    """
    if not isinstance(headers, Mapping) or not headers:
        return {}
    return {str(key): REDACTED_VALUE for key in headers}


def redact_headers_json(raw: str | None) -> str | None:
    """Mask the values inside a serialized ``request_headers_json`` column.

    ``None`` and the empty string both mean "no headers" (the write-side
    validator accepts either) and pass through untouched, so a monitor
    without custom headers does not suddenly grow a masked one. A
    present header object always comes back masked. Invalid or
    non-object JSON is masked whole rather than passed through, because
    the raw text may still contain a credential.
    """
    if raw is None or raw == "":
        return raw
    try:
        parsed = json.loads(raw)
    except ValueError:
        return REDACTED_VALUE
    if not isinstance(parsed, dict):
        return REDACTED_VALUE
    return json.dumps({str(key): REDACTED_VALUE for key in parsed})
