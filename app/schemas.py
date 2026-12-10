"""Pydantic v2 request and response schemas for the API Gateway."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PlantCode(StrEnum):
    """Supported Eastern Province industrial plant locations."""

    DAMMAM = "Dammam"
    KHOBAR = "Khobar"
    JUBAIL = "Jubail"
    DHAHRAN = "Dhahran"


class SLAPriority(StrEnum):
    """ITSM Service Level Agreement priority levels."""

    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class InventoryCreateUpdate(BaseModel):
    """Payload to create or restock an inventory item at a plant."""

    sku: str = Field(..., min_length=2, max_length=64, examples=["OT-PLC-S7-1500"])
    name: str = Field(..., min_length=2, max_length=200, examples=["Siemens S7-1500 PLC Module"])
    category: str = Field(..., min_length=2, max_length=64, examples=["OT_Hardware"])
    plant: PlantCode = Field(..., examples=[PlantCode.JUBAIL])
    quantity_on_hand: int = Field(..., ge=0, examples=[25])
    reorder_level: int = Field(default=5, ge=0, examples=[5])
    unit_cost_sar: Decimal = Field(..., ge=Decimal("0.00"), examples=[Decimal("4850.00")])


class InventoryItemResponse(BaseModel):
    """Inventory item representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    category: str
    plant: str
    quantity_on_hand: int
    reserved_quantity: int
    reorder_level: int
    unit_cost_sar: Decimal
    low_stock: bool = False
    updated_at: datetime


class OrderLineItem(BaseModel):
    """Single SKU line item inside an order integration request."""

    sku: str = Field(..., min_length=2, max_length=64, examples=["OT-PLC-S7-1500"])
    quantity: int = Field(..., gt=0, le=10000, examples=[2])


class OrderIntegrationRequest(BaseModel):
    """Canonical JSON representation of a purchase/material order."""

    order_reference: str = Field(..., min_length=3, max_length=64, examples=["PO-EP-2026-1042"])
    source_system: str = Field(default="SAP-ECC", min_length=2, max_length=64, examples=["SAP-ECC"])
    plant: PlantCode = Field(..., examples=[PlantCode.JUBAIL])
    cost_center: str | None = Field(default=None, max_length=64, examples=["CC-JUB-OT-01"])
    items: list[OrderLineItem] = Field(..., min_length=1)

    @field_validator("items")
    @classmethod
    def ensure_unique_skus(cls, items: list[OrderLineItem]) -> list[OrderLineItem]:
        seen: set[str] = set()
        for item in items:
            if item.sku in seen:
                raise ValueError(f"Duplicate SKU '{item.sku}' in order line items.")
            seen.add(item.sku)
        return items


class OrderLineResult(BaseModel):
    """Updated inventory state for a processed order line."""

    sku: str
    requested_quantity: int
    remaining_quantity_on_hand: int
    unit_cost_sar: Decimal
    line_total_sar: Decimal


class OrderIntegrationResponse(BaseModel):
    """Response returned after atomic order-to-inventory processing."""

    order_reference: str
    source_system: str
    source_format: Literal["JSON", "XML"]
    plant: str
    status: str
    total_items: int
    total_amount_sar: Decimal
    idempotent_replay: bool = False
    lines: list[OrderLineResult]
    created_at: datetime


class ITSMAlertRequest(BaseModel):
    """Inbound IT/OT monitoring alert payload for ITSM ticket auto-escalation."""

    external_alert_id: str = Field(..., min_length=2, max_length=64, examples=["ZBX-JUB-9914"])
    plant: PlantCode = Field(..., examples=[PlantCode.JUBAIL])
    system_name: str = Field(..., min_length=2, max_length=128, examples=["SCADA-PLC-04"])
    category: Literal[
        "OT_Network",
        "ERP_Database",
        "Hardware_Failure",
        "Security_Alert",
        "Power_Cooling",
    ] = Field(..., examples=["OT_Network"])
    severity: Literal["critical", "high", "medium", "low"] = Field(..., examples=["critical"])
    production_impact: bool = Field(default=False, examples=[True])
    target_itsm: Literal["GLPI", "ServiceNow"] = Field(default="GLPI", examples=["GLPI"])
    summary: str = Field(..., min_length=5, max_length=255, examples=["Core OT switch packet loss > 40%"])
    description: str = Field(
        ...,
        min_length=5,
        max_length=2000,
        examples=["Telemetry from Jubail Plant 2 indicates sustained packet loss on SCADA-PLC-04 uplink."],
    )


class ITSMTicketResponse(BaseModel):
    """Escalated ITSM ticket details and downstream webhook delivery status."""

    model_config = ConfigDict(from_attributes=True)

    ticket_number: str
    external_alert_id: str
    plant: str
    system_name: str
    category: str
    severity: str
    sla_priority: SLAPriority
    sla_response_minutes: int
    target_itsm: str
    assignment_group: str
    summary: str
    webhook_status: str
    webhook_response_code: int | None = None
    created_at: datetime


class AuditLogResponse(BaseModel):
    """Audit log entry returned by GET /api/v1/integrations/logs."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    correlation_id: str
    direction: str
    endpoint: str
    method: str
    source_format: str
    transformed_to_json: bool
    raw_payload: str | None = None
    normalized_payload: str | None = None
    response_payload: str | None = None
    status_code: int
    latency_ms: float
    client_ip: str | None = None
    idempotency_key: str | None = None
    created_at: datetime


class HealthResponse(BaseModel):
    """Service health and database connectivity status."""

    status: str
    service: str
    version: str
    environment: str
    database: str
    timestamp: datetime
