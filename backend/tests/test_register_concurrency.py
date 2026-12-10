"""Regression tests for #139: concurrent duplicate registrations.

Sequential duplicates already returned 409 / the next slug suffix, but two
requests that both passed the pre-checks raced to the DB unique constraints
(users.email, organizations.slug) and the loser got an unhandled
IntegrityError (500). These tests reproduce that interleaving deterministically
by committing a competitor row through the request's own session between the
app's pre-checks and its flush (via a patched _unique_slug, the seam that runs
exactly in that window), then asserting the loser gets 409 (email) or a fresh
suffixed slug (org), never a 500.
"""
from sqlalchemy import func, select

from app.api.v1 import auth as auth_module
from app.core.database import AsyncSessionLocal
from app.models import Organization, User


def _register_payload(email: str, org_name: str) -> dict:
    return {
        "email": email,
        "password": "supersecret1",
        "full_name": "Racer",
        "org_name": org_name,
    }


async def test_register_concurrent_duplicate_email_conflicts_not_500(client, monkeypatch):
    """A competitor registering the same email between the pre-check and the
    flush must surface as 409 "Email already registered", not a 500."""
    real_unique_slug = auth_module._unique_slug
    injected = False

    async def racing_unique_slug(db, base):
        nonlocal injected
        if not injected:
            injected = True
            # Competitor wins the race for this email after our email pre-check
            # ran but before our flush: commit it, then return the real slug.
            db.add(
                User(
                    email="racer@test.io",
                    hashed_password="competitor-hash",
                    full_name="Competitor",
                )
            )
            await db.flush()
            await db.commit()
        return await real_unique_slug(db, base)

    monkeypatch.setattr(auth_module, "_unique_slug", racing_unique_slug)
    resp = await client.post(
        "/api/v1/auth/register", json=_register_payload("racer@test.io", "Race Org")
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Email already registered"

    async with AsyncSessionLocal() as db:
        user_count = await db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.email == "racer@test.io")
        )
        org_count = await db.scalar(select(func.count()).select_from(Organization))
    assert user_count == 1
    # The loser's org must roll back with its user: no orphan workspace.
    assert org_count == 0


async def test_register_concurrent_slug_collision_retries_with_suffix(client, monkeypatch):
    """A competitor taking the base slug between the slug pre-check and the
    flush must retry allocation and succeed with the next suffix (201)."""
    real_unique_slug = auth_module._unique_slug
    injected = False

    async def racing_unique_slug(db, base):
        nonlocal injected
        if not injected:
            injected = True
            # Competitor wins the race for the base slug after our slug
            # pre-check ran but before our flush: commit it, then hand back
            # the now-stale slug we computed before the competitor landed.
            db.add(
                Organization(
                    name="Competitor", slug=base, plan="free", max_monitors=3
                )
            )
            await db.flush()
            await db.commit()
            return base
        return await real_unique_slug(db, base)

    monkeypatch.setattr(auth_module, "_unique_slug", racing_unique_slug)
    resp = await client.post(
        "/api/v1/auth/register", json=_register_payload("racer@test.io", "Race Org")
    )
    assert resp.status_code == 201, resp.text

    async with AsyncSessionLocal() as db:
        slugs = (
            await db.scalars(select(Organization.slug).order_by(Organization.slug))
        ).all()
        emails = (await db.scalars(select(User.email))).all()
    assert slugs == ["race-org", "race-org-2"]
    assert emails == ["racer@test.io"]
