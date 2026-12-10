"""Audit logging service for recording inbound and outbound integration trails."""

from sqlalchemy.orm import Session

from app.models import IntegrationAuditLog


def record_audit_log(
    db: Session,
    *,
    correlation_id: str,
    direction: str,
    endpoint: str,
    method: str,
    source_format: str,
    transformed_to_json: bool,
    raw_payload: str | None,
    normalized_payload: str | None,
    response_payload: str | None,
    status_code: int,
    latency_ms: float,
    client_ip: str | None = None,
    idempotency_key: str | None = None,
) -> IntegrationAuditLog:
    """Persist an integration audit trail record."""
    entry = IntegrationAuditLog(
        correlation_id=correlation_id,
        direction=direction,
        endpoint=endpoint,
        method=method,
        source_format=source_format,
        transformed_to_json=transformed_to_json,
        raw_payload=raw_payload[:8000] if raw_payload else None,
        normalized_payload=normalized_payload[:8000] if normalized_payload else None,
        response_payload=response_payload[:8000] if response_payload else None,
        status_code=status_code,
        latency_ms=round(latency_ms, 2),
        client_ip=client_ip,
        idempotency_key=idempotency_key,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
