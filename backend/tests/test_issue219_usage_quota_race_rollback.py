"""Regression tests for #219: a racing first usage read 500s the loser.

``_get_or_provision_quota`` auto-provisions the org's ``org_quotas`` row on
its first read. The UNIQUE constraint on ``org_id`` keeps that provisioning
duplicate-free, but this module used to claim it made concurrent first-reads
"race-safe" — which it does not. Clearing the loser's failed INSERT needs
``Session.rollback()``, and rollback expires *every* persistent instance in
the session, including the ``Organization`` that ``get_current_org`` loaded
on the same request session (``database.py`` sets ``expire_on_commit=False``
but leaves ``expire_on_rollback`` at SQLAlchemy's default ``True``).
Attribute access on an expired instance in an async session triggers an
implicit lazy refresh outside a greenlet context → ``MissingGreenlet``,
wrapped in ``StatementError`` → an unhandled 500 on the loser's request only.

Both callers are affected, and both are covered below:

* ``GET /usage/summary`` read ``org.id`` (the per-model count filter),
  ``org.max_monitors`` (the billing-owned monitors limit) and ``org.plan``
  (``plan_tier``) *after* the helper returned.
* ``PATCH /usage/quotas`` passed ``org.id`` into ``record_audit`` *after*
  the helper returned.

The fix captures every ``Organization`` column an endpoint needs into locals
*before* calling the helper, following the rule ``auth.py``'s register race
handler already documents: "after a rollback the previous attempt's objects
are expired, so they must never be reused."

Reproducing the race on this suite's engine: the app engine is ``StaticPool``
(one shared connection), so two sessions cannot genuinely interleave and a
real concurrent INSERT is unprovable here. Instead the provisioning flush is
wrapped so a separate winner session commits its ``OrgQuota`` row in the
window between the helper's SELECT and its flush, and the loser's flush then
raises the ``IntegrityError`` the UNIQUE constraint would have raised — the
same interleaving production PostgreSQL produces, driven deterministically.
"""
import sqlite3

from sqlalchemy import func, select
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import usage as usage_module
from app.core.database import AsyncSessionLocal
from app.models import AuditLog, Organization, OrgQuota

SUMMARY = "/api/v1/usage/summary"
QUOTAS = "/api/v1/usage/quotas"

#: conftest's registered org is the free plan with 3 monitors, and the
#: auto-provisioned quotas row ships these metering defaults (#93).
FREE_PLAN = "free"
FREE_MAX_MONITORS = 3
DEFAULT_MAX_MEMBERS = 20


class _RaceWindow:
    """Install a one-shot provisioning race on the next flush.

    The first flush carrying a pending ``OrgQuota`` is intercepted: a
    separate (winner) session commits its quotas row for the same org, then
    the loser's flush raises the ``IntegrityError`` the UNIQUE constraint
    would have produced. That is exactly the window a concurrent first-read
    occupies — after the helper's SELECT, before its INSERT.

    ``fired`` must be asserted by the caller: a test that silently never
    hit the race would pass for the wrong reason.
    """

    def __init__(self, monkeypatch, org_id: int):
        self.org_id = org_id
        self.fired = False
        real_flush = AsyncSession.flush
        # ``window`` rather than ``self``: the patched flush's own first
        # argument is the *session*, and naming it ``self`` would shadow
        # this window.
        window = self

        async def racing_flush(session, *args, **kwargs):
            if not window.fired and any(
                isinstance(obj, OrgQuota) for obj in session.new
            ):
                window.fired = True
                async with AsyncSessionLocal() as winner_db:
                    winner_db.add(OrgQuota(org_id=window.org_id))
                    await winner_db.commit()
                raise IntegrityError(
                    "INSERT INTO org_quotas (org_id) VALUES (?)",
                    {"org_id": window.org_id},
                    sqlite3.IntegrityError(
                        "UNIQUE constraint failed: org_quotas.org_id"
                    ),
                )
            return await real_flush(session, *args, **kwargs)

        monkeypatch.setattr(AsyncSession, "flush", racing_flush)


async def _org_id() -> int:
    """The id of the single org conftest's registration created."""
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.id))


async def _quota_row_count() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(OrgQuota)) or 0


def _resource(summary: dict, name: str) -> dict:
    return next(r for r in summary["resources"] if r["resource"] == name)


# --- The two affected callers ---------------------------------------------------


async def test_summary_race_loser_returns_200_not_500(auth_client, monkeypatch):
    """``GET /usage/summary`` survives losing the provisioning race.

    Pre-fix this read ``org.id``, ``org.max_monitors`` and ``org.plan`` off
    the instance the helper's rollback had just expired, and the first
    attribute access raised ``MissingGreenlet`` (HTTP 500). The captured
    locals must report the same billing-owned values a non-racy read does —
    the helper never writes the org row, so capturing early cannot go stale.
    """
    race = _RaceWindow(monkeypatch, await _org_id())

    resp = await auth_client.get(SUMMARY)

    assert resp.status_code == 200, resp.text
    assert race.fired is True, "the race window never opened"
    body = resp.json()
    assert body["plan_tier"] == FREE_PLAN
    monitors = _resource(body, "monitors")
    assert monitors["limit"] == FREE_MAX_MONITORS
    assert monitors["used"] == 0
    # The members limit comes from the *winner's* auto-provisioned row, so
    # the loser really did re-read it rather than 500 or duplicate it.
    assert _resource(body, "members")["limit"] == DEFAULT_MAX_MEMBERS
    assert await _quota_row_count() == 1


async def test_patch_quotas_race_loser_returns_200_not_500(auth_client, monkeypatch):
    """``PATCH /usage/quotas`` survives losing the provisioning race.

    Pre-fix this handed the expired instance's ``org.id`` to
    ``record_audit``, raising ``MissingGreenlet`` before the audit row was
    ever staged. The audit trail must still land, on the right org.
    """
    org_id = await _org_id()
    race = _RaceWindow(monkeypatch, org_id)

    resp = await auth_client.patch(QUOTAS, json={"max_members": 42})

    assert resp.status_code == 200, resp.text
    assert race.fired is True, "the race window never opened"
    assert resp.json()["max_members"] == 42

    async with AsyncSessionLocal() as db:
        audits = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action == "org_quota.update")
            )
        ).all()
    assert len(audits) == 1, "the race-loser PATCH lost its audit row"
    assert audits[0].org_id == org_id
    assert await _quota_row_count() == 1


# --- The helper's contract, and the happy path ----------------------------------


async def test_race_loser_still_rolls_back_and_returns_winner_row(
    auth_client, monkeypatch
):
    """The helper's race-loser path is intact after the fix.

    Guards against a "fix" that dodges the 500 by dropping the rollback:
    the loser must still clear its failed INSERT, return the winner's row,
    and leave exactly one row. It also pins *why* both endpoints capture
    their Organization columns first — the rollback expires ``org``.
    """
    org_id = await _org_id()
    race = _RaceWindow(monkeypatch, org_id)

    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)  # as get_current_org does
        quota = await usage_module._get_or_provision_quota(db, org)

        assert race.fired is True, "the race window never opened"
        assert quota.org_id == org_id
        expired = sa_inspect(org).expired_attributes
        assert expired, "rollback no longer expires org — re-derive #219"
        assert {"id", "plan", "max_monitors"} <= set(expired)

    assert await _quota_row_count() == 1


async def test_non_racing_first_read_still_provisions_once(auth_client):
    """The ordinary first read is unchanged: one auto-provisioned row.

    The captured locals must not disturb the happy path, and a second read
    must reuse the same row rather than provisioning again.
    """
    first = await auth_client.get(SUMMARY)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["plan_tier"] == FREE_PLAN
    assert _resource(body, "monitors")["limit"] == FREE_MAX_MONITORS
    assert _resource(body, "members")["limit"] == DEFAULT_MAX_MEMBERS

    second = await auth_client.get(SUMMARY)
    assert second.status_code == 200, second.text
    assert await _quota_row_count() == 1
