"""API key CRUD.

Keys are org-scoped and authenticate via the ``X-API-Key`` header (see
app/api/deps.py). Only the SHA-256 hash is stored; the raw ``pg_live_...``
key is returned exactly once, in the creation response.

The whole surface is human-only (issue #64): a key must never mint,
list, or revoke keys — that is how a leaked integration credential
used to escalate into full org ownership.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_org,
    require_human_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.security import generate_api_key, hash_api_key
from app.models import ApiKey, Organization
from app.schemas import (
    ApiKeyCreated,
    ApiKeyCreateRequest,
    ApiKeyRead,
    normalize_api_key_scopes,
)

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


async def _get_org_key(
    db: AsyncSession, org: Organization, key_id: int
) -> ApiKey:
    key = await db.get(ApiKey, key_id)
    if key is None or key.org_id != org.id:
        raise HTTPException(status_code=404, detail="API key not found")
    return key


@router.get("", response_model=list[ApiKeyRead])
async def list_api_keys(
    org: Organization = Depends(get_current_org),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
) -> list[ApiKey]:
    keys = (
        await db.scalars(
            select(ApiKey)
            .where(ApiKey.org_id == org.id)
            .order_by(ApiKey.id)
        )
    ).all()
    return list(keys)


@router.post(
    "", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED
)
async def create_api_key(
    body: ApiKeyCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreated:
    raw_key = generate_api_key()
    scopes = normalize_api_key_scopes(body.scopes)
    key = ApiKey(
        org_id=org.id,
        name=body.name,
        # Display hint only: the pg_live_ prefix plus a few random chars.
        key_prefix=raw_key[:16],
        hashed_key=hash_api_key(raw_key),
        scopes=scopes,
    )
    db.add(key)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "api_key.create",
        resource_type="api_key",
        resource_id=key.id,
        actor_user_id=actor_id,
        metadata={"name": key.name, "scopes": list(key.scopes)},
        ip_address=ip_addr,
    )
    await db.commit()
    return ApiKeyCreated(
        id=key.id,
        org_id=key.org_id,
        name=key.name,
        key_prefix=key.key_prefix,
        scopes=list(key.scopes),
        last_used_at=key.last_used_at,
        created_at=key.created_at,
        key=raw_key,
    )


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(
    key_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    actor_id: int | None = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    key = await _get_org_key(db, org, key_id)
    await record_audit(
        db,
        org.id,
        "api_key.revoke",
        resource_type="api_key",
        resource_id=key.id,
        actor_user_id=actor_id,
        metadata={"name": key.name},
        ip_address=ip_addr,
    )
    await db.delete(key)
    await db.commit()
