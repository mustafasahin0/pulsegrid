"""Internal, authored incident comments with ``@[Name]:<user_id>`` mentions.

Comments are deliberately separate from ``IncidentUpdate`` (the public,
subscriber-fanned-out timeline): they are internal-only, carry an author,
and never reach status pages or subscriber fan-out. Writes require
``WriterRole`` plus a human JWT (API keys cannot post author-less
comments); reads are open to any org member. Mention mail goes through
``send_email_alert`` only — never ``dispatch_alerts`` or
``fan_out_incident_notifications`` — and is best-effort after commit.

PATCH is last-writer-wins (no optimistic locking in v1).
"""
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    require_human_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.mentions import check_mention_cap, resolve_mentions
from app.models import (
    Incident,
    IncidentComment,
    IncidentCommentMention,
    Membership,
    Organization,
    User,
)
from app.schemas import (
    IncidentCommentCreateRequest,
    IncidentCommentListResponse,
    IncidentCommentPatchRequest,
    IncidentCommentRead,
)
from app.worker import send_email_alert

router = APIRouter(prefix="/incidents", tags=["incidents"])

logger = logging.getLogger("pulsegrid.api.incident_comments")


async def _get_org_incident(
    db: AsyncSession, org: Organization, incident_id: int
) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


async def _get_org_comment(
    db: AsyncSession,
    org: Organization,
    incident: Incident,
    comment_id: int,
    *,
    allow_deleted: bool = False,
) -> IncidentComment:
    comment = await db.get(IncidentComment, comment_id)
    if (
        comment is None
        or comment.incident_id != incident.id
        or comment.org_id != org.id
        or (not allow_deleted and comment.deleted_at is not None)
    ):
        raise HTTPException(status_code=404, detail="Comment not found")
    return comment


def _check_cap(body: str) -> None:
    try:
        check_mention_cap(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _comment_reads(db: AsyncSession, rows: list[IncidentComment]) -> list[IncidentCommentRead]:
    """Build reads with author display fields and stored mention ids."""
    if not rows:
        return []
    author_ids = {r.author_id for r in rows if r.author_id is not None}
    authors: dict[int, User] = {}
    if author_ids:
        authors = {
            u.id: u
            for u in (
                await db.scalars(select(User).where(User.id.in_(author_ids)))
            ).all()
        }
    mentions: dict[int, list[int]] = {}
    mention_rows = (
        await db.scalars(
            select(IncidentCommentMention)
            .where(IncidentCommentMention.comment_id.in_([r.id for r in rows]))
            .order_by(IncidentCommentMention.id)
        )
    ).all()
    for m in mention_rows:
        mentions.setdefault(m.comment_id, []).append(m.mentioned_user_id)
    reads: list[IncidentCommentRead] = []
    for row in rows:
        deleted = row.deleted_at is not None
        author = authors.get(row.author_id) if row.author_id is not None else None
        reads.append(
            IncidentCommentRead(
                id=row.id,
                org_id=row.org_id,
                incident_id=row.incident_id,
                author_id=row.author_id,
                author_name=(author.full_name or author.email) if author else "?",
                author_email=author.email if author else None,
                body="" if deleted else row.body,
                mentioned_user_ids=[] if deleted else mentions.get(row.id, []),
                edited_at=row.edited_at,
                is_deleted=deleted,
                created_at=row.created_at,
            )
        )
    return reads


async def _replace_mentions(
    db: AsyncSession, org_id: int, comment_id: int, user_ids: list[int]
) -> None:
    await db.execute(
        delete(IncidentCommentMention).where(
            IncidentCommentMention.comment_id == comment_id
        )
    )
    for uid in user_ids:
        db.add(
            IncidentCommentMention(
                comment_id=comment_id, org_id=org_id, mentioned_user_id=uid
            )
        )


async def _notify_mentions(
    incident: Incident,
    author_name: str,
    body: str,
    recipients: list[tuple[str, str]],
) -> None:
    """Best-effort one-email-per-recipient mention mail (post-commit)."""
    subject = f"[PulseGrid] You were mentioned in an incident: {incident.title}"
    for _uid, email in recipients:
        try:
            await send_email_alert(
                [email],
                subject,
                f"You were mentioned by {author_name} in incident "
                f"#{incident.id}: {incident.title}\n\n"
                f"{body[:500]}\n\n"
                "This comment is internal to your organization.",
            )
        except Exception:  # noqa: BLE001 — mail must never fail the request
            logger.warning(
                "mention email failed org=%s incident=%s recipient=%s",
                incident.org_id,
                incident.id,
                email,
            )


async def _recipients_for(
    db: AsyncSession, user_ids: list[int]
) -> list[tuple[int, str]]:
    if not user_ids:
        return []
    users = (
        await db.scalars(select(User).where(User.id.in_(user_ids)))
    ).all()
    return [(u.id, u.email) for u in users]


@router.get("/{incident_id}/comments", response_model=IncidentCommentListResponse)
async def list_incident_comments(
    incident_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> IncidentCommentListResponse:
    incident = await _get_org_incident(db, org, incident_id)
    filters = [
        IncidentComment.incident_id == incident.id,
        IncidentComment.org_id == org.id,
    ]
    total = await db.scalar(select(func.count()).select_from(IncidentComment).where(*filters))
    rows = (
        await db.scalars(
            select(IncidentComment)
            .where(*filters)
            .order_by(IncidentComment.created_at, IncidentComment.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return IncidentCommentListResponse(
        items=await _comment_reads(db, list(rows)),
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{incident_id}/comments",
    response_model=IncidentCommentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_incident_comment(
    incident_id: int,
    body: IncidentCommentCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentCommentRead:
    incident = await _get_org_incident(db, org, incident_id)
    _check_cap(body.body)
    mentioned = await resolve_mentions(db, org.id, body.body, actor_id)
    recipients = await _recipients_for(db, mentioned)
    author = await db.get(User, actor_id) if actor_id is not None else None
    comment = IncidentComment(
        org_id=org.id,
        incident_id=incident.id,
        author_id=actor_id,
        body=body.body,
    )
    db.add(comment)
    await db.flush()
    await _replace_mentions(db, org.id, comment.id, mentioned)
    await record_audit(
        db,
        org.id,
        "incident_comment.create",
        resource_type="incident_comment",
        resource_id=comment.id,
        actor_user_id=actor_id,
        metadata={"incident_id": incident.id, "mentioned_user_ids": mentioned},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(comment)
    if recipients:
        await _notify_mentions(
            incident,
            (author.full_name or author.email) if author else "?",
            body.body,
            recipients,
        )
    return (await _comment_reads(db, [comment]))[0]


@router.patch(
    "/{incident_id}/comments/{comment_id}", response_model=IncidentCommentRead
)
async def patch_incident_comment(
    incident_id: int,
    comment_id: int,
    body: IncidentCommentPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> IncidentCommentRead:
    incident = await _get_org_incident(db, org, incident_id)
    comment = await _get_org_comment(db, org, incident, comment_id)
    if comment.author_id != actor_id:
        raise HTTPException(status_code=403, detail="Only the author may edit this comment")
    _check_cap(body.body)
    old_ids = list(
        (
            await db.scalars(
                select(IncidentCommentMention.mentioned_user_id)
                .where(IncidentCommentMention.comment_id == comment.id)
                .order_by(IncidentCommentMention.id)
            )
        ).all()
    )
    mentioned = await resolve_mentions(db, org.id, body.body, actor_id)
    new_recipients = await _recipients_for(
        db, [uid for uid in mentioned if uid not in old_ids]
    )
    author = await db.get(User, actor_id) if actor_id is not None else None
    comment.body = body.body
    comment.edited_at = datetime.now(UTC)
    await _replace_mentions(db, org.id, comment.id, mentioned)
    await record_audit(
        db,
        org.id,
        "incident_comment.edit",
        resource_type="incident_comment",
        resource_id=comment.id,
        actor_user_id=actor_id,
        metadata={"incident_id": incident.id, "mentioned_user_ids": mentioned},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(comment)
    if new_recipients:
        await _notify_mentions(
            incident,
            (author.full_name or author.email) if author else "?",
            body.body,
            new_recipients,
        )
    return (await _comment_reads(db, [comment]))[0]


@router.delete(
    "/{incident_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_incident_comment(
    incident_id: int,
    comment_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    membership: Membership = Depends(get_current_membership),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    incident = await _get_org_incident(db, org, incident_id)
    comment = await _get_org_comment(db, org, incident, comment_id)
    if comment.author_id != actor_id and membership.role != "owner":
        raise HTTPException(
            status_code=403, detail="Only the author or an owner may delete this comment"
        )
    comment.deleted_at = datetime.now(UTC)
    await db.execute(
        delete(IncidentCommentMention).where(
            IncidentCommentMention.comment_id == comment.id
        )
    )
    await record_audit(
        db,
        org.id,
        "incident_comment.delete",
        resource_type="incident_comment",
        resource_id=comment.id,
        actor_user_id=actor_id,
        metadata={"incident_id": incident.id, "mentioned_user_ids": []},
        ip_address=ip_addr,
    )
    await db.commit()
