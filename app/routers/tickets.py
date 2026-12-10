"""ITSM ticket auto-escalation router."""

import time
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ITSMTicket
from app.schemas import ITSMAlertRequest, ITSMTicketResponse, PlantCode, SLAPriority
from app.security import verify_api_key
from app.services.audit_service import record_audit_log
from app.services.ticket_service import escalate_alert_to_itsm

router = APIRouter(
    prefix="/api/v1/integrations/tickets",
    tags=["ITSM Ticket Auto-Escalation"],
    dependencies=[Depends(verify_api_key)],
)


@router.post(
    "",
    response_model=ITSMTicketResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Escalate IT/OT monitoring alert into an ITSM ticket with SLA routing",
)
def create_itsm_ticket(
    alert: ITSMAlertRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ITSMTicketResponse:
    """
    Convert an IT/OT monitoring alert into an ITSM ticket (GLPI/ServiceNow),
    assign SLA priority automatically, and trigger an outbound webhook notification.
    """
    start_time = time.perf_counter()
    correlation_id = getattr(request.state, "correlation_id", None) or str(uuid.uuid4())
    client_ip = request.client.host if request.client else None

    ticket_resp = escalate_alert_to_itsm(db=db, alert=alert, correlation_id=correlation_id)
    latency_ms = (time.perf_counter() - start_time) * 1000

    record_audit_log(
        db=db,
        correlation_id=correlation_id,
        direction="INBOUND",
        endpoint="/api/v1/integrations/tickets",
        method="POST",
        source_format="JSON",
        transformed_to_json=False,
        raw_payload=alert.model_dump_json(),
        normalized_payload=alert.model_dump_json(),
        response_payload=ticket_resp.model_dump_json(),
        status_code=status.HTTP_201_CREATED,
        latency_ms=latency_ms,
        client_ip=client_ip,
    )
    return ticket_resp


@router.get(
    "",
    response_model=list[ITSMTicketResponse],
    summary="List escalated ITSM tickets",
)
def list_itsm_tickets(
    plant: PlantCode | None = Query(default=None, description="Filter by plant"),
    sla_priority: SLAPriority | None = Query(default=None, description="Filter by SLA priority"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[ITSMTicketResponse]:
    """Retrieve persisted ITSM tickets ordered by most recent."""
    stmt = select(ITSMTicket).order_by(ITSMTicket.created_at.desc()).limit(limit)
    if plant:
        stmt = stmt.where(ITSMTicket.plant == plant.value)
    if sla_priority:
        stmt = stmt.where(ITSMTicket.sla_priority == sla_priority.value)

    rows = db.scalars(stmt).all()
    return [ITSMTicketResponse.model_validate(row) for row in rows]
