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

The same member-facing reads return worker-written *error summaries*
(``error_message`` / ``error`` / ``last_error`` on delivery, remediation
and subscriber-notification rows), and those can quote the destination
they failed against — which for alert channels and webhook subscribers is
itself a credential. :func:`strip_urls` covers that second surface
(issue #89): it removes URLs from a free-text summary before it is
persisted, keeping the exception type and reason diagnosable.
"""
import json
import re
from collections.abc import Container, Mapping
from typing import Any

#: Roles that may see full credential values — the tier ``WriterRole``
#: gates mutations at (see ``app.api.deps.WriterRole``). Kept as a
#: literal tuple so this module stays dependency-free.
WRITER_ROLES = ("owner", "admin")

#: Stand-in for a redacted credential value.
REDACTED_VALUE = "********"

#: Stand-in for a destination URL removed from free text. Distinct from
#: :data:`REDACTED_VALUE` because it replaces a variable-length *run*
#: inside a sentence (an error message), and a greppable marker lets an
#: operator tell "a URL was here" from "a credential value was here".
REDACTED_URL = "[redacted-url]"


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

    The writer-gated *write* responses (``create`` / ``update`` /
    revision ``restore``) obey this rule too, not a separate one
    (issue #227). They used to hardcode ``reveal_secrets=True`` on the
    theory that they "echo back credentials the caller itself just
    submitted" — which is false in both directions. A partial PATCH
    (``{"name": …}``) carries no headers, yet the response returned the
    monitor's whole stored header map; and ``restore`` re-applies a
    *historical* snapshot, so it echoed credentials the caller never
    sent at all, sometimes ones long since rotated out of the live row.
    Because a ``write``-scoped key resolves to a synthetic ``admin``
    membership and passes every ``WriterRole`` gate, that made the
    read-side masking above trivially circumvented: one PATCH harvested
    the target credentials the same key is masked away from on GET.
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


# --- Write side: detecting a mask submitted back (issue #371) ----------------------


def is_redacted(value: Any) -> bool:
    """True when *value* is exactly the :data:`REDACTED_VALUE` sentinel.

    The write-side half of the masking policy. A stored value a read
    replaced with the sentinel means "this caller was not shown the
    credential"; a write that stores the sentinel verbatim therefore
    destroys the real one — silently, behind a 200, and unobservable
    from the API afterwards because the next read masks the field too.
    Every credential-bearing write field tests its inbound value here
    instead of re-implementing the comparison, so the sentinel is matched
    in exactly one place and cannot drift away from
    :data:`REDACTED_VALUE` (``alert_channels`` used to carry its own
    verbatim ``"********"`` copy, which agreed only by coincidence).

    No length or format check can substitute: the sentinel is exactly 8
    characters, so it clears the ``min_length=8`` bound a URL field
    carries (#124/#234), and a header value or config string carries no
    bound at all.
    """
    return value == REDACTED_VALUE


def redacted_value_keys(
    values: Mapping[str, Any] | None,
    *,
    only: Container[str] | None = None,
) -> list[str]:
    """Names in *values* whose value is the :data:`REDACTED_VALUE` sentinel.

    :func:`is_redacted` for the mapping-shaped credential fields — a
    remediation action's ``headers``, an alert channel's ``config``, a
    routing rule's ``target_config``. Returns the offending *names* so
    the caller can refuse the write and tell the client which field to
    re-send (issue #371); naming a key is not a disclosure, because the
    masked reads keep keys by design (#70) and the caller submitted this
    very payload.

    *only* narrows the scan to the keys a read may actually mask (e.g.
    ``("webhook_url", "bot_token")``), so the guard's scope is exactly
    the mask's scope: a non-secret config value that happened to equal
    the sentinel is never rejected. Pass the same tuple the read masks
    by, and the two cannot drift apart for a key added to one and not
    the other.

    A non-mapping or empty input yields ``[]``. ``None`` is the PATCH
    spelling of "field not submitted" or "clear the field" — neither is
    a credential round-trip, and rejecting it would break the explicit
    null that clears a header map.
    """
    if not isinstance(values, Mapping) or not values:
        return []
    return [
        str(key)
        for key, value in values.items()
        if (only is None or key in only) and is_redacted(value)
    ]


#: A ``scheme://…`` run: the scheme per RFC 3986 (alpha, then
#: alphanumerics/+/-/.), then everything up to the next whitespace.
#:
#: The run is deliberately **not** stopped at a quote, and an optional
#: leading delimiter is consumed with it. ``'`` is a legal RFC 3986
#: sub-delim and ``urlparse`` accepts it in a path, and ``repr`` switches
#: to ``"`` delimiters when the string contains a ``'`` — so a quote can
#: sit *inside* the destination (``invalid URL "https://h/a'<token>"``).
#: Stopping at the first quote truncates the match there and leaves the
#: remainder of the URL, token included, behind. Over-matching a closing
#: delimiter is cosmetic; under-matching is a leak.
_URL_IN_TEXT = re.compile(r"[\"']?[a-zA-Z][a-zA-Z0-9+.\-]*://\S*")


def strip_urls(text: str | None) -> str | None:
    """Remove every destination URL from *text* (issue #89).

    Worker delivery paths persist exception summaries into columns the
    member-facing read endpoints return — ``WebhookDelivery.error_message``,
    ``RemediationRun.error`` and ``SubscriberNotification.last_error`` —
    so a URL in one of them is exposed to every org member, not just to
    operator logs. Two sources put a secret-bearing destination in those
    strings:

    * httpx error strings can embed the request URL;
    * the SSRF guard used to quote it — :func:`app.core.ssrf._parse_url`
      raised ``SSRF guard: invalid URL <url!r>`` — and the paths store
      ``f"SSRFBlocked: {exc}"`` verbatim. Verification of this issue
      caught that reaching these columns through destinations no
      ``scheme://`` pattern can match (``//host:NOTAPORT/<token>``,
      ``http:/<token>/hook``), so the guard now stops quoting the
      destination at the source; this scrubber stays as the second layer
      for any other exception text that embeds a URL.

    The destinations here are credentials, not just addresses: Slack/
    Discord/Teams incoming-webhook URLs authorise posting to a channel by
    possession alone, a Telegram URL embeds the bot token, and webhook
    and status-subscriber endpoints routinely carry capability tokens in
    the path or query string.

    Stripping keeps what makes a summary diagnosable — the exception type,
    the errno/reason, the HTTP status — and removes the destination. Where
    a caller can log the exception *type* instead it should still prefer
    that (see ``worker._post_json_alert``); this function is the layer
    that makes a **stored** value safe.

    ``None`` and the empty string pass through untouched, matching
    :func:`redact_headers_json`'s "no value yet" convention.
    """
    if not text:
        return text
    return _URL_IN_TEXT.sub(REDACTED_URL, text)


#: ``Authorization: Bearer <token>`` header values in free text.
_BEARER_IN_TEXT = re.compile(r"(?i)(authorization\s*:\s*bearer\s+)\S+")
#: ``password=…`` / ``secret: …`` / ``token=…`` style assignments in free text.
_CREDENTIAL_ASSIGNMENT_IN_TEXT = re.compile(
    r"(?i)((?:password|secret|token)\s*[=:]\s*)\S+"
)


def scrub_log_message(text: str | None) -> str | None:
    """Remove secrets from a log *message* before it is emitted.

    The logging counterpart of :func:`strip_urls`: URLs are stripped via
    the single :data:`_URL_IN_TEXT` definition, then bearer tokens and
    credential assignments are masked with :data:`REDACTED_VALUE`. Used by
    ``app.core.logging_config.RedactingLogFilter`` on every record, in both
    text and JSON formats, so no log line ever carries a destination URL
    (which routinely embeds a capability token) or a credential verbatim.

    Only the message string is touched — never ``record.exc_info``, whose
    traceback stacks keep their diagnostics (mirroring
    ``app.core.accesslog``). ``None`` and the empty string pass through
    untouched, like :func:`strip_urls`.
    """
    if not text:
        return text
    scrubbed = _URL_IN_TEXT.sub(REDACTED_URL, text)
    scrubbed = _BEARER_IN_TEXT.sub(rf"\g<1>{REDACTED_VALUE}", scrubbed)
    scrubbed = _CREDENTIAL_ASSIGNMENT_IN_TEXT.sub(
        rf"\g<1>{REDACTED_VALUE}", scrubbed
    )
    return scrubbed
