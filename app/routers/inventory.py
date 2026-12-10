"""Inventory management endpoints for Eastern Province plants."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import InventoryCreateUpdate, InventoryItemResponse, PlantCode
from app.security import verify_api_key
from app.services.inventory_service import list_inventory, upsert_inventory_item

router = APIRouter(
    prefix="/api/v1/inventory",
    tags=["Inventory Sync"],
    dependencies=[Depends(verify_api_key)],
)


@router.get(
    "",
    response_model=list[InventoryItemResponse],
    summary="List plant inventory levels",
)
def get_inventory(
    plant: PlantCode | None = Query(default=None, description="Filter by plant (Dammam, Khobar, Jubail, Dhahran)"),
    category: str | None = Query(default=None, description="Filter by hardware/parts category"),
    low_stock_only: bool = Query(default=False, description="Return only items at or below reorder level"),
    db: Session = Depends(get_db),
) -> list[InventoryItemResponse]:
    """Retrieve spare parts and IT/OT hardware stock levels across Eastern Province plants."""
    return list_inventory(
        db=db,
        plant=plant.value if plant else None,
        category=category,
        low_stock_only=low_stock_only,
    )


@router.put(
    "",
    response_model=InventoryItemResponse,
    summary="Create or restock an inventory SKU at a plant",
)
def upsert_inventory(
    payload: InventoryCreateUpdate,
    db: Session = Depends(get_db),
) -> InventoryItemResponse:
    """Create a new plant SKU record or update its stock quantity and metadata."""
    return upsert_inventory_item(db=db, payload=payload)
