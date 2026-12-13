"""Regression tests for #181: ``PATCH /incidents/{id}`` appended a public
"status changed" timeline note even when the status did not change.

``patch_incident`` captured ``was_resolved`` (a boolean), applied the patch,
and then inserted an ``IncidentUpdate`` with
``"Incident status changed to {status}."`` **unconditionally** — with no check
that ``status`` was present in the payload or that its value actually moved.
``IncidentUpdate.is_public`` defaults to True, so every empty-body PATCH,
every title-only or severity-only edit, and every status PATCH that merely
resent the current value permanently dirtied the incident timeline with a
note claiming a transition that never happened — on the public status page
(``GET /api/v1/status/{slug}`` surfaces ``is_public`` updates), in the RSS
feed, and in postmortem markdown exports. Readers cannot distinguish a real
transition from noise, and an empty PATCH that should be a no-op was not one.

The fix captures the pre-patch status value and appends the note only when
the status actually changed — mirroring the resolved-event dispatch guard in
the same handler, which has always keyed on a real transition (``status ==
resolved and not was_resolved``). Real transitions keep exactly their note:
open -> resolved appends one, and a reopen (resolved -> open, #141) still
appends the status note plus the acknowledgement-cleared note.

Distinct from #141 (manual reopen dispatch / stale acknowledgement) and #172
(concurrent acknowledge races): sequential single PATCH calls reproduce this
defect deterministically.
"""
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import IncidentUpdate

STATUS_NOTE_PREFIX = "Incident status changed to "
REOPEN_NOTE = "Incident reopened; acknowledgement cleared."
OPENED_NOTE = "Incident opened manually."


# --- Setup helpers (same seams as test_issue141_incident_reopen_dispatch) -------------


async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "127.0.0.1:1", "monitor_type": "tcp"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _timeline(incident_id: int) -> list[tuple[str, str, bool]]:
    """The incident's full timeline as ``(message, status, is_public)`` rows,
    ordered by insertion — the snapshot every delta below is measured over."""
    async with AsyncSessionLocal() as db:
        return [
            (u.message, u.status, u.is_public)
            for u in (
                await db.scalars(
                    select(IncidentUpdate)
                    .where(IncidentUpdate.incident_id == incident_id)
                    .order_by(IncidentUpdate.id)
                )
            ).all()
        ]


async def _public_update_messages(client, incident_id: int) -> list[str] | None:
    """The note messages the public status page shows for one incident, or
    None when the incident is not on the page at all."""
    resp = await client.get("/api/v1/status/test-org")
    assert resp.status_code == 200, resp.text
    page = resp.json()
    for bucket in ("open_incidents", "recently_resolved_incidents"):
        for inc in page.get(bucket, []):
            if inc["id"] == incident_id:
                return [u["message"] for u in inc["updates"]]
    return None


# --- The issue's repro: non-transition PATCHes must leave the timeline alone -----------


async def test_empty_patch_appends_no_timeline_note(auth_client):
    """The issue's exact repro: PATCH with an empty JSON body.

    On the buggy code this no-op PATCH answered 200 and appended a public
    "Incident status changed to investigating." note to the timeline — and to
    the public status page — for a status that never changed.
    """
    monitor = await _create_monitor(auth_client, "EmptyPatch")
    incident = await _create_incident(auth_client, monitor["id"], "No-op me")
    incident_id = incident["id"]
    assert incident["status"] == "investigating"

    before = await _timeline(incident_id)
    assert before == [(OPENED_NOTE, "investigating", True)], before

    resp = await auth_client.patch(f"/api/v1/incidents/{incident_id}", json={})
    assert resp.status_code == 200, resp.text

    after = await _timeline(incident_id)
    assert after == before, (
        f"empty PATCH dirtied the timeline: added {[m for m, _, _ in after if (m, _, _) not in before]}"
    )
    # The public surface reads the same rows — it must show only the creation
    # note, never a phantom transition.
    assert await _public_update_messages(auth_client, incident_id) == [OPENED_NOTE]


async def test_title_only_patch_leaves_timeline_unchanged(auth_client):
    """A title edit is not a status change: no note may be appended."""
    monitor = await _create_monitor(auth_client, "TitleOnly")
    incident = await _create_incident(auth_client, monitor["id"], "Typo title")
    incident_id = incident["id"]

    before = await _timeline(incident_id)
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"title": "Fixed title"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "Fixed title"

    after = await _timeline(incident_id)
    assert after == before, (
        "title-only PATCH appended a status-change note: "
        f"{[m for m, _, _ in after if (m, _, _) not in before]}"
    )


async def test_severity_only_patch_leaves_timeline_unchanged(auth_client):
    """A severity edit is not a status change: no note may be appended."""
    monitor = await _create_monitor(auth_client, "SeverityOnly")
    incident = await _create_incident(auth_client, monitor["id"], "Bump severity")
    incident_id = incident["id"]

    before = await _timeline(incident_id)
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"severity": "critical"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["severity"] == "critical"

    after = await _timeline(incident_id)
    assert after == before, (
        "severity-only PATCH appended a status-change note: "
        f"{[m for m, _, _ in after if (m, _, _) not in before]}"
    )


async def test_patch_resending_current_status_appends_no_note(auth_client):
    """The gate is a value change, not the presence of ``status``.

    A client that re-sends the current status (retry, stale UI state) made no
    transition and must not get a transition note.
    """
    monitor = await _create_monitor(auth_client, "SameStatus")
    incident = await _create_incident(auth_client, monitor["id"], "Resend status")
    incident_id = incident["id"]
    assert incident["status"] == "investigating"

    before = await _timeline(incident_id)
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "investigating"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "investigating"

    after = await _timeline(incident_id)
    assert after == before, (
        "same-value status PATCH appended a status-change note: "
        f"{[m for m, _, _ in after if (m, _, _) not in before]}"
    )


# --- Guard against the opposite regression: real transitions keep their note -----------


async def test_real_status_transition_appends_exactly_one_public_note(auth_client):
    """open -> resolved is a real transition: exactly one note, still public.

    Pins both directions of the gate — the fix must not silence genuine
    transitions — and that the note keeps the model's public default (the
    status page, RSS feed and postmortem exports show it).
    """
    monitor = await _create_monitor(auth_client, "RealTransition")
    incident = await _create_incident(auth_client, monitor["id"], "Actually down")
    incident_id = incident["id"]

    before = await _timeline(incident_id)
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "resolved"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "resolved"
    assert resp.json()["resolved_at"] is not None

    after = await _timeline(incident_id)
    added = after[len(before):]
    assert len(added) == 1, f"expected exactly one note, got {added}"
    assert added[0] == (
        f"{STATUS_NOTE_PREFIX}resolved.",
        "resolved",
        True,
    ), added
    # The real transition still reaches the public surface.
    public = await _public_update_messages(auth_client, incident_id)
    assert public is not None
    assert f"{STATUS_NOTE_PREFIX}resolved." in public


async def test_reopen_appends_status_note_and_reopen_note(auth_client):
    """#141's reopen path is a real transition and keeps both of its notes.

    resolved -> open changes the status value, so the status note fires, and
    the acknowledgement-cleared note fires as before — exactly two additions.
    """
    monitor = await _create_monitor(auth_client, "ReopenNotes")
    incident = await _create_incident(auth_client, monitor["id"], "Reopen me")
    incident_id = incident["id"]
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "resolved"}
    )
    assert resp.status_code == 200, resp.text

    before = await _timeline(incident_id)
    reopened = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "investigating"}
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "investigating"

    after = await _timeline(incident_id)
    added = after[len(before):]
    assert [m for m, _, _ in added] == [
        f"{STATUS_NOTE_PREFIX}investigating.",
        REOPEN_NOTE,
    ], added
