"""Organization endpoints: current org, team invites & members.

Plan/quota (``plan``/``max_monitors``) are billing-owned and not writable
via the tenant org-update endpoint (#61).
"""
import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_org,
    get_current_user,
    require_human_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.billing import sync_seat_quantity
from app.core.config import settings
from app.core.database import get_db
from app.core.security import hash_invite_token
from app.models import Membership, Organization, OrgInvite, User
from app.schemas import (
    InviteCreateRequest,
    InviteRead,
    MemberRead,
    OrgMembersResponse,
    OrgRead,
    OrgUpdateRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orgs", tags=["orgs"])

INVITE_TTL_DAYS = 7


def _as_utc(dt: datetime) -> datetime:
    """Normalize SQLite-naive datetimes to UTC-aware for comparisons."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@router.get("/current", response_model=OrgRead)
async def get_current_organization(
    org: Organization = Depends(get_current_org),
) -> Organization:
    return org


@router.patch("/current", response_model=OrgRead)
async def update_current_organization(
    body: OrgUpdateRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    # Org settings are team administration: human-only, never API keys (#64).
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
) -> Organization:
    if body.name is not None:
        org.name = body.name
    # V3.3: status page branding. Empty string clears a field to NULL.
    if "brand_color" in body.model_fields_set:
        bc = (body.brand_color or "").strip()
        org.brand_color = (
            (bc if bc.startswith("#") else f"#{bc}") if bc else None
        )
    if "logo_url" in body.model_fields_set:
        org.logo_url = (body.logo_url or "").strip() or None
    if "announcement_banner" in body.model_fields_set:
        org.announcement_banner = (body.announcement_banner or "").strip() or None
    # V3.4: audit settings changes (field names only — no values).
    audit_meta: dict = {"fields": sorted(body.model_fields_set)}
    await record_audit(
        db,
        org.id,
        "org.update",
        resource_type="organization",
        resource_id=org.id,
        actor_user_id=actor_id,
        metadata=audit_meta,
        ip_address=client_ip(request),
    )
    await db.commit()
    return org


@router.get("/members", response_model=OrgMembersResponse)
async def list_org_members(
    org: Organization = Depends(get_current_org),
    # Member roster + pending invites is team administration: human-only,
    # never API keys (#64). Pending invites serialize through the
    # token-free PendingInviteRead (#75) — the invite token is returned
    # exactly once, in the WriterRole-gated creation response.
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> OrgMembersResponse:
    rows = (
        await db.execute(
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org.id)
            .order_by(Membership.id)
        )
    ).all()
    members = [
        MemberRead(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            joined_at=membership.created_at,
        )
        for user, membership in rows
    ]

    invites = (
        await db.scalars(
            select(OrgInvite)
            .where(
                OrgInvite.org_id == org.id,
                OrgInvite.accepted_at.is_(None),
                # Superseded rows (#169) are displaced history: a newer
                # invite took the mailbox's pending slot, or the row expired
                # and was re-invited over. They must not show as pending.
                OrgInvite.superseded_at.is_(None),
            )
            .order_by(OrgInvite.id)
        )
    ).all()
    now = datetime.now(UTC)
    pending = [i for i in invites if _as_utc(i.expires_at) > now]

    return OrgMembersResponse(members=members, pending_invites=pending)


@router.post(
    "/invites", response_model=InviteRead, status_code=status.HTTP_201_CREATED
)
async def create_invite(
    body: InviteCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    # Inviting members is team administration: human-only (#64).
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> InviteRead:
    email = body.email.lower()

    existing_member = await db.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.org_id == org.id, func.lower(User.email) == email)
    )
    if existing_member is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is already a member of this organization",
        )

    now = datetime.now(UTC)
    # #169: the guard and the partial unique index ``uq_org_invite_pending``
    # must agree on semantics — mailbox-level ``lower(email)`` matching (#88;
    # legacy rows may carry mixed case) restricted to rows that still occupy
    # an index slot: unaccepted and not superseded.
    pending = (
        await db.scalars(
            select(OrgInvite).where(
                OrgInvite.org_id == org.id,
                func.lower(OrgInvite.email) == email,
                OrgInvite.accepted_at.is_(None),
                OrgInvite.superseded_at.is_(None),
            )
        )
    ).all()
    for existing in pending:
        if _as_utc(existing.expires_at) > now:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pending invite for this email already exists",
            )

    # #403: generated here and only here. The digest goes into the row, the
    # plaintext into the single creation response — nothing downstream can
    # read it back, which is the whole point of hashing it at rest.
    raw_token = secrets.token_urlsafe(32)

    try:
        async with db.begin_nested():
            # Re-inviting after expiry is deliberate (the guard above rejects
            # only *unexpired* duplicates), but an expired row still occupies
            # the mailbox's index slot. Mark it superseded — never delete it —
            # so the fresh invite can take the slot. The predicate is scoped
            # to this mailbox and to rows still unaccepted/unsuperseded and
            # already expired, so a concurrently-committed *live* invite
            # survives untouched: colliding with that one is exactly what the
            # index is there to catch.
            await db.execute(
                update(OrgInvite)
                .where(
                    OrgInvite.org_id == org.id,
                    func.lower(OrgInvite.email) == email,
                    OrgInvite.accepted_at.is_(None),
                    OrgInvite.superseded_at.is_(None),
                    OrgInvite.expires_at <= now,
                )
                .values(superseded_at=now)
            )
            invite = OrgInvite(
                org_id=org.id,
                email=email,
                role=body.role,
                # #403: store the digest, hand the plaintext back once below.
                # The row must never hold a value that mints a membership on
                # its own, so ``raw_token`` lives only in this request.
                token=hash_invite_token(raw_token),
                expires_at=now + timedelta(days=INVITE_TTL_DAYS),
            )
            db.add(invite)
            await db.flush()  # assign PK so the audit row can reference it
    except IntegrityError:
        # Another creator committed first (#169): the partial unique index
        # rejected our INSERT. Re-read the mailbox's pending invites with a
        # fresh snapshot (``populate_existing`` avoids stale identity-map
        # rows) and return the same 409 the sequential guard would; a
        # collision we cannot attribute (e.g. a token race) stays visible
        # instead of masked (#150's pattern). The SAVEPOINT rolled back, so
        # the session is still usable for the re-read.
        winner = (
            await db.scalars(
                select(OrgInvite)
                .where(
                    OrgInvite.org_id == org.id,
                    func.lower(OrgInvite.email) == email,
                    OrgInvite.accepted_at.is_(None),
                    OrgInvite.superseded_at.is_(None),
                )
                .execution_options(populate_existing=True)
            )
        ).all()
        for candidate in winner:
            if _as_utc(candidate.expires_at) > now:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A pending invite for this email already exists",
                ) from None
        raise

    await record_audit(
        db,
        org.id,
        "invite.create",
        resource_type="invite",
        resource_id=invite.id,
        actor_user_id=actor_id,
        metadata={"email": invite.email, "role": invite.role},
        ip_address=ip_addr,
    )
    await db.commit()
    # #403: the committed row holds only the digest, so the plaintext this
    # response must carry (#75: returned exactly once, here and nowhere else)
    # comes from ``raw_token`` — validating the row would serialize the hash.
    read = InviteRead.model_validate(invite)
    return read.model_copy(update={"token": raw_token})


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user_id: int,
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
    # Member removal is team administration: human-only (#64).
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
) -> Response:
    """Remove a member from the caller's org (Phase 2 seat sync hook).

    Scoped by both ``user_id`` and the caller's ``org_id`` — an id from
    another org answers 404. Self-removal and owner removal are 400.
    Seat-quantity sync runs post-commit and never fails the removal.
    """
    membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == user_id, Membership.org_id == org.id
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot remove yourself",
        )
    if membership.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An owner cannot be removed",
        )
    membership_id = membership.id
    await db.delete(membership)
    await record_audit(
        db,
        org.id,
        "member.remove",
        resource_type="membership",
        resource_id=membership_id,
        actor_user_id=actor_id,
        metadata={},
        ip_address=ip_addr,
    )
    await db.commit()
    try:
        await sync_seat_quantity(db, org.id, settings=settings)
    except Exception:  # best-effort: never mask the committed removal
        logger.warning("seat sync after member removal failed for org %s", org.id, exc_info=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
