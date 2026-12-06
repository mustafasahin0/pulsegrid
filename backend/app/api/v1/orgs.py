"""Organization endpoints: current org, plan updates."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_membership, get_current_org
from app.models import Membership, Organization, User
from app.schemas import OrgRead, OrgUpdateRequest

router = APIRouter(prefix="/orgs", tags=["orgs"])


@router.get("/current", response_model=OrgRead)
async def get_current_organization(
    org: Organization = Depends(get_current_org),
) -> Organization:
    return org


@router.patch("/current", response_model=OrgRead)
async def update_current_organization(
    body: OrgUpdateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
) -> Organization:
    if body.name is not None:
        org.name = body.name
    if body.plan is not None:
        org.plan = body.plan
    if body.max_monitors is not None:
        org.max_monitors = body.max_monitors
    return org