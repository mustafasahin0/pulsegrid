"""Regression tests for issue #81: dangerous URL schemes on repo_url / status_url.

Service ``repo_url`` and external-dependency ``status_url`` are rendered
verbatim as ``<a href>`` targets in the dashboard, so the API must only
accept absolute http(s) URLs. These tests cover the full battery on both
fields and both write paths (create / patch):

- javascript: / data: / vbscript: / file: schemes  -> 422 (stored
  click-XSS / phishing vectors)
- scheme-relative (``//host``) and path-relative (``/path``) values -> 422
  (the browser resolves them against the dashboard origin)
- embedded whitespace / control characters -> 422 (browsers strip tabs and
  newlines inside URLs, so "java\\nscript:" would execute; what we validate
  must be exactly what navigates)
- scheme with no host (``https://``) -> 422
- absolute http(s) URLs (any scheme case) -> accepted and stored verbatim
- explicit null still clears the field (nullable contract unchanged)
- a rejected patch leaves the stored value untouched
"""

# Values that must never be storable on repo_url / status_url.
DANGEROUS_URLS = [
    "javascript:alert(document.domain)",
    "JaVaScRiPt:alert(document.domain)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    "file:///etc/passwd",
    "//evil.example.com/phishing",  # scheme-relative
    "/relative/path",  # path-relative
    "java\nscript:alert(1)",  # browsers strip the newline -> javascript:
    " https://example.com",  # leading whitespace (browsers trim it)
    "https://example.com\t",  # trailing tab
    "https://",  # scheme with no host
    "http://",
]

# Absolute http(s) URLs that must keep working (scheme is case-insensitive).
SAFE_URLS = [
    "https://github.com/acme/checkout",
    "http://status.example.com",
    "HTTPS://Git.Example.COM/Repo",
    "https://gitlab.example.com:8443/group/project",
]


# --- Services: repo_url ---------------------------------------------------------
async def test_service_repo_url_rejects_dangerous_values_on_create(auth_client):
    for url in DANGEROUS_URLS:
        resp = await auth_client.post(
            "/api/v1/services", json={"name": "Svc Reject", "repo_url": url}
        )
        assert resp.status_code == 422, (url, resp.text)


async def test_service_repo_url_accepts_http_https_on_create(auth_client):
    for i, url in enumerate(SAFE_URLS):
        resp = await auth_client.post(
            "/api/v1/services", json={"name": f"Svc Safe {i}", "repo_url": url}
        )
        assert resp.status_code == 201, (url, resp.text)
        # Stored verbatim — validation never rewrites user data.
        assert resp.json()["repo_url"] == url


async def test_service_repo_url_omitted_and_null_still_work(auth_client):
    resp = await auth_client.post("/api/v1/services", json={"name": "Svc Bare"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["repo_url"] is None

    resp = await auth_client.post(
        "/api/v1/services", json={"name": "Svc Null", "repo_url": None}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["repo_url"] is None


async def test_service_repo_url_patch_validation(auth_client):
    created = await auth_client.post(
        "/api/v1/services", json={"name": "Svc Patch", "repo_url": None}
    )
    assert created.status_code == 201, created.text
    sid = created.json()["id"]

    for url in DANGEROUS_URLS:
        resp = await auth_client.patch(
            f"/api/v1/services/{sid}", json={"repo_url": url}
        )
        assert resp.status_code == 422, (url, resp.text)

    # Rejected patches must not have mutated the stored value.
    unchanged = await auth_client.get(f"/api/v1/services/{sid}")
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["repo_url"] is None

    for url in SAFE_URLS:
        patched = await auth_client.patch(
            f"/api/v1/services/{sid}", json={"repo_url": url}
        )
        assert patched.status_code == 200, (url, patched.text)
        assert patched.json()["repo_url"] == url

    # The nullable contract is unchanged: explicit null still clears.
    cleared = await auth_client.patch(
        f"/api/v1/services/{sid}", json={"repo_url": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["repo_url"] is None


# --- External dependencies: status_url -------------------------------------------
BASE = "/api/v1/external-dependencies"


async def test_dependency_status_url_rejects_dangerous_values_on_create(auth_client):
    for url in DANGEROUS_URLS:
        resp = await auth_client.post(BASE, json={"name": "Dep Reject", "status_url": url})
        assert resp.status_code == 422, (url, resp.text)


async def test_dependency_status_url_accepts_http_https_on_create(auth_client):
    for i, url in enumerate(SAFE_URLS):
        resp = await auth_client.post(
            BASE, json={"name": f"Dep Safe {i}", "status_url": url}
        )
        assert resp.status_code == 201, (url, resp.text)
        assert resp.json()["status_url"] == url


async def test_dependency_status_url_omitted_and_null_still_work(auth_client):
    resp = await auth_client.post(BASE, json={"name": "Dep Bare"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["status_url"] is None

    resp = await auth_client.post(BASE, json={"name": "Dep Null", "status_url": None})
    assert resp.status_code == 201, resp.text
    assert resp.json()["status_url"] is None


async def test_dependency_status_url_patch_validation(auth_client):
    created = await auth_client.post(
        BASE, json={"name": "Dep Patch", "status_url": None}
    )
    assert created.status_code == 201, created.text
    did = created.json()["id"]

    for url in DANGEROUS_URLS:
        resp = await auth_client.patch(f"{BASE}/{did}", json={"status_url": url})
        assert resp.status_code == 422, (url, resp.text)

    unchanged = await auth_client.get(f"{BASE}/{did}")
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["status_url"] is None

    for url in SAFE_URLS:
        patched = await auth_client.patch(f"{BASE}/{did}", json={"status_url": url})
        assert patched.status_code == 200, (url, patched.text)
        assert patched.json()["status_url"] == url

    cleared = await auth_client.patch(f"{BASE}/{did}", json={"status_url": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["status_url"] is None
