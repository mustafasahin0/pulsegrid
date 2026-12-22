"""Mention parsing, resolution, and email notification for incident comments."""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.mentions import check_mention_cap, parse_mention_ids, resolve_mentions
from app.main import app
from app.models import IncidentCommentMention


async def _create_monitor(auth_client, name="Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id):
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": "DB down", "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _make_member(auth_client, email, name):
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    me = await ac.get("/api/v1/auth/me")
    return ac, me.json()["user"]["id"]


async def _owner_id(auth_client):
    return (await auth_client.get("/api/v1/auth/me")).json()["user"]["id"]


async def _setup(auth_client):
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    return incident


# --- Unit tests ---------------------------------------------------------------

def test_parse_mention_ids_dedup_and_order():
    assert parse_mention_ids("@[Jane Doe]:42 ping @[Bob]:7 and @[Jane Doe]:42") == [42, 7]


@pytest.mark.parametrize(
    "body",
    ["@[Name]", "@[Name]:abc", "@Name", "@[]:5", "plain text", "@[Name]: 5"],
)
def test_malformed_tokens_are_plain_text(body):
    assert parse_mention_ids(body) == []


def test_mention_cap_counts_parsed_not_resolved():
    body = " ".join(f"@[U{i}]:{1000 + i}" for i in range(21))
    with pytest.raises(ValueError, match="Too many mentions"):
        check_mention_cap(body)
    ok = " ".join(f"@[U{i}]:{1000 + i}" for i in range(20))
    check_mention_cap(ok)  # no raise


async def test_resolve_drops_self_unknown_and_non_member(auth_client):
    incident = await _setup(auth_client)
    _, member_id = await _make_member(auth_client, "res@test.io", "Res One")
    owner_id = await _owner_id(auth_client)
    # A user in a different org must be dropped.
    other = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await other.post(
        "/api/v1/auth/register",
        json={"email": "outsider@test.io", "password": "supersecret1",
              "full_name": "Outsider", "org_name": "Outsider Org"},
    )
    other.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    outsider_id = (await other.get("/api/v1/auth/me")).json()["user"]["id"]
    async with AsyncSessionLocal() as db:
        from app.models import Organization

        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        resolved = await resolve_mentions(
            db,
            org_id,
            f"@[Wrong Name]:{member_id} @[Owner]:{owner_id} @[Out]:{outsider_id} @[Ghost]:99999",
            owner_id,
        )
    # Member resolves by id despite bracket-name mismatch;
    # self/outsider/unknown dropped.
    assert resolved == [member_id]
    assert incident  # setup guard


# --- API / notification tests ---------------------------------------------------

async def test_create_mentions_and_email(auth_client):
    incident = await _setup(auth_client)
    _, member_id = await _make_member(auth_client, "mentioned@test.io", "Mentioned One")
    owner_id = await _owner_id(auth_client)
    fake = AsyncMock(return_value=True)
    with patch("app.api.v1.incident_comments.send_email_alert", fake):
        resp = await auth_client.post(
            f"/api/v1/incidents/{incident['id']}/comments",
            json={"body": f"@[Mentioned One]:{member_id} please look @[Me]:{owner_id}"},
        )
    assert resp.status_code == 201, resp.text
    assert resp.json()["mentioned_user_ids"] == [member_id]
    assert fake.await_count == 1
    args = fake.await_args.args
    assert args[0] == ["mentioned@test.io"]
    assert "You were mentioned" in args[1]


async def test_too_many_mentions_422(auth_client):
    incident = await _setup(auth_client)
    body = " ".join(f"@[U{i}]:{2000 + i}" for i in range(21))
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/comments", json={"body": body}
    )
    assert resp.status_code == 422, resp.text


async def test_edit_notifies_only_newcomers_and_replaces_set(auth_client):
    incident = await _setup(auth_client)
    _, first_id = await _make_member(auth_client, "first@test.io", "First One")
    _, second_id = await _make_member(auth_client, "second@test.io", "Second One")
    url = f"/api/v1/incidents/{incident['id']}/comments"
    fake = AsyncMock(return_value=True)
    with patch("app.api.v1.incident_comments.send_email_alert", fake):
        created = await auth_client.post(
            url, json={"body": f"@[First One]:{first_id} hi"}
        )
        cid = created.json()["id"]
        assert fake.await_count == 1
        patched = await auth_client.patch(
            f"{url}/{cid}",
            json={"body": f"@[First One]:{first_id} @[Second One]:{second_id} hi again"},
        )
        assert patched.json()["mentioned_user_ids"] == [first_id, second_id]
        assert fake.await_count == 2  # only newcomer
        assert fake.await_args.args[0] == ["second@test.io"]
        # Unchanged set: no new mail.
        await auth_client.patch(
            f"{url}/{cid}",
            json={"body": f"@[First One]:{first_id} @[Second One]:{second_id} same set"},
        )
        assert fake.await_count == 2
        # Removal: set replaced wholesale, no mail.
        removed = await auth_client.patch(
            f"{url}/{cid}", json={"body": f"@[Second One]:{second_id} alone"}
        )
        assert removed.json()["mentioned_user_ids"] == [second_id]
        assert fake.await_count == 2
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(IncidentCommentMention).where(
                    IncidentCommentMention.comment_id == cid
                )
            )
        ).all()
    assert [r.mentioned_user_id for r in rows] == [second_id]


async def test_delete_emails_nobody_and_drops_mention_rows(auth_client):
    incident = await _setup(auth_client)
    _, member_id = await _make_member(auth_client, "del@test.io", "Del One")
    url = f"/api/v1/incidents/{incident['id']}/comments"
    fake = AsyncMock(return_value=True)
    with patch("app.api.v1.incident_comments.send_email_alert", fake):
        created = await auth_client.post(
            url, json={"body": f"@[Del One]:{member_id} hi"}
        )
        cid = created.json()["id"]
        assert fake.await_count == 1
        assert (await auth_client.delete(f"{url}/{cid}")).status_code == 204
        assert fake.await_count == 1
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(IncidentCommentMention).where(
                    IncidentCommentMention.comment_id == cid
                )
            )
        ).all()
    assert rows == []
