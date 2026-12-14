r"""Issue #246: the ASCII-only fingerprint tokenizer collapsed every
non-Latin-script incident title onto one recurrence cluster.

Held-out tests derived from the **issue body**, not from the fix:

Consequence 1 (clusters) — ``incident_fingerprint`` hashes the joined
tokens, and ``record_incident_recurrence`` upserts on
``(org_id, fingerprint)``, so every non-Latin title on one monitor
landed in a single ``incident_clusters`` row: ``occurrence_count`` was
incremented for events that are not repeats of each other and ``title``
kept whichever occurrence was seen first. The issue's own reproduction
is pinned here verbatim — ``数据库宕机`` and ``网络超时`` on monitor 7
both fingerprinted to ``m7:68f7039635651826``, as did the Cyrillic pair
``Сервер недоступен`` / ``Таймаут соединения``.

Consequence 2 (similarity) — ``title_similarity`` returned ``1.0`` for
the degenerate empty-token case, so ``GET /incidents/{id}/similar``
reported two completely different non-Latin titles as
``similarity=1.0, same_fingerprint=true``.

Two further properties the issue's own "suggested fix direction" would
have broken or left unproven, both pinned here:

* The tokenizer must stay **exactly** as ASCII-preserving as the old
  ``[a-z0-9]+`` class — in particular ``database_down`` must still be
  two tokens. The issue suggests matching ``\\w``, which includes the
  underscore and would silently re-tokenize every underscore-containing
  title; ``[^\W_]+`` (``\\w`` minus underscore) is used instead.
* Pure-ASCII fingerprints must be **unchanged**, so already-stored ASCII
  clusters keep their history. The digests below were computed with the
  pre-fix ``[a-z0-9]+`` pattern and are pinned literally; any future
  tokenizer change that moves an ASCII fingerprint fails here. This is
  what makes accepting cluster re-formation (rather than versioning the
  fingerprint scheme) safe.

Measured split against the unfixed head (``origin/main`` = ``ee17c0e``,
``_TOKEN_RE = re.compile(r"[a-z0-9]+")``): **9 of these 16 tests fail**
and all 9 are the bug-reproducing ones —

    test_issue_reproduction_pairs_now_tokenize
    test_issue_reproduction_pairs_no_longer_collide
    test_every_script_named_in_the_issue_yields_distinct_fingerprints
    test_distinct_nonlatin_titles_are_not_similar
    test_degenerate_branch_only_covers_titles_with_no_alphanumerics
    test_distinct_nonlatin_incidents_get_separate_clusters
    test_repeating_a_nonlatin_title_still_increments_one_cluster
    test_similar_endpoint_does_not_call_nonlatin_titles_identical
    test_tokenizer_pattern_is_unicode_word_runs_minus_underscore

The other 7 pass at *both* heads on purpose and are preservation /
positive-control tests, not bug reproductions: the four ASCII-preservation
pins (underscore-per-word tokenization, punctuation separation, the
literally-pinned ASCII digests, source prefixes) would be *wrong* if they
failed pre-fix, since failing there would mean the fix moved an ASCII
fingerprint. The three controls (same-title similarity stays 1.0,
normalization still applies to non-Latin titles, one-sided tokenization
still returns 0.0) prove the fix corrected the collapse without breaking
legitimate recurrence or the ``if not tokens_a or not tokens_b`` branch.
"""

from app.core.recurrence import (
    incident_fingerprint,
    normalize_tokens,
    title_similarity,
)

BASE = "/api/v1"

# The digest the issue body reports for every non-Latin title on monitor 7.
ISSUE_COLLISION_DIGEST = "m7:68f7039635651826"

# The issue body's two reproduction pairs.
CJK_A, CJK_B = "数据库宕机", "网络超时"  # "database down" / "network timeout"
CYR_A, CYR_B = "Сервер недоступен", "Таймаут соединения"

# Pure-ASCII fingerprints computed with the PRE-FIX ``[a-z0-9]+`` pattern.
# Pinned literally: these must not move, or stored clusters lose history.
# (7, None, ...) unless stated otherwise.
ASCII_FINGERPRINTS_AT_UNFIXED_HEAD = {
    ("API is down", 7): "m7:fe7c182f9f997d64",
    ("is DOWN api!!", 7): "m7:fe7c182f9f997d64",
    ("Database connection timeout", 7): "m7:45907ef80589d2a7",
    ("API is slow", 7): "m7:db2c7855967a1506",
    ("Database disk full", 7): "m7:f947819ba41b15cd",
    ("Web-01 high CPU", 7): "m7:9bdf542cf2defb77",
    ("API-500s!!", 7): "m7:7aef7e8e6b96de52",
    ("5xx errors on /api/v1/checkout", 7): "m7:bb924ecb79c22995",
}


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _list_clusters(auth_client) -> list[dict]:
    resp = await auth_client.get(f"{BASE}/incident-clusters")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _similar(auth_client, incident_id: int):
    return await auth_client.get(f"{BASE}/incidents/{incident_id}/similar")


# --- Consequence 1: the tokenizer no longer collapses non-Latin titles -----------
def test_issue_reproduction_pairs_now_tokenize():
    """The issue body's exact reproduction: both pairs must yield tokens."""
    assert normalize_tokens(CJK_A) != ()
    assert normalize_tokens(CJK_B) != ()
    assert normalize_tokens(CYR_A) != ()
    assert normalize_tokens(CYR_B) != ()


def test_issue_reproduction_pairs_no_longer_collide():
    """The issue's pinned collision digest must be unreachable."""
    for title in (CJK_A, CJK_B, CYR_A, CYR_B):
        fp = incident_fingerprint(7, None, title)
        assert fp != ISSUE_COLLISION_DIGEST, (
            f"{title!r} still fingerprints to the issue's collision digest"
        )
    # And the two pairs are distinct from each other.
    assert incident_fingerprint(7, None, CJK_A) != incident_fingerprint(
        7, None, CJK_B
    )
    assert incident_fingerprint(7, None, CYR_A) != incident_fingerprint(
        7, None, CYR_B
    )


def test_every_script_named_in_the_issue_yields_distinct_fingerprints():
    """CJK, Cyrillic, Greek, Arabic, Hebrew, Thai and Devanagari — the
    scripts the issue body lists — must not share one digest on a target."""
    per_script = {
        "CJK": (CJK_A, CJK_B),
        "Cyrillic": (CYR_A, CYR_B),
        "Greek": ("Ο διακοπτής είναι εκτός", "Το δίκτυο υπερφορτώθηκε"),
        "Arabic": ("الخادم معطل", "انتهت مهلة الشبكة"),
        "Hebrew": ("השרת מושתק", "תם הזמן רשת"),
        "Thai": ("เซิร์ฟเวอร์ล่ม", "เครือข่ายหมดเวลา"),
        "Devanagari": ("सर्वर अनुपलब्ध है", "नेटवर्क टाइमआउट"),
    }
    digests: list[str] = []
    for script, (a, b) in per_script.items():
        assert normalize_tokens(a) != (), f"{script} title A yielded no tokens"
        assert normalize_tokens(b) != (), f"{script} title B yielded no tokens"
        assert normalize_tokens(a) != normalize_tokens(b), (
            f"{script}: two different incidents tokenized identically"
        )
        fa = incident_fingerprint(7, None, a)
        fb = incident_fingerprint(7, None, b)
        assert fa != fb, f"{script}: two different incidents share a fingerprint"
        digests.extend([fa, fb])
    # No digest repeats across the whole sweep — the old code put all 14
    # titles on this one digest.
    assert len(set(digests)) == len(digests), (
        f"digest collision across scripts: {sorted(digests)}"
    )


# --- The \w+ trap: ASCII tokenization must be preserved exactly -----------------
def test_underscore_titles_still_tokenize_per_word():
    r"""The guard against the issue's suggested ``\w`` pattern.

    ``\\w`` includes the underscore, so ``\\w+`` would turn
    ``database_down`` into ONE token. The issue's own suggestion would
    therefore silently change the fingerprint of every underscore-
    containing ASCII title — a far more common input than the non-Latin
    case being fixed. ``[^\W_]+`` (word chars minus underscore) keeps
    these at two and three tokens respectively.
    """
    assert normalize_tokens("database_down") == ("database", "down")
    assert normalize_tokens("a_b_c") == ("a", "b", "c")
    assert normalize_tokens("some_title_here") == ("here", "some", "title")


def test_ascii_punctuation_separation_unchanged():
    """The behaviour the pre-existing suite pins, restated so a Unicode
    tokenizer cannot quietly drop it."""
    assert normalize_tokens("Down: API server! api SERVER down") == (
        "api",
        "down",
        "server",
    )
    assert normalize_tokens("Web-01 high CPU") == ("01", "cpu", "high", "web")
    assert normalize_tokens("API-500s!!") == ("500s", "api")
    assert normalize_tokens("") == ()
    assert normalize_tokens("!!! ???") == ()


def test_ascii_fingerprints_are_bit_identical_to_the_unfixed_head():
    """Migration safety, measured rather than asserted.

    These digests were produced by the pre-fix ``[a-z0-9]+`` pattern.
    Because they are unchanged, every already-stored pure-ASCII cluster
    keeps its fingerprint and its occurrence history — which is exactly
    why the fix accepts cluster re-formation instead of adding a
    fingerprint scheme version (a version prefix would orphan the
    healthy ASCII clusters too).
    """
    for (title, monitor_id), expected in ASCII_FINGERPRINTS_AT_UNFIXED_HEAD.items():
        assert incident_fingerprint(monitor_id, None, title) == expected, (
            f"ASCII fingerprint for {title!r} moved — stored clusters would "
            "lose their history"
        )


def test_source_prefixes_unchanged():
    """The ``<source>:<digest>`` shape and its prefixes are untouched."""
    assert incident_fingerprint(None, 3, "job missed check-in").startswith("h3:")
    assert incident_fingerprint(None, None, "pager alert").startswith("none:")
    assert incident_fingerprint(7, None, "x").startswith("m7:")


# --- Consequence 2: similarity no longer reports unrelated titles as identical ---
def test_distinct_nonlatin_titles_are_not_similar():
    """Issue consequence 2 at unit level: the pairs that used to score
    1.0 must no longer score 1.0."""
    assert title_similarity(CJK_A, CJK_B) != 1.0
    assert title_similarity(CYR_A, CYR_B) != 1.0
    # Disjoint token sets → Jaccard 0.0, the same answer the ASCII path
    # has always given for unrelated titles.
    assert title_similarity(CJK_A, CJK_B) == 0.0
    assert title_similarity(CYR_A, CYR_B) == 0.0


def test_same_nonlatin_title_still_reports_identical():
    """The positive control: a genuine repeat must still score 1.0, or
    the fix would have destroyed recurrence rather than corrected it."""
    assert title_similarity(CYR_A, f"{CYR_A.lower()}  !") == 1.0
    assert title_similarity(CJK_A, CJK_A) == 1.0


def test_normalization_still_applies_to_nonlatin_titles():
    """Case, punctuation, word order and dedupe must keep working for the
    scripts the old tokenizer ignored — otherwise repeats would stop
    clustering and the recurring-incident panel would never increment."""
    # Cyrillic has case; order and punctuation must not matter.
    assert incident_fingerprint(7, None, CYR_A) == incident_fingerprint(
        7, None, f"{CYR_A.lower()}  {CYR_A.split()[0]}!"
    )
    # Dedupe + sort: token order is irrelevant.
    assert normalize_tokens(f"{CYR_A} {CYR_B}") == tuple(
        sorted(set(normalize_tokens(CYR_A)) | set(normalize_tokens(CYR_B)))
    )


# --- The degenerate empty-token branch, made intentional ------------------------
def test_degenerate_branch_only_covers_titles_with_no_alphanumerics():
    """After the tokenizer fix an empty tuple means the title has no
    alphanumeric character in *any* script, so this residual 1.0 is
    intentional (Jaccard is 0/0 — undefined) rather than the incidental
    false "identical" the issue reported."""
    # Both sides genuinely tokenless → the documented degenerate answer.
    assert title_similarity("", "") == 1.0
    assert title_similarity("!!!", "???") == 1.0
    # One side tokenizes, the other does not → 0.0, NOT the degenerate 1.0.
    # At the unfixed head this returned 1.0 because BOTH sides failed to
    # tokenize, which is the issue's complaint.
    assert title_similarity("!!!", CJK_A) == 0.0
    assert title_similarity(CJK_A, "!!!") == 0.0
    assert title_similarity("", CJK_A) == 0.0


def test_one_sided_tokenization_returns_zero_not_one():
    """Pins the ``if not tokens_a or not tokens_b`` branch's semantics:
    an empty intersection is 0.0, and it must not be confused with the
    both-empty degenerate case."""
    assert title_similarity("api down", "数据库宕机") == 0.0
    assert title_similarity("数据库宕机", "api down") == 0.0
    # A shared token still scores normally across scripts.
    assert title_similarity("api 数据库", "api 网络") > 0.0


# --- End-to-end: the two user-visible consequences through the API --------------
async def test_distinct_nonlatin_incidents_get_separate_clusters(auth_client):
    """Issue consequence 1 end to end: two different non-Latin incidents
    on one monitor must NOT be merged into one cluster row."""
    monitor = await _create_monitor(auth_client, "CJKSvc")
    a = await _create_incident(auth_client, monitor["id"], CJK_A)
    b = await _create_incident(auth_client, monitor["id"], CJK_B)

    assert a["fingerprint"] != b["fingerprint"]
    assert a["fingerprint"] != ISSUE_COLLISION_DIGEST

    clusters = await _list_clusters(auth_client)
    # One cluster per distinct pattern — not a single row carrying an
    # occurrence_count for events that are not repeats of each other.
    assert len(clusters) == 2, [c["title"] for c in clusters]
    assert all(c["occurrence_count"] == 1 for c in clusters), clusters
    assert {c["title"] for c in clusters} == {CJK_A, CJK_B}
    # Each cluster is labelled with its own title, not whichever
    # occurrence happened to be seen first.
    by_fp = {c["fingerprint"]: c for c in clusters}
    assert by_fp[a["fingerprint"]]["title"] == CJK_A
    assert by_fp[b["fingerprint"]]["title"] == CJK_B


async def test_repeating_a_nonlatin_title_still_increments_one_cluster(auth_client):
    """The positive control end to end: recurrence must still work for
    non-Latin titles, or the fix would have traded a wrong pattern count
    for no pattern count at all."""
    monitor = await _create_monitor(auth_client, "CyrvSvc")
    first = await _create_incident(auth_client, monitor["id"], CYR_A)
    # Same title, different case/punctuation → a genuine repeat.
    second = await _create_incident(auth_client, monitor["id"], f"{CYR_A.lower()}!")
    unrelated = await _create_incident(auth_client, monitor["id"], CYR_B)

    assert first["fingerprint"] == second["fingerprint"]
    assert first["fingerprint"] != unrelated["fingerprint"]

    clusters = await _list_clusters(auth_client)
    assert len(clusters) == 2
    assert clusters[0]["occurrence_count"] == 2  # sorted by count desc
    assert clusters[0]["title"] == CYR_A
    assert clusters[1]["occurrence_count"] == 1


async def test_similar_endpoint_does_not_call_nonlatin_titles_identical(auth_client):
    """Issue consequence 2 end to end: ``GET /incidents/{id}/similar``
    must not report two different non-Latin incidents as
    ``similarity=1.0, same_fingerprint=true``."""
    monitor = await _create_monitor(auth_client, "SimSvc")
    target = await _create_incident(auth_client, monitor["id"], CJK_A)
    other = await _create_incident(auth_client, monitor["id"], CJK_B)

    resp = await _similar(auth_client, target["id"])
    assert resp.status_code == 200, resp.text
    results = resp.json()

    # The differently-titled incident must never be reported as an exact
    # fingerprint match of the target.
    for row in results:
        if row["incident"]["id"] == other["id"]:
            assert row["same_fingerprint"] is False, row
            assert row["similarity"] < 1.0, row
    # And no row at all may claim the collision digest.
    assert not any(
        row["incident"]["fingerprint"] == ISSUE_COLLISION_DIGEST for row in results
    )


# --- The pattern itself must stay a plain Unicode word-run regex ---------------
def test_tokenizer_pattern_is_unicode_word_runs_minus_underscore():
    """Pins the chosen pattern so a future edit cannot silently reinstate
    the ASCII-only ``[a-z0-9]+`` class or switch to ``\\w`` (which
    includes ``_`` and would re-tokenize ``database_down``)."""
    from app.core import recurrence

    assert recurrence._TOKEN_RE.pattern == r"[^\W_]+", recurrence._TOKEN_RE.pattern
    # The compiled pattern is Unicode-aware and underscore-free.
    assert recurrence._TOKEN_RE.findall("数据库宕机") == ["数据库宕机"]
    assert recurrence._TOKEN_RE.findall("database_down") == ["database", "down"]
    assert "_" not in "".join(
        recurrence._TOKEN_RE.findall("a_b_数据库_с_é")
    ), "underscore leaked into a token"
