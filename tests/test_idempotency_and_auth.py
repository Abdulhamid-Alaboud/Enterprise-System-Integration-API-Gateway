"""Tests for Idempotency-Key protection, API key auth, inventory, and audit logs."""

from fastapi.testclient import TestClient


def test_missing_or_invalid_api_key_returns_401(client: TestClient):
    assert client.get("/api/v1/inventory").status_code == 401
    assert client.get("/api/v1/inventory", headers={"X-API-Key": "wrong-key"}).status_code == 401


def test_health_endpoint_is_public(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"
    assert resp.json()["database"] == "connected"


def test_idempotency_key_prevents_duplicate_deduction(client: TestClient, auth_headers: dict[str, str]):
    inv_before = client.get("/api/v1/inventory", params={"plant": "Khobar"}, headers=auth_headers).json()
    fw_before = next(item for item in inv_before if item["sku"] == "IT-FW-FG200F")["quantity_on_hand"]

    payload = {
        "order_reference": "PO-KHO-IDEM-001",
        "source_system": "Odoo-ERP",
        "plant": "Khobar",
        "items": [{"sku": "IT-FW-FG200F", "quantity": 2}],
    }
    headers = {**auth_headers, "Idempotency-Key": "idem-khobar-unique-123"}

    r1 = client.post("/api/v1/integrations/orders", json=payload, headers=headers)
    assert r1.status_code == 201
    assert r1.json()["idempotent_replay"] is False

    r2 = client.post("/api/v1/integrations/orders", json=payload, headers=headers)
    assert r2.status_code == 201
    assert r2.json()["idempotent_replay"] is True

    inv_after = client.get("/api/v1/inventory", params={"plant": "Khobar"}, headers=auth_headers).json()
    fw_after = next(item for item in inv_after if item["sku"] == "IT-FW-FG200F")["quantity_on_hand"]
    assert fw_after == fw_before - 2

    # Reusing the same Idempotency-Key with a different payload must be rejected
    different_payload = {**payload, "items": [{"sku": "IT-FW-FG200F", "quantity": 3}]}
    r3 = client.post("/api/v1/integrations/orders", json=different_payload, headers=headers)
    assert r3.status_code == 409


def test_inventory_upsert_and_low_stock_filter(client: TestClient, auth_headers: dict[str, str]):
    upsert_resp = client.put(
        "/api/v1/inventory",
        json={
            "sku": "OT-TEST-LOW-01",
            "name": "Test Low Stock Sensor",
            "category": "OT_Hardware",
            "plant": "Dammam",
            "quantity_on_hand": 1,
            "reorder_level": 5,
            "unit_cost_sar": "350.00",
        },
        headers=auth_headers,
    )
    assert upsert_resp.status_code == 200
    assert upsert_resp.json()["low_stock"] is True

    low_resp = client.get(
        "/api/v1/inventory",
        params={"plant": "Dammam", "low_stock_only": True},
        headers=auth_headers,
    )
    assert low_resp.status_code == 200
    assert any(item["sku"] == "OT-TEST-LOW-01" for item in low_resp.json())
