"""Organization endpoints: current org, plan updates, team invites & members."""
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.core.database import get_db
from app.models import Membership, Organization, OrgInvite, User
from app.schemas import (
    InviteCreateRequest,
    InviteRead,
    MemberRead,
    OrgMembersResponse,
    OrgRead,
    OrgUpdateRequest,
)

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
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
    _writer: None = Depends(WriterRole),
) -> Organization:
    if body.name is not None:
        org.name = body.name
    if body.plan is not None:
        org.plan = body.plan
    if body.max_monitors is not None:
        org.max_monitors = body.max_monitors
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
    await db.commit()
    return org


@router.get("/members", response_model=OrgMembersResponse)
async def list_org_members(
    org: Organization = Depends(get_current_org),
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
            .where(OrgInvite.org_id == org.id, OrgInvite.accepted_at.is_(None))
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
    db: AsyncSession = Depends(get_db),
) -> InviteRead:
    email = body.email.lower()

    existing_member = await db.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.org_id == org.id, User.email == email)
    )
    if existing_member is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is already a member of this organization",
        )

    pending = (
        await db.scalars(
            select(OrgInvite).where(
                OrgInvite.org_id == org.id,
                OrgInvite.email == email,
                OrgInvite.accepted_at.is_(None),
            )
        )
    ).all()
    now = datetime.now(UTC)
    for invite in pending:
        if _as_utc(invite.expires_at) > now:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pending invite for this email already exists",
            )

    invite = OrgInvite(
        org_id=org.id,
        email=email,
        role=body.role,
        token=secrets.token_urlsafe(32),
        expires_at=now + timedelta(days=INVITE_TTL_DAYS),
    )
    db.add(invite)
    await db.commit()
    return InviteRead.model_validate(invite)
