"""Order-to-Inventory integration router supporting JSON and legacy ERP XML."""

import json
import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import OrderIntegrationRequest, OrderIntegrationResponse
from app.security import verify_api_key
from app.services.audit_service import record_audit_log
from app.services.order_service import process_order_integration
from app.services.xml_transformer import parse_erp_order_xml

router = APIRouter(
    prefix="/api/v1/integrations/orders",
    tags=["Order-to-Inventory Integration"],
    dependencies=[Depends(verify_api_key)],
)

_ORDER_OPENAPI_EXTRA = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {
                "schema": OrderIntegrationRequest.model_json_schema(),
                "example": {
                    "order_reference": "PO-EP-2026-1042",
                    "source_system": "Odoo-ERP",
                    "plant": "Jubail",
                    "cost_center": "CC-JUB-OT-01",
                    "items": [{"sku": "OT-PLC-S7-1500", "quantity": 2}],
                },
            },
            "application/xml": {
                "schema": {"type": "string"},
                "example": (
                    "<PurchaseOrder>"
                    "<OrderReference>PO-SAP-2026-8801</OrderReference>"
                    "<SourceSystem>SAP-ECC-XML</SourceSystem>"
                    "<Plant>Dammam</Plant>"
                    "<CostCenter>CC-DAM-MNT-04</CostCenter>"
                    "<Items><Item><SKU>SP-VALVE-DN100</SKU><Quantity>3</Quantity></Item></Items>"
                    "</PurchaseOrder>"
                ),
            },
        },
    }
}


@router.post(
    "",
    response_model=OrderIntegrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest JSON or legacy ERP XML order and deduct plant inventory atomically",
    openapi_extra=_ORDER_OPENAPI_EXTRA,
)
async def integrate_order(
    request: Request,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        description="Optional idempotency key to prevent duplicate order deductions.",
    ),
    db: Session = Depends(get_db),
):
    """
    Accept a JSON or legacy ERP XML purchase/material order, validate stock availability,
    deduct inventory atomically, and prevent overselling (HTTP 409 Conflict).
    """
    start_time = time.perf_counter()
    correlation_id = getattr(request.state, "correlation_id", None) or str(uuid.uuid4())
    client_ip = request.client.host if request.client else None
    content_type = (request.headers.get("content-type") or "application/json").lower()

    raw_bytes = await request.body()
    raw_text = raw_bytes.decode("utf-8", errors="replace")
    is_xml = "xml" in content_type or raw_text.lstrip().startswith("<")
    source_format = "XML" if is_xml else "JSON"
    normalized_payload_str: str | None = None
    response_payload_str: str | None = None
    response_status = status.HTTP_500_INTERNAL_SERVER_ERROR

    try:
        if is_xml:
            order_req, normalized_dict = parse_erp_order_xml(raw_bytes)
            normalized_payload_str = json.dumps(normalized_dict)
        else:
            try:
                body_json = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Malformed JSON payload: {exc.msg}",
                ) from exc
            order_req = OrderIntegrationRequest.model_validate(body_json)
            normalized_payload_str = order_req.model_dump_json()

        order_resp, response_status = process_order_integration(
            db=db,
            order_req=order_req,
            source_format=source_format,
            idempotency_key=idempotency_key,
        )
        response_payload_str = order_resp.model_dump_json()
        return JSONResponse(
            status_code=response_status,
            content=order_resp.model_dump(mode="json"),
        )

    except ValueError as exc:
        response_status = status.HTTP_422_UNPROCESSABLE_ENTITY
        err_body = {"detail": str(exc)}
        response_payload_str = json.dumps(err_body)
        return JSONResponse(status_code=response_status, content=err_body)

    except ValidationError as exc:
        response_status = status.HTTP_422_UNPROCESSABLE_ENTITY
        err_body = {"detail": exc.errors()}
        response_payload_str = json.dumps(err_body, default=str)
        return JSONResponse(status_code=response_status, content=json.loads(response_payload_str))

    except HTTPException as exc:
        db.rollback()
        response_status = exc.status_code
        err_body = {"detail": exc.detail}
        response_payload_str = json.dumps(err_body, default=str)
        return JSONResponse(status_code=response_status, content=err_body)

    finally:
        latency_ms = (time.perf_counter() - start_time) * 1000
        record_audit_log(
            db=db,
            correlation_id=correlation_id,
            direction="INBOUND",
            endpoint="/api/v1/integrations/orders",
            method="POST",
            source_format=source_format,
            transformed_to_json=is_xml and normalized_payload_str is not None,
            raw_payload=raw_text,
            normalized_payload=normalized_payload_str,
            response_payload=response_payload_str,
            status_code=response_status,
            latency_ms=latency_ms,
            client_ip=client_ip,
            idempotency_key=idempotency_key,
        )
