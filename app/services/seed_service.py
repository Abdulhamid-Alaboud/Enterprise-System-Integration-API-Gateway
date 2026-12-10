"""Seed realistic Eastern Province industrial spare parts & IT/OT hardware inventory."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import InventoryItem

DEFAULT_EASTERN_PROVINCE_INVENTORY = [
    {
        "sku": "OT-PLC-S7-1500",
        "name": "Siemens S7-1500 Industrial PLC Controller",
        "category": "OT_Hardware",
        "plant": "Jubail",
        "quantity_on_hand": 24,
        "reorder_level": 5,
        "unit_cost_sar": Decimal("4850.00"),
    },
    {
        "sku": "OT-SW-IE4000",
        "name": "Cisco IE-4000 Ruggedized Industrial Switch",
        "category": "OT_Hardware",
        "plant": "Jubail",
        "quantity_on_hand": 15,
        "reorder_level": 4,
        "unit_cost_sar": Decimal("6200.00"),
    },
    {
        "sku": "SP-VALVE-DN100",
        "name": "Pneumatic Control Valve Actuator DN100",
        "category": "Spare_Parts",
        "plant": "Dammam",
        "quantity_on_hand": 30,
        "reorder_level": 8,
        "unit_cost_sar": Decimal("1950.00"),
    },
    {
        "sku": "IT-SRV-DL380-G11",
        "name": "HPE ProLiant DL380 Gen11 Rack Server",
        "category": "IT_Infrastructure",
        "plant": "Dhahran",
        "quantity_on_hand": 8,
        "reorder_level": 2,
        "unit_cost_sar": Decimal("18500.00"),
    },
    {
        "sku": "IT-FW-FG200F",
        "name": "Fortinet FortiGate 200F Next-Gen Firewall",
        "category": "IT_Infrastructure",
        "plant": "Khobar",
        "quantity_on_hand": 10,
        "reorder_level": 3,
        "unit_cost_sar": Decimal("9400.00"),
    },
    {
        "sku": "OT-SENS-PT100",
        "name": "Rosemount Pressure & Temp Transmitter PT100",
        "category": "Safety_Instrumentation",
        "plant": "Dammam",
        "quantity_on_hand": 40,
        "reorder_level": 10,
        "unit_cost_sar": Decimal("1120.00"),
    },
    {
        "sku": "SP-UPS-10KVA",
        "name": "APC Smart-UPS On-Line 10kVA Rack/Tower",
        "category": "IT_Infrastructure",
        "plant": "Khobar",
        "quantity_on_hand": 6,
        "reorder_level": 2,
        "unit_cost_sar": Decimal("7800.00"),
    },
    {
        "sku": "OT-HMI-15IN",
        "name": "Allen-Bradley PanelView Plus 7 15-inch HMI",
        "category": "OT_Hardware",
        "plant": "Dhahran",
        "quantity_on_hand": 12,
        "reorder_level": 3,
        "unit_cost_sar": Decimal("5300.00"),
    },
]


def seed_initial_inventory(db: Session) -> int:
    """Populate initial inventory if the table is empty. Returns count inserted."""
    existing_count = db.scalar(select(func.count()).select_from(InventoryItem)) or 0
    if existing_count > 0:
        return 0

    for row in DEFAULT_EASTERN_PROVINCE_INVENTORY:
        db.add(InventoryItem(**row, reserved_quantity=0))

    db.commit()
    return len(DEFAULT_EASTERN_PROVINCE_INVENTORY)
