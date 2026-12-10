"""Credential redaction for member-facing reads (issue #70).

Custom monitor request headers and remediation-action headers are
free-form, user-named maps whose values routinely carry credentials for
third-party systems the org configured for probing/remediation — the
monitor schema's own example is literally an ``X-API-Key`` secret
header. Every endpoint that reads them back is open to *any* org member
while all mutations are owner/admin-only (``WriterRole``), so without
redaction a read-only member can harvest credentials for systems they
have no business reaching.

Redaction is role-based and mirrors the two existing credential
patterns: the webhook signing secret (reads expose a hint only, reveal
is writer-gated) and alert-channel config (``webhook_url`` /
``bot_token`` masked for non-writers). The writer roles — the same tier
that creates and rotates these credentials — receive full values;
everyone else receives a mask.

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

#: Roles that see full credential values — the tier ``WriterRole``
#: gates mutations at (see ``app.api.deps.WriterRole``). Kept as a
#: literal tuple so this module stays dependency-free.
WRITER_ROLES = ("owner", "admin")

#: Stand-in for a redacted credential value.
REDACTED_VALUE = "********"


def is_writer_role(role: str | None) -> bool:
    """True when *role* may receive full credential values.

    ``None`` (no resolvable role) is never a writer. API-key principals
    resolve to a synthetic ``admin``/``member`` membership from their
    scopes, so a ``write``-scoped key is writer-equivalent here exactly
    as it is for every ``WriterRole`` gate.
    """
    return role in WRITER_ROLES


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
