"""Issue #209: baseline HTTP security headers on every response nginx serves.

nginx is the single ingress in front of the FastAPI backend, the
worker-exposed API routes and the Next.js frontend, and before this fix no
response from the stack carried a framing, sniffing, referrer or
permissions-policy header. The only ``add_header`` in ``nginx/nginx.conf`` was
the healthz block's ``Content-Type``, and ``frontend/next.config.mjs`` defines
no ``headers()`` at all.

Four properties are pinned here, not just one:

1. The four baseline headers are declared once, at the ``server`` level, each
   with ``always`` — without it nginx attaches the headers only to success
   responses, so a backend 500 or a proxy 502/504 would reach the browser
   unprotected.
2. **The nginx ``add_header`` inheritance trap cannot fire.** nginx copies the
   enclosing level's ``add_header`` directives into a level *only* while that
   level declares no ``add_header`` of its own: a single one inside a location
   silently drops every inherited header there, with no warning and a passing
   ``nginx -t``. The healthz block used to declare one (for its
   ``Content-Type``); it now sets ``default_type`` instead, so no location in
   the file declares ``add_header`` and every location inherits all four.
   ``test_every_location_inherits_the_full_header_set`` models that rule per
   location and fails the moment a location-level ``add_header`` reappears
   without the baseline headers repeated inside it.
3. The healthz block keeps a correct ``Content-Type`` without ``add_header``:
   ``return 200 "ok"`` builds its body through
   ``ngx_http_send_response(ct = NULL)`` -> ``ngx_http_set_content_type()``,
   which falls back to the *location's* ``default_type``. The http-level
   default is ``application/octet-stream``, so ``default_type text/plain``
   yields exactly one Content-Type where the old ``add_header`` only appended
   a second copy on top of it.
4. The headers exist at exactly one layer. ``add_header`` appends to whatever
   the upstream already sent, so a ``headers()`` entry in ``next.config.mjs``
   would hand the browser two copies of each header, and browsers handle
   duplicate ``X-Frame-Options`` inconsistently.

Deliberately absent (documented in nginx.conf next to the headers):
``Content-Security-Policy`` — Next.js emits inline scripts and styles, so a
resource policy cannot be validated without a real browser and
``scripts/e2e-smoke.sh`` drives none; ``X-Frame-Options: DENY`` already covers
the framing half of the issue. ``Strict-Transport-Security`` — the stack ships
no TLS listener, so it belongs with the issue #201 terminator.
"""
import re
from pathlib import Path

import pytest


def _find_nginx_conf() -> Path | None:
    """Locate ``nginx/nginx.conf`` from the repo checkout, if present.

    Inside the backend container (where the e2e smoke runs pytest) only the
    backend tree is baked in — the nginx config ships in the nginx image — so
    these assertions skip themselves there instead of failing on a path that
    cannot exist. They still run from any repo checkout (local gates, the CI
    backend job). Same pattern as test_issue79 / test_issue203.
    """
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "nginx" / "nginx.conf"
        if candidate.is_file():
            return candidate
    return None


def _find_frontend_config() -> Path | None:
    """Locate ``frontend/next.config.mjs`` from the repo checkout, if present."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "frontend" / "next.config.mjs"
        if candidate.is_file():
            return candidate
    return None


NGINX_CONF = _find_nginx_conf()
requires_nginx_conf = pytest.mark.skipif(
    NGINX_CONF is None,
    reason="nginx/nginx.conf not present in this environment (e.g. backend container)",
)
FRONTEND_CONFIG = _find_frontend_config()
requires_frontend_config = pytest.mark.skipif(
    FRONTEND_CONFIG is None,
    reason="frontend/next.config.mjs not present in this environment",
)


#: The four baseline headers issue #209 asks for, and the values shipped.
BASELINE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

#: Representative URLs for the route classes the issue asks to be smoke-asserted
#: ("login, dashboard, status-page, and API responses carry the headers"), plus
#: the two surfaces that motivated the extra hardening: the never-expiring
#: capability-token routes (issues #79 / #203) and the healthz block that used
#: to break header inheritance.
ROUTE_CLASSES = [
    ("/login", "login page"),
    ("/dashboard", "authenticated dashboard"),
    ("/status/acme", "public status page"),
    ("/status/acme/history.json", "public status history JSON"),
    ("/api/v1/monitors", "backend API"),
    ("/api/v1/ping/never-expires-token", "never-expiring token route"),
    ("/api/v1/oncall/calendar/never-expires-token.ics", "calendar feed route"),
    ("/d/dashboard-share-token", "dashboard share page"),
    ("/nginx/healthz", "nginx self-health (ex-inheritance-breaker)"),
]


# --- config parsing -------------------------------------------------------------------


def _strip_comments(conf: str) -> str:
    """Drop nginx ``#`` comments, quote-aware, preserving line structure.

    Comment stripping is load-bearing: the security-header block in nginx.conf
    discusses ``add_header`` and ``default_type`` in prose, and a naive scan
    would read those words as directives. Quotes are tracked across the whole
    file (not per line) because nginx quoted strings may span lines — the
    http-level ``log_format`` does.
    """
    out: list[str] = []
    quote = ""
    i, n = 0, len(conf)
    while i < n:
        ch = conf[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(conf[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "#":
            while i < n and conf[i] != "\n":
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _matching_brace(text: str, open_idx: int) -> int:
    """Index of the ``}`` that closes the ``{`` at ``open_idx``."""
    depth, quote = 0, ""
    i, n = open_idx, len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in "\"'":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise AssertionError("unbalanced braces in nginx.conf")


_BLOCK_RE = re.compile(r"(?m)^[ \t]*(?P<kw>server|location)\b(?P<params>[^{}]*)\{")


def _blocks(text: str) -> list[tuple[str, str, str]]:
    """``(keyword, params, body)`` for every server/location block in ``text``.

    Uses real brace matching rather than a ``[^}]*`` regex so a block that
    grows a nested ``{}`` (an ``if``, a ``map``) is still parsed correctly
    instead of being truncated — a truncated body would silently make the
    inheritance assertions below pass for the wrong reason.
    """
    found = []
    for m in _BLOCK_RE.finditer(text):
        open_idx = m.end() - 1
        close = _matching_brace(text, open_idx)
        found.append((m.group("kw"), m.group("params").strip(), text[open_idx + 1 : close]))
    return found


def _server_bodies(conf: str) -> list[str]:
    return [body for kw, _params, body in _blocks(conf) if kw == "server"]


def _location_entries(server_body: str) -> list[tuple[str, str]]:
    """``(location params, body)`` for every location block, in declaration
    order — regex locations are matched in that order by nginx."""
    return [(params, body) for kw, params, body in _blocks(server_body) if kw == "location"]


def _top_level_statements(body: str) -> list[str]:
    """``;``-terminated statements in ``body`` that are not inside a nested block.

    Needed because a server body's text includes its locations: without this,
    the server-level scan would also collect any location's directives.
    """
    out: list[str] = []
    cur: list[str] = []
    depth, quote = 0, ""
    i, n = 0, len(body)
    while i < n:
        ch = body[i]
        if quote:
            if depth == 0:
                cur.append(ch)
            if ch == "\\" and i + 1 < n:
                if depth == 0:
                    cur.append(body[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            if depth == 0:
                cur.append(ch)
            i += 1
            continue
        if ch == "{":
            depth += 1
            cur = []  # the nested block's header is not a directive
            i += 1
            continue
        if ch == "}":
            depth -= 1
            i += 1
            continue
        if depth == 0:
            if ch == ";":
                out.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        out.append(tail)
    return out


def _tokenize(directive: str) -> list[str]:
    """Split one nginx directive into quote-aware whitespace-delimited tokens."""
    tokens: list[str] = []
    cur: list[str] = []
    quote = ""
    for ch in directive:
        if quote:
            if ch == quote:
                quote = ""
            else:
                cur.append(ch)
            continue
        if ch in "\"'":
            quote = ch
            continue
        if ch.isspace():
            if cur:
                tokens.append("".join(cur))
                cur = []
            continue
        cur.append(ch)
    if cur:
        tokens.append("".join(cur))
    return tokens


def _add_headers(body: str) -> list[tuple[str, str, bool]]:
    """``(name, value, always)`` for each ``add_header`` directly in ``body``."""
    found = []
    for stmt in _top_level_statements(body):
        tokens = _tokenize(stmt)
        if not tokens or tokens[0] != "add_header":
            continue
        if len(tokens) < 3:
            raise AssertionError(f"malformed add_header directive: {stmt!r}")
        found.append((tokens[1], tokens[2], "always" in tokens[3:]))
    return found


def _effective_add_headers(
    server_headers: list[tuple[str, str, bool]],
    location_headers: list[tuple[str, str, bool]],
) -> list[tuple[str, str, bool]]:
    """nginx's ``add_header`` inheritance rule, applied to one location.

    A level inherits the enclosing level's list only while it declares none of
    its own; the first directive of its own replaces the whole inherited list.
    """
    return location_headers if location_headers else server_headers


def _check_complete(headers: list[tuple[str, str, bool]], where: str) -> None:
    got = {name: (value, always) for name, value, always in headers}
    for name, expected in BASELINE_HEADERS.items():
        assert got.get(name) == (expected, True), (
            f"{where}: {name} would be served as {got.get(name)!r}, "
            f"expected {(expected, True)!r}"
        )


def _to_python_regex(pattern: str) -> str:
    """Rewrite a PCRE/nginx named group ``(?<name>`` as Python's ``(?P<name>``.

    nginx location regexes use PCRE's short named-group syntax, which
    ``re.compile`` rejects outright ("unknown extension ?<s").
    """
    return re.sub(r"\(\?<([A-Za-z_][A-Za-z0-9_]*)>", r"(?P<\1>", pattern)


def _pick_location(entries: list[tuple[str, str]], uri: str) -> tuple[str, str] | None:
    """Resolve ``uri`` to a location using nginx's matching order.

    Covers the subset this config uses: ``= path`` (exact), plain prefix, and
    ``~ regex``. nginx tries the exact match first, then the longest matching
    prefix, then the regexes in declaration order — a ``^~`` prefix would
    short-circuit the regexes, and this config declares none.
    """
    for params, body in entries:
        if params.startswith("=") and params[1:].strip() == uri:
            return params, body
    best: tuple[str, str] | None = None
    best_len = -1
    for params, body in entries:
        if params.startswith(("=", "~")):
            continue
        prefix = params.strip()
        if uri.startswith(prefix) and len(prefix) > best_len:
            best, best_len = (params, body), len(prefix)
    for params, body in entries:
        if not params.startswith("~"):
            continue
        pattern = params[1:].strip().strip("\"'")
        if re.match(_to_python_regex(pattern), uri) is not None:
            return params, body
    return best


# --- assertions -----------------------------------------------------------------------


@requires_nginx_conf
def test_server_level_declares_each_baseline_header_once_with_always():
    """The four headers are declared exactly once, at server level, with `always`."""
    conf = _strip_comments(NGINX_CONF.read_text())
    servers = _server_bodies(conf)
    assert servers, "no server block found in nginx.conf"
    for body in servers:
        headers = _add_headers(body)
        by_name: dict[str, list[tuple[str, bool]]] = {}
        for name, value, always in headers:
            by_name.setdefault(name, []).append((value, always))
        for name, expected in BASELINE_HEADERS.items():
            assert name in by_name, f"{name} is not declared at the server level"
            assert len(by_name[name]) == 1, (
                f"{name} declared {len(by_name[name])}x at the server level; "
                "a duplicate would be sent twice"
            )
            value, always = by_name[name][0]
            assert value == expected, f"{name}={value!r}, expected {expected!r}"
            assert always, (
                f"{name} needs `always`: without it nginx attaches the header "
                "only to success responses, so error responses lose it"
            )


@requires_nginx_conf
def test_no_location_declares_its_own_add_header():
    """The inheritance precondition — this is the test that fails if it breaks.

    A single ``add_header`` inside a location makes nginx drop *every*
    inherited header there, silently and with ``nginx -t`` still passing. The
    only such block was healthz; it now uses ``default_type``.
    """
    conf = _strip_comments(NGINX_CONF.read_text())
    offenders = []
    for server_body in _server_bodies(conf):
        for params, loc_body in _location_entries(server_body):
            if _add_headers(loc_body):
                offenders.append(params)
    assert not offenders, (
        "location(s) declare add_header, which silently drops the inherited "
        f"security headers inside them: {offenders}"
    )


@requires_nginx_conf
def test_every_location_inherits_the_full_header_set():
    """Per-location check: every served location ends up with all four headers.

    This is the issue's "for all served locations" requirement, evaluated by
    modelling nginx's inheritance rule rather than by requesting one path — a
    test that only probed the root would pass while a location with its own
    ``add_header`` leaked unprotected responses.
    """
    conf = _strip_comments(NGINX_CONF.read_text())
    servers = _server_bodies(conf)
    assert servers, "no server block found in nginx.conf"
    for server_body in servers:
        server_headers = _add_headers(server_body)
        _check_complete(server_headers, "server level")
        locations = _location_entries(server_body)
        assert locations, "server block declares no location blocks"
        for params, loc_body in locations:
            effective = _effective_add_headers(server_headers, _add_headers(loc_body))
            _check_complete(effective, f"location {params!r}")


@requires_nginx_conf
def test_healthz_keeps_content_type_without_add_header():
    """The restructured healthz block keeps a correct Content-Type.

    ``return 200 "ok"`` reaches ``ngx_http_set_content_type()``, which falls
    back to the location's ``default_type``; the http-level default is
    ``application/octet-stream``. So ``default_type text/plain`` produces one
    Content-Type header, where the ``add_header`` it replaced produced a
    second one appended on top of the generated value — and broke inheritance.
    """
    conf = _strip_comments(NGINX_CONF.read_text())
    healthz: str | None = None
    for server_body in _server_bodies(conf):
        for params, loc_body in _location_entries(server_body):
            if params == "= /nginx/healthz":
                healthz = loc_body
    assert healthz is not None, "location = /nginx/healthz not found in nginx.conf"
    assert not _add_headers(healthz), (
        "healthz must not declare add_header: it would drop the four inherited "
        "security headers from the self-health response"
    )
    assert re.search(r"(?m)^[ \t]*default_type[ \t]+text/plain[ \t]*;", healthz), (
        "healthz needs `default_type text/plain;` to keep its Content-Type now "
        "that the add_header supplying it is gone"
    )
    # The endpoint the container healthcheck polls must keep answering 200.
    assert re.search(r"(?m)^[ \t]*return[ \t]+200[ \t]", healthz), (
        "healthz must keep `return 200` — the compose healthcheck polls it"
    )


@requires_frontend_config
def test_security_headers_are_emitted_at_exactly_one_layer():
    """nginx only — a second layer would duplicate every header on the wire.

    ``add_header`` appends to whatever the upstream already sent, so a
    ``headers()`` entry in next.config.mjs would produce two copies of each
    header on every frontend response.
    """
    text = FRONTEND_CONFIG.read_text()
    assert not re.search(r"\bheaders\s*[:(]", text), (
        "next.config.mjs must not define headers(): nginx already emits these "
        "headers for frontend responses, and duplicates are sent twice"
    )
    for name in BASELINE_HEADERS:
        assert name not in text, f"{name} is emitted by nginx; do not add it in Next.js too"


@requires_nginx_conf
def test_issue_route_classes_serve_the_complete_header_set():
    """The issue's smoke assertion, resolved through nginx's location matching.

    For each route class the issue names (login, dashboard, status page, API),
    plus the capability-token routes and healthz, resolve the URL to the
    location nginx would actually serve it from and assert that location ends
    up with all four headers.
    """
    conf = _strip_comments(NGINX_CONF.read_text())
    servers = _server_bodies(conf)
    assert servers, "no server block found in nginx.conf"
    for server_body in servers:
        server_headers = _add_headers(server_body)
        entries = _location_entries(server_body)
        for uri, label in ROUTE_CLASSES:
            match = _pick_location(entries, uri)
            assert match is not None, f"no location in nginx.conf matches {uri} ({label})"
            params, loc_body = match
            effective = _effective_add_headers(server_headers, _add_headers(loc_body))
            _check_complete(effective, f"{uri} ({label}) -> location {params!r}")
