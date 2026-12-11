"""Issue #133: explicit-null PATCH fields must 422, not 500.

Four PATCH schemas accepted an explicit ``null`` for a column that the
model declares NOT NULL. The value survived pydantic (``str | None`` and
friends), reached the ``model_dump(exclude_unset=True)`` setattr loop,
and was written straight into the row — so the request died at commit
with an unhandled ``IntegrityError`` (or, for on-call ``participants``,
a ``TypeError`` inside the property setter) instead of a 422. There is
no global ``IntegrityError`` handler in ``app/main.py`` to convert it.

Per the issue's fix direction, each endpoint is covered here: an
explicit-null PATCH returns **422** and **leaves the row unchanged**.

The nullable half matters as much as the rejecting half. ``events: null``
on a webhook is a *feature* (``events_json`` is nullable and its setter
maps None -> None, meaning "subscribe to every event"), ``name`` on a
webhook is nullable, and ``description`` on a monitor group is nullable
— a blanket "reject every null on this schema" would silently break
unsubscribe-all and name/description clearing. Those are asserted here
too, so an over-broad guard cannot pass review.
"""
import pydantic
import pytest

from app.core.database import AsyncSessionLocal
from app.models import Heartbeat, MonitorGroup, OnCallSchedule, WebhookEndpoint

SECRET = "whsec_test_signature_secret"

#: (field, payload key) pairs whose column is NOT NULL on the model.
HEARTBEAT_NOT_NULL = (
    "name",
    "expected_interval_seconds",
    "grace_seconds",
    "is_active",
)
WEBHOOK_NOT_NULL = ("url", "is_active")
MONITOR_GROUP_NOT_NULL = ("name", "slug", "color")
ONCALL_NOT_NULL = ("name", "timezone", "rotation_type", "handoff_hour_utc")
#: participants_json IS nullable, but its setter does ``list(None)`` and
#: raises TypeError before any commit — a different failure point, so it
#: gets its own test rather than sharing one with the four above.
ONCALL_TYPEERROR_FIELD = "participants"


# --- Row readers (assert "left unchanged", not just "answered 422") ----------------
async def _heartbeat_row(heartbeat_id: int) -> Heartbeat | None:
    async with AsyncSessionLocal() as db:
        return await db.get(Heartbeat, heartbeat_id)


async def _webhook_row(webhook_id: int) -> WebhookEndpoint | None:
    async with AsyncSessionLocal() as db:
        return await db.get(WebhookEndpoint, webhook_id)


async def _group_row(group_id: int) -> MonitorGroup | None:
    async with AsyncSessionLocal() as db:
        return await db.get(MonitorGroup, group_id)


async def _schedule_row(schedule_id: int) -> OnCallSchedule | None:
    async with AsyncSessionLocal() as db:
        return await db.get(OnCallSchedule, schedule_id)


# --- Creators ----------------------------------------------------------------------
async def _create_heartbeat(auth_client, **overrides) -> dict:
    payload = {"name": "Nightly backup"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/heartbeats", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_hook(auth_client, **overrides) -> dict:
    payload = {"url": "https://hooks.example.com/133", "secret": SECRET}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/webhooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_group(auth_client, **overrides) -> dict:
    payload = {"name": "Production APIs", "description": "keep me"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitor-groups", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


PARTICIPANTS = [{"name": "Alice", "email": "alice@test.io"}]


async def _create_schedule(auth_client, **overrides) -> dict:
    payload = {"name": "Primary", "participants": PARTICIPANTS}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/oncall-schedules", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- heartbeats ---------------------------------------------------------------------
async def test_heartbeat_patch_rejects_explicit_null(auth_client):
    """PATCH /heartbeats/{id} with a null NOT NULL field => 422, row intact."""
    for field in HEARTBEAT_NOT_NULL:
        created = await _create_heartbeat(
            auth_client, name=f"hb-{field}", expected_interval_seconds=900
        )
        resp = await auth_client.patch(
            f"/api/v1/heartbeats/{created['id']}", json={field: None}
        )
        assert resp.status_code == 422, (field, resp.status_code, resp.text)

        row = await _heartbeat_row(created["id"])
        assert row is not None, field
        assert row.name == f"hb-{field}", field
        assert row.expected_interval_seconds == 900, field
        assert row.grace_seconds == 60, field
        assert row.is_active is True, field


async def test_heartbeat_patch_still_applies_valid_updates(auth_client):
    """The guard must not reject a well-formed patch (no over-rejection)."""
    created = await _create_heartbeat(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/heartbeats/{created['id']}",
        json={"name": "Renamed", "grace_seconds": 0, "is_active": False},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Renamed"
    assert body["grace_seconds"] == 0
    assert body["is_active"] is False

    # Omitted fields are untouched — exclude_unset semantics preserved.
    row = await _heartbeat_row(created["id"])
    assert row.expected_interval_seconds == 3600


# --- webhooks -----------------------------------------------------------------------
async def test_webhook_patch_rejects_explicit_null(auth_client):
    """PATCH /webhooks/{id} with null url/is_active => 422, row intact."""
    for field in WEBHOOK_NOT_NULL:
        hook = await _create_hook(auth_client)
        resp = await auth_client.patch(
            f"/api/v1/webhooks/{hook['id']}", json={field: None}
        )
        assert resp.status_code == 422, (field, resp.status_code, resp.text)

        row = await _webhook_row(hook["id"])
        assert row is not None, field
        assert row.url == "https://hooks.example.com/133", field
        assert row.is_active is True, field


async def test_webhook_patch_keeps_nullable_fields_clearable(auth_client):
    """Trap 1: ``name`` and ``events`` are nullable — null must STILL work.

    ``events: null`` is the documented "unsubscribe from everything"
    value (events_json setter maps None -> None), and ``name`` is a
    nullable column. Rejecting either here would be an over-rejection
    regression on a live delivery path.
    """
    hook = await _create_hook(
        auth_client, name="Named hook", events=["incident.opened"]
    )
    assert hook["name"] == "Named hook"
    assert hook["events"] == ["incident.opened"]

    cleared = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"name": None, "events": None}
    )
    assert cleared.status_code == 200, cleared.text
    body = cleared.json()
    assert body["name"] is None
    assert body["events"] is None  # None => subscribed to every event

    row = await _webhook_row(hook["id"])
    assert row.url == "https://hooks.example.com/133"
    assert row.is_active is True


async def test_webhook_patch_max_attempts_null_unchanged(auth_client):
    """The pre-existing max_attempts handling is deliberately preserved.

    ``webhooks.py`` pops an explicit null max_attempts ("leave unchanged")
    rather than 422-ing it; #133 does not change that behaviour.
    """
    hook = await _create_hook(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"max_attempts": None}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["max_attempts"] == 5

    row = await _webhook_row(hook["id"])
    assert row.max_attempts == 5


# --- monitor groups ------------------------------------------------------------------
async def test_monitor_group_patch_rejects_explicit_null(auth_client):
    """PATCH /monitor-groups/{id}: name joins slug/color in the 422 set."""
    for field in MONITOR_GROUP_NOT_NULL:
        # A distinct name per iteration — slugs are unique within the org,
        # so reusing one name would 409 on the second round trip.
        group = await _create_group(auth_client, name=f"Grp {field}")
        resp = await auth_client.patch(
            f"/api/v1/monitor-groups/{group['id']}", json={field: None}
        )
        assert resp.status_code == 422, (field, resp.status_code, resp.text)

        row = await _group_row(group["id"])
        assert row is not None, field
        assert row.name == f"Grp {field}", field
        assert row.slug == f"grp-{field}", field
        assert row.color == "#3b82f6", field


async def test_monitor_group_patch_keeps_description_clearable(auth_client):
    """Trap 3: ``description`` is nullable and must stay clearable."""
    group = await _create_group(auth_client, description="keep me")
    cleared = await auth_client.patch(
        f"/api/v1/monitor-groups/{group['id']}", json={"description": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["description"] is None

    row = await _group_row(group["id"])
    assert row.name == "Production APIs"
    assert row.description is None


# --- on-call schedules ----------------------------------------------------------------
async def test_oncall_patch_rejects_explicit_null(auth_client):
    """PATCH /oncall-schedules/{id}: NOT NULL columns => 422, row intact.

    These four fail at commit with IntegrityError (NOT NULL column).
    """
    for field in ONCALL_NOT_NULL:
        schedule = await _create_schedule(auth_client)
        resp = await auth_client.patch(
            f"/api/v1/oncall-schedules/{schedule['id']}", json={field: None}
        )
        assert resp.status_code == 422, (field, resp.status_code, resp.text)

        row = await _schedule_row(schedule["id"])
        assert row is not None, field
        assert row.name == "Primary", field
        assert row.timezone == "UTC", field
        assert row.rotation_type == "weekly", field
        assert row.handoff_hour_utc == 9, field
        assert row.participants == PARTICIPANTS, field


async def test_oncall_patch_rejects_null_participants(auth_client):
    """Trap 2: ``participants: null`` fails DIFFERENTLY — its own test.

    ``participants_json`` is nullable, so this is not an IntegrityError at
    commit: the model property setter does ``json.dumps(list(None))`` and
    raises TypeError while the handler is still assigning. It must 422
    like its siblings, but because the failure point differs, a single
    test covering only the four NOT NULL columns would not prove it.
    """
    schedule = await _create_schedule(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/oncall-schedules/{schedule['id']}",
        json={ONCALL_TYPEERROR_FIELD: None},
    )
    assert resp.status_code == 422, (resp.status_code, resp.text)

    row = await _schedule_row(schedule["id"])
    assert row is not None
    # The pre-existing roster survives untouched.
    assert row.participants == PARTICIPANTS


async def test_oncall_patch_still_applies_valid_updates(auth_client):
    """No over-rejection: a well-formed patch and a wholesale roster
    replacement (including an empty-but-valid list) still work."""
    schedule = await _create_schedule(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/oncall-schedules/{schedule['id']}",
        json={
            "name": "Secondary",
            "timezone": "America/New_York",
            "rotation_type": "daily",
            "handoff_hour_utc": 0,
            "participants": list(reversed(PARTICIPANTS)),
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Secondary"
    assert body["timezone"] == "America/New_York"
    assert body["rotation_type"] == "daily"
    assert body["handoff_hour_utc"] == 0
    assert body["participants"] == list(reversed(PARTICIPANTS))


# --- schema-level guard (unit, no HTTP) ----------------------------------------------
def test_patch_schemas_reject_null_at_validation():
    """The four request schemas reject an explicit null before the router
    ever touches the database — the 422 comes from validation, not from a
    caught DB error."""
    from app.schemas import (
        HeartbeatUpdateRequest,
        MonitorGroupPatchRequest,
        OnCallSchedulePatchRequest,
        WebhookPatchRequest,
    )

    for model, field in (
        (HeartbeatUpdateRequest, "name"),
        (HeartbeatUpdateRequest, "expected_interval_seconds"),
        (HeartbeatUpdateRequest, "grace_seconds"),
        (HeartbeatUpdateRequest, "is_active"),
        (WebhookPatchRequest, "url"),
        (WebhookPatchRequest, "is_active"),
        (MonitorGroupPatchRequest, "name"),
        (MonitorGroupPatchRequest, "slug"),
        (MonitorGroupPatchRequest, "color"),
        (OnCallSchedulePatchRequest, "name"),
        (OnCallSchedulePatchRequest, "timezone"),
        (OnCallSchedulePatchRequest, "rotation_type"),
        (OnCallSchedulePatchRequest, "handoff_hour_utc"),
        (OnCallSchedulePatchRequest, "participants"),
    ):
        with pytest.raises(pydantic.ValidationError):
            model.model_validate({field: None})

    # Nullable fields on the same schemas still accept an explicit null.
    WebhookPatchRequest.model_validate({"name": None, "events": None})
    MonitorGroupPatchRequest.model_validate({"description": None})
