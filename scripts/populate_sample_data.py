"""Sample integration script to populate realistic audit logs and test records."""

import os
import sys
import uuid

import httpx

BASE_URL = os.getenv("GATEWAY_BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("API_KEY", "ep-gateway-secret-key-2026")
HEADERS = {"X-API-Key": API_KEY}


def main() -> int:
    run_suffix = uuid.uuid4().hex[:6].upper()
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        print("1. Checking /health ...")
        r_health = client.get("/health")
        print(f"   Status: {r_health.status_code} -> {r_health.json()}")

        print("2. Fetching Jubail inventory ...")
        r_inv = client.get("/api/v1/inventory", params={"plant": "Jubail"}, headers=HEADERS)
        print(f"   Status: {r_inv.status_code} -> {len(r_inv.json())} SKU(s) found")

        print("3. Sending JSON Order (with Idempotency-Key) ...")
        idem_key = f"idem-jubail-{run_suffix}"
        json_order = {
            "order_reference": f"PO-JUB-2026-{run_suffix}",
            "source_system": "Odoo-ERP",
            "plant": "Jubail",
            "cost_center": "CC-JUB-OT-01",
            "items": [
                {"sku": "OT-PLC-S7-1500", "quantity": 1},
                {"sku": "OT-SW-IE4000", "quantity": 1},
            ],
        }
        r_order_1 = client.post(
            "/api/v1/integrations/orders",
            json=json_order,
            headers={**HEADERS, "Idempotency-Key": idem_key},
        )
        print(f"   First call: {r_order_1.status_code} -> idempotent_replay={r_order_1.json().get('idempotent_replay')}")

        r_order_replay = client.post(
            "/api/v1/integrations/orders",
            json=json_order,
            headers={**HEADERS, "Idempotency-Key": idem_key},
        )
        print(f"   Replay call: {r_order_replay.status_code} -> idempotent_replay={r_order_replay.json().get('idempotent_replay')}")

        print("4. Sending Legacy SAP-ECC XML Order ...")
        xml_order = f"""<?xml version="1.0" encoding="UTF-8"?>
<PurchaseOrder>
    <OrderReference>PO-SAP-XML-{run_suffix}</OrderReference>
    <SourceSystem>SAP-ECC-XML</SourceSystem>
    <Plant>Dammam</Plant>
    <CostCenter>CC-DAM-MNT-04</CostCenter>
    <Items>
        <Item>
            <SKU>SP-VALVE-DN100</SKU>
            <Quantity>2</Quantity>
        </Item>
        <Item>
            <SKU>OT-SENS-PT100</SKU>
            <Quantity>3</Quantity>
        </Item>
    </Items>
</PurchaseOrder>"""
        r_xml = client.post(
            "/api/v1/integrations/orders",
            content=xml_order,
            headers={**HEADERS, "Content-Type": "application/xml"},
        )
        print(f"   XML order status: {r_xml.status_code} -> source_format={r_xml.json().get('source_format')}")

        print("5. Triggering HTTP 409 Conflict (Overselling Protection) ...")
        r_conflict = client.post(
            "/api/v1/integrations/orders",
            json={
                "order_reference": f"PO-OVERSELL-{run_suffix}",
                "source_system": "Procurement-Portal",
                "plant": "Khobar",
                "items": [{"sku": "SP-UPS-10KVA", "quantity": 999}],
            },
            headers=HEADERS,
        )
        print(f"   Oversell attempt: {r_conflict.status_code} -> {r_conflict.json()}")

        print("6. Escalating Critical OT Network Alert to ITSM ...")
        r_ticket = client.post(
            "/api/v1/integrations/tickets",
            json={
                "external_alert_id": f"ZBX-JUB-{run_suffix}",
                "plant": "Jubail",
                "system_name": "SCADA-PLC-04",
                "category": "OT_Network",
                "severity": "critical",
                "production_impact": True,
                "target_itsm": "GLPI",
                "summary": "Core OT switch packet loss > 40% in Jubail Plant 2",
                "description": "Sustained packet loss detected on SCADA-PLC-04 uplink interface.",
            },
            headers=HEADERS,
        )
        print(f"   Ticket created: {r_ticket.status_code} -> {r_ticket.json()}")

        print("7. Querying Integration Audit Logs ...")
        r_logs = client.get("/api/v1/integrations/logs", params={"limit": 10}, headers=HEADERS)
        print(f"   Audit log entries retrieved: {len(r_logs.json())}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
