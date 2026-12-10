"""Lightweight ITSM / Mock ERP webhook receiver service for integration testing."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("itsm_webhook_receiver")

app = FastAPI(
    title="ITSM & Mock ERP Webhook Receiver",
    version="1.0.0",
    description="Simulates downstream GLPI/ServiceNow & ERP webhook endpoints.",
)

_RECEIVED_EVENTS: list[dict[str, Any]] = []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "itsm-webhook-receiver"}


@app.post("/webhooks/itsm", status_code=202)
async def receive_itsm_webhook(request: Request) -> dict[str, Any]:
    """Receive ticket escalation webhooks from the API Gateway."""
    payload = await request.json()
    event = {
        "received_at": datetime.now(UTC).isoformat(),
        "correlation_id": request.headers.get("X-Correlation-ID"),
        "payload": payload,
    }
    _RECEIVED_EVENTS.append(event)
    if len(_RECEIVED_EVENTS) > 200:
        _RECEIVED_EVENTS.pop(0)

    logger.info("Received ITSM webhook event: %s", json.dumps(event))
    return {
        "accepted": True,
        "external_ticket_ref": f"GLPI-{payload.get('ticket_number', 'UNKNOWN')}",
        "received_at": event["received_at"],
    }


@app.get("/webhooks/events")
def list_received_events() -> list[dict[str, Any]]:
    """Inspect recently received webhook notifications."""
    return list(reversed(_RECEIVED_EVENTS))
