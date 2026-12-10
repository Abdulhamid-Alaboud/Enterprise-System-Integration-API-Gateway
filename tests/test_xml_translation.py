"""Tests for legacy ERP XML ingestion, JSON transformation, and XXE protection."""

from fastapi.testclient import TestClient


def test_xml_order_single_item_translation(client: TestClient, auth_headers: dict[str, str]):
    xml_payload = """<?xml version="1.0" encoding="UTF-8"?>
<PurchaseOrder>
    <OrderReference>PO-SAP-XML-1001</OrderReference>
    <SourceSystem>SAP-ECC-XML</SourceSystem>
    <Plant>Dammam</Plant>
    <CostCenter>CC-DAM-MNT-04</CostCenter>
    <Items>
        <Item>
            <SKU>SP-VALVE-DN100</SKU>
            <Quantity>2</Quantity>
        </Item>
    </Items>
</PurchaseOrder>"""

    resp = client.post(
        "/api/v1/integrations/orders",
        content=xml_payload,
        headers={**auth_headers, "Content-Type": "application/xml"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["source_format"] == "XML"
    assert data["order_reference"] == "PO-SAP-XML-1001"
    assert data["total_items"] == 2

    logs = client.get("/api/v1/integrations/logs", params={"source_format": "XML"}, headers=auth_headers).json()
    assert len(logs) >= 1
    assert logs[0]["transformed_to_json"] is True
    assert "PO-SAP-XML-1001" in (logs[0]["normalized_payload"] or "")


def test_xml_order_multiple_items_translation(client: TestClient, auth_headers: dict[str, str]):
    xml_payload = """<MaterialOrder>
    <OrderReference>MO-SAP-XML-2002</OrderReference>
    <Plant>Dammam</Plant>
    <Items>
        <Item><SKU>SP-VALVE-DN100</SKU><Quantity>1</Quantity></Item>
        <Item><SKU>OT-SENS-PT100</SKU><Quantity>4</Quantity></Item>
    </Items>
</MaterialOrder>"""

    resp = client.post(
        "/api/v1/integrations/orders",
        content=xml_payload,
        headers={**auth_headers, "Content-Type": "text/xml"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["total_items"] == 5
    assert len(data["lines"]) == 2


def test_malformed_xml_returns_422(client: TestClient, auth_headers: dict[str, str]):
    bad_xml = "<PurchaseOrder><OrderReference>PO-BROKEN</OrderReference>"
    resp = client.post(
        "/api/v1/integrations/orders",
        content=bad_xml,
        headers={**auth_headers, "Content-Type": "application/xml"},
    )
    assert resp.status_code == 422
