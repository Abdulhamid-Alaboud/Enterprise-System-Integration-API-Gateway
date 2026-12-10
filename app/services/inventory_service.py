"""Inventory management service for Eastern Province plants."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InventoryItem
from app.schemas import InventoryCreateUpdate, InventoryItemResponse


def to_inventory_response(item: InventoryItem) -> InventoryItemResponse:
    """Map an InventoryItem ORM row to its API response schema."""
    return InventoryItemResponse(
        id=item.id,
        sku=item.sku,
        name=item.name,
        category=item.category,
        plant=item.plant,
        quantity_on_hand=item.quantity_on_hand,
        reserved_quantity=item.reserved_quantity,
        reorder_level=item.reorder_level,
        unit_cost_sar=item.unit_cost_sar,
        low_stock=item.quantity_on_hand <= item.reorder_level,
        updated_at=item.updated_at,
    )


def list_inventory(
    db: Session,
    plant: str | None = None,
    category: str | None = None,
    low_stock_only: bool = False,
) -> list[InventoryItemResponse]:
    """Query inventory items with optional plant, category, and low-stock filters."""
    stmt = select(InventoryItem).order_by(InventoryItem.plant, InventoryItem.sku)
    if plant:
        stmt = stmt.where(InventoryItem.plant == plant)
    if category:
        stmt = stmt.where(InventoryItem.category == category)

    items = db.scalars(stmt).all()
    responses = [to_inventory_response(item) for item in items]
    if low_stock_only:
        responses = [item for item in responses if item.low_stock]
    return responses


def upsert_inventory_item(db: Session, payload: InventoryCreateUpdate) -> InventoryItemResponse:
    """Create a new plant SKU record or update stock/metadata for an existing one."""
    stmt = select(InventoryItem).where(
        InventoryItem.sku == payload.sku,
        InventoryItem.plant == payload.plant.value,
    )
    existing = db.scalar(stmt)

    if existing:
        existing.name = payload.name
        existing.category = payload.category
        existing.quantity_on_hand = payload.quantity_on_hand
        existing.reorder_level = payload.reorder_level
        existing.unit_cost_sar = payload.unit_cost_sar
        item = existing
    else:
        item = InventoryItem(
            sku=payload.sku,
            name=payload.name,
            category=payload.category,
            plant=payload.plant.value,
            quantity_on_hand=payload.quantity_on_hand,
            reserved_quantity=0,
            reorder_level=payload.reorder_level,
            unit_cost_sar=payload.unit_cost_sar,
        )
        db.add(item)

    db.commit()
    db.refresh(item)
    return to_inventory_response(item)
