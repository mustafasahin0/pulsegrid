"""Regression tests for issue #201: the public nginx entrypoint must not
publish plaintext HTTP on all interfaces by default.

The stack serves login forms, password submissions and Bearer tokens over
plaintext HTTP (nginx has no TLS listener and the compose file provisions
no certificates), yet nginx was the one service published on every
interface (``"${NGINX_PORT:-80}:80"``) while the backend port was
deliberately loopback-only ("public traffic must enter via nginx") — so a
stock ``docker compose up`` on a host with a public IP exposed credentials
to any on-path observer. The fix binds the published nginx port to
loopback by default (``NGINX_BIND``, default ``127.0.0.1``, overridable for
trusted-LB setups) and documents the required TLS terminator (SECURITY.md,
README.md, .env.example).

Pinned here:

1. every short-form mapping nginx publishes defaults its host-IP component
   to loopback *through an env override* (the override is part of the
   contract: trusted-LB deployments set ``NGINX_BIND=0.0.0.0``);
2. the API service's existing loopback guardrail — the one the issue
   contrasts nginx with — cannot silently drift away. Phase 9a removed the
   published Python ``backend`` port entirely and the Rust ``rust`` service
   publishes no host ports at all, so public traffic must enter via nginx;
3. ``.env.example`` documents ``NGINX_BIND`` with the loopback default and
   SECURITY.md carries the transport-encryption requirement, including its
   Known-limitations entry.

All of these fail against the pre-fix compose file, whose nginx mapping had
no host-IP component at all (all interfaces).

Skipped inside a service image: its build context does not include the
repo-root compose file / docs.
"""

import re
from pathlib import Path

import pytest


def _find_repo_root() -> Path | None:
    """Return the checkout root (the dir holding the compose file)."""
    for parent in Path(__file__).resolve().parents:
        if (parent / "docker-compose.yml").is_file():
            return parent
    return None


REPO_ROOT = _find_repo_root()

pytestmark = pytest.mark.skipif(
    REPO_ROOT is None,
    reason="repo checkout files absent (e.g. inside the backend image)",
)

#: A short-form mapping's host-IP component binds loopback when it is
#: literally ``127.0.0.1:`` or an env interpolation defaulting to it
#: (``${NGINX_BIND:-127.0.0.1}:`` — the ``:-`` form also covers an empty
#: value). Anything else (no host IP, ``0.0.0.0``, a public literal)
#: publishes on every interface.
_LOOPBACK_BIND = re.compile(
    r"^(?:127\.0\.0\.1|\$\{[A-Z_][A-Z0-9_]*:-127\.0\.0\.1\}):"
)
#: Stricter form required for nginx: loopback default *via* an env override,
#: so trusted-LB operators can rebind without editing the compose file.
_LOOPBACK_ENV_OVERRIDE = re.compile(r"^\$\{[A-Z_][A-Z0-9_]*:-127\.0\.0\.1\}:")


def _published_ports(service: str) -> list[str]:
    """Return the short-form port mappings a service publishes.

    Line-based on purpose (no YAML dependency in the backend requirements):
    walks the service's block at 2-space indent, then its ``ports:`` list
    at 4/6-space indent, tolerating comment and blank lines inside the
    list and stopping at the next key.
    """
    lines = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8").splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln == f"  {service}:":
            start = i
            break
    assert start is not None, f"service {service!r} not found in docker-compose.yml"
    end = len(lines)
    for j in range(start + 1, len(lines)):
        ln = lines[j]
        if ln and not ln.startswith("   "):
            # Dedented to a sibling service key (2 spaces + text) or a
            # top-level key (column 0): the service block ends here.
            end = j
            break
    entries: list[str] = []
    in_ports = False
    for ln in lines[start:end]:
        stripped = ln.strip()
        indent = len(ln) - len(ln.lstrip(" "))
        if not in_ports:
            if indent == 4 and stripped == "ports:":
                in_ports = True
            continue
        if indent == 6 and stripped.startswith("- "):
            entries.append(stripped[2:].strip("'\""))
        elif indent == 6 and stripped.startswith("#"):
            continue
        elif not stripped:
            continue
        else:
            break  # next key (or a dedent) ends the ports list
    return entries


def test_nginx_published_port_is_loopback_by_default_with_override():
    entries = _published_ports("nginx")
    assert entries, "nginx must publish its entrypoint port"
    for entry in entries:
        assert _LOOPBACK_ENV_OVERRIDE.match(entry), (
            f"nginx port mapping {entry!r} must default its host-IP "
            "component to loopback through an env override "
            "(issue #201: '${NGINX_BIND:-127.0.0.1}:...'). The stack serves "
            "plaintext HTTP; publishing it on all interfaces by default "
            "exposes credentials and Bearer tokens to on-path observers."
        )


def test_rust_api_publishes_no_host_ports():
    # The guardrail issue #201 contrasts nginx with — pinned so the two
    # published bindings cannot drift apart silently. Phase 9a retired the
    # Python `backend` service (whose diagnostics port was loopback-only);
    # the Rust API is reachable only through nginx, so it must publish no
    # host ports at all. If it ever gains one, the loopback guard below
    # still applies.
    text = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "\n  backend:" not in text, (
        "the Python backend service was retired in Phase 9a; public traffic "
        "must enter via nginx -> rust, never a directly published backend"
    )
    entries = _published_ports("rust")
    assert entries == [], (
        "the Rust API must publish no host ports at all — public traffic "
        "must enter via nginx only. A loopback-only rust port would still "
        "be a second entrypoint the nginx transport binding does not govern."
    )
    for entry in entries:  # unreachable while entries == []; defense in depth
        assert _LOOPBACK_BIND.match(entry), (
            f"rust port mapping {entry!r} must stay loopback-only "
            "(public traffic must enter via nginx)"
        )


def test_env_example_documents_loopback_nginx_bind():
    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    m = re.search(r"^NGINX_BIND=(.*)$", text, re.M)
    assert m is not None, ".env.example must document NGINX_BIND (issue #201)"
    assert m.group(1).strip() == "127.0.0.1", (
        "NGINX_BIND in .env.example must default to loopback"
    )


def test_security_md_documents_tls_terminator_requirement():
    text = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "Transport encryption" in text, (
        "SECURITY.md must document the TLS-terminator requirement"
    )
    limitations = text.split("## Known limitations", 1)[-1]
    assert "TLS" in limitations or "plaintext" in limitations.lower(), (
        "the Known-limitations list must carry the transport-encryption "
        "entry (issue #201)"
    )
