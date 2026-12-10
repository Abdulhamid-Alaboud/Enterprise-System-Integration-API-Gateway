"""ITSM ticket auto-escalation and downstream webhook notification service."""

import json
import logging
import time
import uuid

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import IntegrationAuditLog, ITSMTicket
from app.schemas import ITSMAlertRequest, ITSMTicketResponse, SLAPriority

logger = logging.getLogger(__name__)

_CATEGORY_GROUP_MAP = {
    "OT_Network": "OT-Network-Ops",
    "ERP_Database": "ERP-Basis-DBA",
    "Hardware_Failure": "Field-Infrastructure-IT",
    "Security_Alert": "Eastern-SecOps-SOC",
    "Power_Cooling": "Plant-Facilities-OT",
}


def determine_sla_priority(severity: str, production_impact: bool, category: str) -> tuple[SLAPriority, int]:
    """Calculate ITSM SLA priority and target response time in minutes."""
    if severity == "critical" or (severity == "high" and production_impact):
        return SLAPriority.CRITICAL, 15
    if severity == "high" or (severity == "medium" and (production_impact or category == "Security_Alert")):
        return SLAPriority.HIGH, 60
    if severity == "medium":
        return SLAPriority.MEDIUM, 240
    return SLAPriority.LOW, 480


def escalate_alert_to_itsm(
    db: Session,
    alert: ITSMAlertRequest,
    correlation_id: str | None = None,
) -> ITSMTicketResponse:
    """Create an ITSM ticket with SLA routing and notify the downstream ITSM webhook."""
    settings = get_settings()
    corr_id = correlation_id or str(uuid.uuid4())
    sla_priority, sla_minutes = determine_sla_priority(
        severity=alert.severity,
        production_impact=alert.production_impact,
        category=alert.category,
    )

    group_suffix = _CATEGORY_GROUP_MAP.get(alert.category, "Enterprise-Service-Desk")
    assignment_group = f"{alert.plant.value}-{group_suffix}"
    ticket_number = f"INC-2026-{uuid.uuid4().hex[:6].upper()}"

    webhook_payload = {
        "ticket_number": ticket_number,
        "external_alert_id": alert.external_alert_id,
        "target_itsm": alert.target_itsm,
        "plant": alert.plant.value,
        "system_name": alert.system_name,
        "category": alert.category,
        "sla_priority": sla_priority.value,
        "sla_response_minutes": sla_minutes,
        "assignment_group": assignment_group,
        "summary": alert.summary,
        "correlation_id": corr_id,
    }

    webhook_status = "FAILED"
    webhook_response_code: int | None = None
    outbound_response_text: str | None = None

    start_time = time.perf_counter()
    try:
        resp = httpx.post(
            settings.itsm_webhook_url,
            json=webhook_payload,
            headers={
                "X-Correlation-ID": corr_id,
                "X-Source-Gateway": "Enterprise-System-Integration-API-Gateway",
            },
            timeout=settings.webhook_timeout_seconds,
        )
        webhook_response_code = resp.status_code
        outbound_response_text = resp.text[:2000]
        webhook_status = "DELIVERED" if 200 <= resp.status_code < 300 else "FAILED"
    except httpx.HTTPError as exc:
        outbound_response_text = str(exc)
        logger.warning(
            "ITSM webhook delivery failed",
            extra={"ticket_number": ticket_number, "error": str(exc), "correlation_id": corr_id},
        )
    outbound_latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

    ticket = ITSMTicket(
        ticket_number=ticket_number,
        external_alert_id=alert.external_alert_id,
        plant=alert.plant.value,
        system_name=alert.system_name,
        category=alert.category,
        severity=alert.severity,
        sla_priority=sla_priority.value,
        sla_response_minutes=sla_minutes,
        target_itsm=alert.target_itsm,
        assignment_group=assignment_group,
        summary=alert.summary,
        description=alert.description,
        webhook_status=webhook_status,
        webhook_response_code=webhook_response_code,
    )
    db.add(ticket)

    outbound_audit = IntegrationAuditLog(
        correlation_id=corr_id,
        direction="OUTBOUND",
        endpoint=settings.itsm_webhook_url,
        method="POST",
        source_format="JSON",
        transformed_to_json=False,
        raw_payload=json.dumps(webhook_payload),
        normalized_payload=json.dumps(webhook_payload),
        response_payload=outbound_response_text,
        status_code=webhook_response_code or 503,
        latency_ms=outbound_latency_ms,
        client_ip="gateway-internal",
    )
    db.add(outbound_audit)
    db.commit()
    db.refresh(ticket)

    return ITSMTicketResponse(
        ticket_number=ticket.ticket_number,
        external_alert_id=ticket.external_alert_id,
        plant=ticket.plant,
        system_name=ticket.system_name,
        category=ticket.category,
        severity=ticket.severity,
        sla_priority=SLAPriority(ticket.sla_priority),
        sla_response_minutes=ticket.sla_response_minutes,
        target_itsm=ticket.target_itsm,
        assignment_group=ticket.assignment_group,
        summary=ticket.summary,
        webhook_status=ticket.webhook_status,
        webhook_response_code=ticket.webhook_response_code,
        created_at=ticket.created_at,
    )
