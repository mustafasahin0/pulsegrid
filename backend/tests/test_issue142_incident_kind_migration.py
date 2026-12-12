"""Issue #142: migration 0058 adds ``incidents.kind`` and repairs stranded rows.

Two claims in that migration are worth pinning down beyond "the SQL runs":

* the **backfill** must mark exactly the incidents the worker opened from the
  TLS path and nothing else. It recognises them by the title signature, which
  is the only handle on rows created before ``kind`` existed. Under-marking is
  the harmful direction — a row that should have been marked and was not stays
  invisible to the dedupe and gets a duplicate stacked beside it — so both ends
  are asserted here, not just the positive case;
* the revision must chain onto ``0057`` as the **single head**. #137 landed
  0057 shortly before this fix, and a second revision claiming the same
  ``down_revision`` would fork the chain and break ``alembic upgrade head``.

The backfill test executes the migration's own statement, imported from the
revision file (its name starts with a digit, so it cannot be imported
normally), against a populated ``incidents`` table rather than asserting on the
rule in prose — the pattern ``test_issue137_migration_dedup.py`` established.
Rows are seeded with ``kind=NULL``, which is precisely the state ``upgrade()``
leaves between its ``add_column`` and its ``UPDATE``; ``monitor_id`` is left
NULL because the backfill is a title-only match and SQLite does not enforce the
one-of-two-parents comment anyway.

Dialect note: PostgreSQL's ``LIKE`` is case-sensitive for non-ASCII and folds
case for ASCII only if the collation does; SQLite folds ASCII case too. The
signature is lowercase-fixed text and contains no wildcard or quote of its own,
so both dialects match it identically, and a row that somehow does not match
simply keeps its NULL marker — the safe direction. Nothing here asserts case
sensitivity either way, because either outcome is acceptable.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest_asyncio
from sqlalchemy import text

from app import worker
from app.core.database import AsyncSessionLocal, engine
from app.models import Base, Incident, Organization

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0058_incident_kind.py"

_REVISION_RE = re.compile(
    r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE
)
_DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)',
    re.MULTILINE,
)


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(
        "pulsegrid_migration_0058", MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()


@pytest_asyncio.fixture
async def org_id() -> Any:
    """Fresh schema and a real organization to hang legacy incident rows on."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        org = Organization(
            name="Migration Org", slug="migration-org", plan="free", max_monitors=3
        )
        db.add(org)
        await db.commit()
        yield org.id


async def _seed_legacy(org_id: int, titles: list[str]) -> dict[str, int]:
    """Insert pre-#142 incident rows (``kind`` NULL); return id by title."""
    ids: dict[str, int] = {}
    async with AsyncSessionLocal() as db:
        for title in titles:
            row = Incident(
                org_id=org_id,
                title=title,
                severity="minor",
                status="investigating",
            )
            db.add(row)
            await db.flush()
            ids[title] = row.id
        await db.commit()
    return ids


async def _kind_by_id(row_id: int) -> str | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            text("SELECT kind FROM incidents WHERE id = :i"), {"i": row_id}
        )


async def _run_backfill() -> None:
    """Execute the migration's own UPDATE statement, verbatim."""
    async with engine.begin() as conn:
        await conn.exec_driver_sql(MIGRATION._BACKFILL_SSL_WARNING_SQL)


# --- The backfill marks exactly the worker's SSL signature -----------------------


async def test_backfill_marks_only_the_workers_ssl_signature(org_id):
    """Legacy rows with the worker's title signature gain the marker; none else."""
    ssl_under_old_name = "Stranded Site: SSL certificate expiring soon"
    ssl_under_new_name = "Renamed Site: SSL certificate expiring soon"
    down_incident = "Downed Site is down"
    operator_other = "Operator declared an outage"
    operator_lookalike = "Lookalike Site: SSL certificate expiring soon"

    ids = await _seed_legacy(
        org_id,
        [
            ssl_under_old_name,
            ssl_under_new_name,
            down_incident,
            operator_other,
            operator_lookalike,
        ],
    )

    await _run_backfill()

    # Every row carrying the worker's exact title signature is marked, whether
    # or not its monitor has since been renamed — that is what repairs the rows
    # #142 stranded.
    assert await _kind_by_id(ids[ssl_under_old_name]) == "ssl_warning", (
        "a row stranded by the rename kept its NULL marker: it stays invisible "
        "to the dedupe, so the next check stacks a duplicate beside it"
    )
    assert await _kind_by_id(ids[ssl_under_new_name]) == "ssl_warning"
    assert await _kind_by_id(ids[operator_lookalike]) == "ssl_warning"

    # Nothing else is. A worker-opened down incident or an unrelated declared
    # incident keeps its NULL marker, so the down-incident bookkeeping still
    # sees it as "an incident is already open" exactly as it did before.
    assert await _kind_by_id(ids[down_incident]) is None, (
        "the backfill over-marked: a '<name> is down' row must not be read as "
        "the SSL warning, or the down-incident bookkeeping stops seeing it"
    )
    assert await _kind_by_id(ids[operator_other]) is None


async def test_backfill_is_a_no_op_when_no_title_matches(org_id):
    """No row is marked unless its title ends with the exact signature."""
    ids = await _seed_legacy(
        org_id,
        [
            "Nothing here is an SSL warning",
            "SSL certificate expiring soon",  # signature without the colon
            "SSL CERTIFICATE EXPIRING SOON",  # wrong case, no colon
        ],
    )

    await _run_backfill()

    for title in ids:
        assert await _kind_by_id(ids[title]) is None, (
            f"the backfill marked a row that is not the worker's warning: {title!r}"
        )


async def test_backfill_is_idempotent():
    """Re-running the statement marks nothing that is not already marked.

    A deploy that replayed the migration (or a partial-transaction retry) must
    not change any row, and an already-marked row must survive it unchanged.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        org = Organization(
            name="Idempotence Org",
            slug="idempotence-org",
            plan="free",
            max_monitors=3,
        )
        db.add(org)
        await db.commit()
        org_id = org.id

    ids = await _seed_legacy(org_id, ["Once Site: SSL certificate expiring soon"])

    await _run_backfill()
    first = await _kind_by_id(ids["Once Site: SSL certificate expiring soon"])
    await _run_backfill()
    second = await _kind_by_id(ids["Once Site: SSL certificate expiring soon"])

    assert first == "ssl_warning"
    assert second == first


# --- The worker and the migration must agree on the marker -----------------------


def test_migration_marker_constants_match_the_worker():
    """The backfill and the queries are looking for the same two things.

    A drift here is silent and total: the migration would stamp one string and
    every lifecycle query would match another, so no legacy row would ever be
    recognised as the worker's warning — the exact stranding #142 fixes.
    """
    assert MIGRATION.SSL_INCIDENT_KIND == worker.SSL_INCIDENT_KIND
    assert (
        MIGRATION.SSL_INCIDENT_TITLE_SUFFIX == worker.SSL_INCIDENT_TITLE_SUFFIX
    )
    # The backfill's WHERE clause must actually use the signature, not a
    # one-off copy of it that could drift away from ``ssl_incident_title``.
    assert MIGRATION._BACKFILL_SSL_WARNING_SQL.endswith(
        f"WHERE title LIKE '%{worker.SSL_INCIDENT_TITLE_SUFFIX}'"
    )


# --- The revision chains onto 0057 as the single head ----------------------------


def _revisions() -> dict[str, str | None]:
    """``{revision: down_revision}`` for every file in the versions directory."""
    found: dict[str, str | None] = {}
    for path in sorted(VERSIONS_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        revision = _REVISION_RE.search(source)
        assert revision is not None, f"{path.name} declares no revision"
        down = _DOWN_REVISION_RE.search(source)
        assert down is not None, f"{path.name} declares no down_revision"
        found[revision.group(1)] = down.group(1)
    return found


def test_0058_chains_onto_0057_without_forking_it():
    """0058's own chain facts, stated so the next migration cannot break them.

    Only two things here are 0058's to assert: it sits directly on 0057, and
    nothing else branches off 0057. Both stay true forever. The global
    guarantees — exactly one head, and a linear chain with no orphan or cycle —
    live in ``test_issue137_migration_dedup.py``, which #142 had to strengthen
    because its ``heads == {"0057"}`` literal failed the moment a second
    revision chained on. Duplicating that check here with ``0058`` hardcoded as
    the tip would just recreate the same brittle failure for #143.
    """
    revisions = _revisions()
    assert revisions.get("0058") == "0057", (
        "0058 must chain directly onto the head #137 landed, or "
        "'alembic upgrade head' forks"
    )
    # No fork off 0057: 0058 is the only revision that may claim it as parent.
    assert [r for r, d in revisions.items() if d == "0057"] == ["0058"]
    # Every file in the directory contributes exactly one distinct revision id.
    assert len(revisions) == len(list(VERSIONS_DIR.glob("*.py")))


def test_0058_is_additive_and_deletes_nothing():
    """Unlike 0057, this migration adds a nullable column with no constraint.

    An additive unique constraint or index would FAIL on a populated table that
    already holds duplicates, forcing a survivor rule and — on an alerting
    path — the risk of deleting the only active incident row. ``kind`` is a
    plain nullable marker read through OR-ed predicates, so the migration
    cannot fail on populated data and removes nothing.
    """
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    upgrade_body = source.split("def upgrade()")[1].split("def downgrade()")[0]
    assert "add_column" in upgrade_body
    assert "_BACKFILL_SSL_WARNING_SQL" in upgrade_body
    for forbidden in ("create_unique_constraint", "create_index", "DELETE", "delete"):
        assert forbidden not in upgrade_body, (
            f"0058 must stay additive and must not remove rows — found "
            f"{forbidden!r} in upgrade()"
        )
