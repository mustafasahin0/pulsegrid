"""SSL/TLS certificate expiry inventory (V9.2).

Org-scoped CRUD for tracked hostnames plus two operational endpoints:

* ``POST /api/v1/certificates/{id}/record-check`` — stores an observed
  snapshot (issuer / subject / ``expires_at``), stamps
  ``last_checked_at``, and derives ``status``: ``expired`` when
  ``expires_at`` is past, ``expiring_soon`` within ``warn_days_before``
  days, else ``valid``. Status is never trusted from client input.
* ``GET /api/v1/certificates/expiring`` — the org's certificates whose
  status is ``expired`` or ``expiring_soon``, soonest expiry first.

Create/patch manage the tracking parameters (hostname, port, warn
threshold); the snapshot columns are owned by record-check.
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Organization, TrackedCertificate
from app.schemas import (
    CertificateCheckRequest,
    CertificateCreateRequest,
    CertificatePatchRequest,
    CertificateRead,
)

router = APIRouter(prefix="/certificates", tags=["certificates"])

#: Statuses ``GET /certificates/expiring`` reports on.
ATTENTION_STATUSES = ("expired", "expiring_soon")


async def _get_org_certificate(
    db: AsyncSession, org: Organization, certificate_id: int
) -> TrackedCertificate:
    certificate = await db.get(TrackedCertificate, certificate_id)
    if certificate is None or certificate.org_id != org.id:
        raise HTTPException(status_code=404, detail="Certificate not found")
    return certificate


def _compute_status(
    expires_at: datetime | None, warn_days_before: int
) -> str | None:
    """Derive the certificate status, or ``None`` when it can't be.

    Naive datetimes (what SQLite hands back) are treated as UTC so the
    comparison is consistent across dialects. With no ``expires_at``
    observed there is nothing to compute against, so the stored status
    is left alone.
    """
    if expires_at is None:
        return None
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    now = datetime.now(UTC)
    if expires_at <= now:
        return "expired"
    if expires_at <= now + timedelta(days=warn_days_before):
        return "expiring_soon"
    return "valid"


# --- CRUD ---------------------------------------------------------------------
@router.get("", response_model=list[CertificateRead])
async def list_certificates(
    cert_status: str | None = Query(default=None, alias="status"),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[TrackedCertificate]:
    """The inventory — alphabetical by hostname, optionally filtered by
    status (``valid`` / ``expiring_soon`` / ``expired``)."""
    query = select(TrackedCertificate).where(TrackedCertificate.org_id == org.id)
    if cert_status is not None:
        query = query.where(TrackedCertificate.status == cert_status)
    query = query.order_by(
        TrackedCertificate.hostname.asc(), TrackedCertificate.id.asc()
    )
    return list((await db.scalars(query)).all())


@router.post("", response_model=CertificateRead, status_code=status.HTTP_201_CREATED)
async def create_certificate(
    body: CertificateCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> TrackedCertificate:
    certificate = TrackedCertificate(
        org_id=org.id,
        hostname=body.hostname,
        port=body.port,
        warn_days_before=body.warn_days_before,
    )
    db.add(certificate)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "certificate.create",
        resource_type="certificate",
        resource_id=certificate.id,
        actor_user_id=actor_id,
        metadata={
            "hostname": certificate.hostname,
            "port": certificate.port,
            "warn_days_before": certificate.warn_days_before,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(certificate)
    return certificate


# NOTE: declared before ``/{certificate_id}`` so FastAPI matches the
# literal ``expiring`` segment first (an int path converter would
# otherwise swallow it and 422).
@router.get("/expiring", response_model=list[CertificateRead])
async def list_expiring_certificates(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[TrackedCertificate]:
    """Certificates needing attention — ``expired`` or ``expiring_soon``.

    Soonest expiry first; never-checked certificates (``expires_at``
    NULL) sort last rather than jumping the queue.
    """
    query = (
        select(TrackedCertificate)
        .where(
            TrackedCertificate.org_id == org.id,
            TrackedCertificate.status.in_(ATTENTION_STATUSES),
        )
        .order_by(
            TrackedCertificate.expires_at.is_(None),
            TrackedCertificate.expires_at.asc(),
            TrackedCertificate.id.asc(),
        )
    )
    return list((await db.scalars(query)).all())


@router.get("/{certificate_id}", response_model=CertificateRead)
async def get_certificate(
    certificate_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> TrackedCertificate:
    return await _get_org_certificate(db, org, certificate_id)


@router.patch(
    "/{certificate_id}", response_model=CertificateRead
)
async def update_certificate(
    certificate_id: int,
    body: CertificatePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> TrackedCertificate:
    certificate = await _get_org_certificate(db, org, certificate_id)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(certificate, field, value)
    await record_audit(
        db,
        org.id,
        "certificate.update",
        resource_type="certificate",
        resource_id=certificate.id,
        actor_user_id=actor_id,
        metadata={
            "hostname": certificate.hostname,
            "changed": sorted(updates),
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(certificate)
    return certificate


@router.delete("/{certificate_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_certificate(
    certificate_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    certificate = await _get_org_certificate(db, org, certificate_id)
    hostname = certificate.hostname
    await db.delete(certificate)
    await record_audit(
        db,
        org.id,
        "certificate.delete",
        resource_type="certificate",
        resource_id=certificate.id,
        actor_user_id=actor_id,
        metadata={"hostname": hostname},
        ip_address=ip_addr,
    )
    await db.commit()


# --- Record-check ---------------------------------------------------------------
@router.post(
    "/{certificate_id}/record-check", response_model=CertificateRead
)
async def record_certificate_check(
    certificate_id: int,
    body: CertificateCheckRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> TrackedCertificate:
    """Store an observed snapshot and recompute ``status``.

    Every body field is optional: a bare ``{}`` stamps
    ``last_checked_at`` and recomputes the status from the stored
    ``expires_at``. Provided fields overwrite the snapshot (an explicit
    ``null`` clears that column). Naive ``expires_at`` values are
    normalized to UTC on storage.
    """
    certificate = await _get_org_certificate(db, org, certificate_id)
    updates = body.model_dump(exclude_unset=True)
    if "expires_at" in updates and updates["expires_at"] is not None:
        expires = updates["expires_at"]
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        updates["expires_at"] = expires
    for field, value in updates.items():
        setattr(certificate, field, value)

    computed = _compute_status(certificate.expires_at, certificate.warn_days_before)
    if computed is not None:
        certificate.status = computed
    certificate.last_checked_at = datetime.now(UTC)

    await record_audit(
        db,
        org.id,
        "certificate.check",
        resource_type="certificate",
        resource_id=certificate.id,
        actor_user_id=actor_id,
        metadata={
            "hostname": certificate.hostname,
            "status": certificate.status,
            "expires_at": (
                certificate.expires_at.isoformat()
                if certificate.expires_at is not None
                else None
            ),
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(certificate)
    return certificate
