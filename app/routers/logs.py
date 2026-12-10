"""Audit and integration logs router."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import IntegrationAuditLog
from app.schemas import AuditLogResponse
from app.security import verify_api_key

router = APIRouter(
    prefix="/api/v1/integrations/logs",
    tags=["Audit & Integration Logs"],
    dependencies=[Depends(verify_api_key)],
)


@router.get(
    "",
    response_model=list[AuditLogResponse],
    summary="Query integration audit trail and XML/JSON transformation logs",
)
def get_integration_logs(
    direction: str | None = Query(default=None, description="Filter by INBOUND or OUTBOUND"),
    source_format: str | None = Query(default=None, description="Filter by JSON or XML"),
    status_code: int | None = Query(default=None, description="Filter by HTTP status code"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """Return inbound/outbound API audit logs with payloads, latency, and transformation flags."""
    stmt = select(IntegrationAuditLog).order_by(IntegrationAuditLog.id.desc()).limit(limit)
    if direction:
        stmt = stmt.where(IntegrationAuditLog.direction == direction.upper())
    if source_format:
        stmt = stmt.where(IntegrationAuditLog.source_format == source_format.upper())
    if status_code is not None:
        stmt = stmt.where(IntegrationAuditLog.status_code == status_code)

    rows = db.scalars(stmt).all()
    return [AuditLogResponse.model_validate(row) for row in rows]
