"""Tests for Order-to-Inventory integration, atomic deductions, and oversell prevention."""

from fastapi.testclient import TestClient


def test_order_json_happy_path_deducts_inventory(client: TestClient, auth_headers: dict[str, str]):
    inv_before = client.get("/api/v1/inventory", params={"plant": "Jubail"}, headers=auth_headers).json()
    plc_before = next(item for item in inv_before if item["sku"] == "OT-PLC-S7-1500")["quantity_on_hand"]

    payload = {
        "order_reference": "PO-JUB-TEST-001",
        "source_system": "Odoo-ERP",
        "plant": "Jubail",
        "cost_center": "CC-JUB-OT-01",
        "items": [{"sku": "OT-PLC-S7-1500", "quantity": 3}],
    }
    resp = client.post("/api/v1/integrations/orders", json=payload, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["order_reference"] == "PO-JUB-TEST-001"
    assert data["source_format"] == "JSON"
    assert data["status"] == "CONFIRMED"
    assert data["total_items"] == 3
    assert data["lines"][0]["remaining_quantity_on_hand"] == plc_before - 3


def test_order_insufficient_inventory_returns_409_and_rolls_back(client: TestClient, auth_headers: dict[str, str]):
    inv_before = client.get("/api/v1/inventory", params={"plant": "Jubail"}, headers=auth_headers).json()
    plc_before = next(item for item in inv_before if item["sku"] == "OT-PLC-S7-1500")["quantity_on_hand"]
    sw_before = next(item for item in inv_before if item["sku"] == "OT-SW-IE4000")["quantity_on_hand"]

    # First item has enough stock, second item exceeds stock -> must reject atomically
    payload = {
        "order_reference": "PO-JUB-OVERSELL-001",
        "source_system": "SAP-ECC",
        "plant": "Jubail",
        "items": [
            {"sku": "OT-PLC-S7-1500", "quantity": 1},
            {"sku": "OT-SW-IE4000", "quantity": 999},
        ],
    }
    resp = client.post("/api/v1/integrations/orders", json=payload, headers=auth_headers)
    assert resp.status_code == 409
    assert "shortages" in resp.json()["detail"]

    inv_after = client.get("/api/v1/inventory", params={"plant": "Jubail"}, headers=auth_headers).json()
    plc_after = next(item for item in inv_after if item["sku"] == "OT-PLC-S7-1500")["quantity_on_hand"]
    sw_after = next(item for item in inv_after if item["sku"] == "OT-SW-IE4000")["quantity_on_hand"]
    assert plc_after == plc_before
    assert sw_after == sw_before


def test_order_invalid_payload_returns_422(client: TestClient, auth_headers: dict[str, str]):
    # Negative quantity and invalid plant
    payload = {
        "order_reference": "PO-BAD-001",
        "source_system": "Odoo-ERP",
        "plant": "Riyadh",
        "items": [{"sku": "OT-PLC-S7-1500", "quantity": -5}],
    }
    resp = client.post("/api/v1/integrations/orders", json=payload, headers=auth_headers)
    assert resp.status_code == 422


def test_order_unknown_sku_at_plant_returns_404(client: TestClient, auth_headers: dict[str, str]):
    payload = {
        "order_reference": "PO-UNKNOWN-SKU-001",
        "source_system": "Odoo-ERP",
        "plant": "Khobar",
        "items": [{"sku": "NON-EXISTENT-SKU", "quantity": 1}],
    }
    resp = client.post("/api/v1/integrations/orders", json=payload, headers=auth_headers)
    assert resp.status_code == 404
