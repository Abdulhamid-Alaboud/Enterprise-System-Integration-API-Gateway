"""Atomic order-to-inventory integration service with idempotency support."""

import hashlib
import json
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IdempotencyRecord, IntegrationOrder, InventoryItem
from app.schemas import OrderIntegrationRequest, OrderIntegrationResponse, OrderLineResult


def _compute_payload_hash(order_req: OrderIntegrationRequest) -> str:
    canonical = json.dumps(order_req.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def process_order_integration(
    db: Session,
    order_req: OrderIntegrationRequest,
    source_format: Literal["JSON", "XML"],
    idempotency_key: str | None = None,
) -> tuple[OrderIntegrationResponse, int]:
    """
    Validate stock, deduct inventory atomically, and persist the integration order.

    Returns a tuple of (OrderIntegrationResponse, http_status_code).
    Raises HTTP 409 Conflict if stock is insufficient or order_reference already exists.
    """
    endpoint_name = "/api/v1/integrations/orders"
    payload_hash = _compute_payload_hash(order_req)

    if idempotency_key:
        existing_idem = db.scalar(
            select(IdempotencyRecord).where(IdempotencyRecord.idempotency_key == idempotency_key)
        )
        if existing_idem:
            if existing_idem.request_hash != payload_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency-Key was already used with a different request payload.",
                )
            cached = OrderIntegrationResponse.model_validate_json(existing_idem.response_body)
            cached.idempotent_replay = True
            return cached, existing_idem.status_code

    existing_order = db.scalar(
        select(IntegrationOrder).where(IntegrationOrder.order_reference == order_req.order_reference)
    )
    if existing_order:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order reference '{order_req.order_reference}' has already been processed.",
        )

    skus = [line.sku for line in order_req.items]
    stmt = select(InventoryItem).where(
        InventoryItem.plant == order_req.plant.value,
        InventoryItem.sku.in_(skus),
    )
    if db.bind and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()

    inventory_rows = db.scalars(stmt).all()
    inventory_by_sku = {row.sku: row for row in inventory_rows}

    missing_skus = [sku for sku in skus if sku not in inventory_by_sku]
    if missing_skus:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SKU(s) not found at plant '{order_req.plant.value}': {', '.join(missing_skus)}",
        )

    insufficient: list[dict[str, object]] = []
    for line in order_req.items:
        inv = inventory_by_sku[line.sku]
        if inv.quantity_on_hand < line.quantity:
            insufficient.append(
                {
                    "sku": line.sku,
                    "requested": line.quantity,
                    "available": inv.quantity_on_hand,
                }
            )

    if insufficient:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": f"Insufficient inventory at plant '{order_req.plant.value}'. Order rejected to prevent overselling.",
                "shortages": insufficient,
            },
        )

    line_results: list[OrderLineResult] = []
    total_amount = Decimal("0.00")
    total_items = 0

    for line in order_req.items:
        inv = inventory_by_sku[line.sku]
        inv.quantity_on_hand -= line.quantity
        line_total = (inv.unit_cost_sar * line.quantity).quantize(Decimal("0.01"))
        total_amount += line_total
        total_items += line.quantity
        line_results.append(
            OrderLineResult(
                sku=line.sku,
                requested_quantity=line.quantity,
                remaining_quantity_on_hand=inv.quantity_on_hand,
                unit_cost_sar=inv.unit_cost_sar,
                line_total_sar=line_total,
            )
        )

    order_record = IntegrationOrder(
        order_reference=order_req.order_reference,
        source_system=order_req.source_system,
        source_format=source_format,
        plant=order_req.plant.value,
        cost_center=order_req.cost_center,
        status="CONFIRMED",
        total_items=total_items,
        total_amount_sar=total_amount,
        idempotency_key=idempotency_key,
        items_json=json.dumps([line.model_dump(mode="json") for line in line_results]),
    )
    db.add(order_record)
    db.flush()

    response = OrderIntegrationResponse(
        order_reference=order_record.order_reference,
        source_system=order_record.source_system,
        source_format=source_format,
        plant=order_record.plant,
        status=order_record.status,
        total_items=order_record.total_items,
        total_amount_sar=order_record.total_amount_sar,
        idempotent_replay=False,
        lines=line_results,
        created_at=order_record.created_at,
    )

    if idempotency_key:
        idem_record = IdempotencyRecord(
            idempotency_key=idempotency_key,
            endpoint=endpoint_name,
            request_hash=payload_hash,
            status_code=status.HTTP_201_CREATED,
            response_body=response.model_dump_json(),
        )
        db.add(idem_record)

    db.commit()
    return response, status.HTTP_201_CREATED
