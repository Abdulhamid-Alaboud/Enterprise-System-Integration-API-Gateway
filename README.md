# Enterprise System Integration API Gateway

> **CV Alignment:** *System Integration & ITSM/Order API Gateway | Python (FastAPI), REST APIs, JSON/XML, Docker (2026)*  
> Built an integration service connecting order/ticketing and inventory systems via RESTful APIs with OpenAPI/Swagger documentation, SQL persistence, automated unit/CI tests, and Docker containerization.

[![CI Pipeline](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](app/main.py)
[![Docker](https://img.shields.io/badge/Docker-Multi--Stage%20Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)

---

## 1. Architecture Overview

Designed for **Eastern Province industrial operations** across **Dammam, Khobar, Jubail, and Dhahran** plants, this gateway bridges legacy ERP purchase/material orders (JSON and SAP-ECC XML), real-time plant spare parts & IT/OT hardware inventory, and ITSM incident escalation (GLPI / ServiceNow).

![System Architecture](docs/architecture_diagram.png)

> Editable diagram source: [`docs/architecture.drawio`](docs/architecture.drawio)

```mermaid
flowchart LR
    ERP["Legacy ERP / Procurement<br/>(SAP-ECC XML / Odoo JSON)"] -->|"POST /api/v1/integrations/orders<br/>X-API-Key + Idempotency-Key"| GW
    MON["IT/OT Monitoring<br/>(SCADA / Zabbix Alerts)"] -->|"POST /api/v1/integrations/tickets<br/>X-API-Key"| GW

    subgraph GW["FastAPI Integration Gateway (:8000)"]
        AUTH["API Key Auth &<br/>Idempotency Guard"]
        XML["XML-to-JSON<br/>Transformer (lxml)"]
        ORD["Atomic Inventory<br/>Reservation & Deduction"]
        SLA["ITSM SLA Priority &<br/>Routing Engine"]
        AUD["Structured JSON Logs &<br/>SQL Audit Trail"]
    end

    GW -->|"SQLAlchemy 2.0"| DB[("PostgreSQL 16 / SQLite<br/>Inventory, Orders, Tickets, Audit Logs")]
    SLA -->|"Outbound Webhook<br/>POST /webhooks/itsm"| ITSM["ITSM / Mock ERP Receiver (:8001)<br/>(GLPI / ServiceNow Simulation)"]
```

---

## 2. Key Enterprise Capabilities

- **Dual-Format Order Ingestion (`JSON` & Legacy `XML`):** Ingests modern JSON payloads and legacy ERP `<PurchaseOrder>` / `<MaterialOrder>` XML payloads via `lxml` (with XXE protection) and `xmltodict`, normalizing both into canonical Pydantic v2 models.
- **Atomic Inventory Control & Oversell Prevention:** Validates and deducts plant stock (`Dammam`, `Khobar`, `Jubail`, `Dhahran`) inside a single database transaction (`SELECT ... FOR UPDATE` on PostgreSQL). Returns **HTTP 409 Conflict** with exact shortage details if any SKU has insufficient stock.
- **Idempotency-Key Protection:** Prevents duplicate order processing and double stock deductions during network retries. Reusing an `Idempotency-Key` with a conflicting payload returns **HTTP 409 Conflict**.
- **ITSM Ticket Auto-Escalation & SLA Routing:** Converts IT/OT monitoring alerts into ITSM tickets, automatically calculates SLA priority (`Critical` 15m, `High` 60m, `Medium` 240m, `Low` 480m), routes to plant-specific assignment groups, and dispatches an outbound webhook notification.
- **Full Audit Trail & Structured JSON Logging:** Every inbound and outbound request is recorded in `integration_audit_logs` with `correlation_id`, raw/normalized payloads, XML-to-JSON transformation flag, HTTP status code, and latency (`ms`).

---

## 3. API Endpoints

All `/api/v1/*` endpoints require the `X-API-Key` header (default local/compose key: `ep-gateway-secret-key-2026`).

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Verifies service status and SQL database connectivity |
| `GET` | `/docs` | Public | Interactive OpenAPI / Swagger UI documentation |
| `GET` | `/api/v1/inventory` | `X-API-Key` | List plant inventory (filter by `plant`, `category`, `low_stock_only`) |
| `PUT` | `/api/v1/inventory` | `X-API-Key` | Create or restock an inventory SKU at a plant |
| `POST` | `/api/v1/integrations/orders` | `X-API-Key` | Ingest JSON or legacy XML order, deduct stock atomically (`Idempotency-Key` supported) |
| `POST` | `/api/v1/integrations/tickets` | `X-API-Key` | Escalate IT/OT alert to ITSM with SLA routing & outbound webhook |
| `GET` | `/api/v1/integrations/tickets` | `X-API-Key` | List escalated ITSM tickets (filter by `plant`, `sla_priority`) |
| `GET` | `/api/v1/integrations/logs` | `X-API-Key` | Query inbound/outbound audit trail and XML-to-JSON transformation logs |

---

## 4. Quick Start

### Option A: Docker Compose (Recommended — API Gateway + PostgreSQL + ITSM Webhook Receiver)

```bash
docker compose up -d --build
```

Verify running services:
- **Swagger UI:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health
- **ITSM Webhook Receiver Events:** http://localhost:8001/webhooks/events

Populate realistic Eastern Province orders, XML translations, 409 conflict tests, ITSM tickets, and audit logs:

```bash
python scripts/populate_sample_data.py
```

### Option B: Local Python Development & Automated Tests

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run unit & integration tests
pytest -v

# Start local server (SQLite)
uvicorn app.main:app --reload --port 8000
```

---

## 5. Sample `curl` Requests

### 1. Order-to-Inventory Integration (JSON + Idempotency-Key)

```bash
curl -X POST "http://localhost:8000/api/v1/integrations/orders" \
  -H "X-API-Key: ep-gateway-secret-key-2026" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: idem-jubail-2026-001" \
  -d '{
    "order_reference": "PO-EP-2026-1042",
    "source_system": "Odoo-ERP",
    "plant": "Jubail",
    "cost_center": "CC-JUB-OT-01",
    "items": [
      {"sku": "OT-PLC-S7-1500", "quantity": 2}
    ]
  }'
```

### 2. Order-to-Inventory Integration (Legacy SAP-ECC XML)

```bash
curl -X POST "http://localhost:8000/api/v1/integrations/orders" \
  -H "X-API-Key: ep-gateway-secret-key-2026" \
  -H "Content-Type: application/xml" \
  -d '<?xml version="1.0" encoding="UTF-8"?>
<PurchaseOrder>
  <OrderReference>PO-SAP-2026-8801</OrderReference>
  <SourceSystem>SAP-ECC-XML</SourceSystem>
  <Plant>Dammam</Plant>
  <CostCenter>CC-DAM-MNT-04</CostCenter>
  <Items>
    <Item>
      <SKU>SP-VALVE-DN100</SKU>
      <Quantity>3</Quantity>
    </Item>
  </Items>
</PurchaseOrder>'
```

### 3. ITSM Ticket Auto-Escalation (Critical OT Alert)

```bash
curl -X POST "http://localhost:8000/api/v1/integrations/tickets" \
  -H "X-API-Key: ep-gateway-secret-key-2026" \
  -H "Content-Type: application/json" \
  -d '{
    "external_alert_id": "ZBX-JUB-9914",
    "plant": "Jubail",
    "system_name": "SCADA-PLC-04",
    "category": "OT_Network",
    "severity": "critical",
    "production_impact": true,
    "target_itsm": "GLPI",
    "summary": "Core OT switch packet loss > 40%",
    "description": "Sustained packet loss detected on Jubail SCADA uplink."
  }'
```

---

## 6. Live Verification & Screenshots (`docs/screenshots/`)

| Swagger UI (OpenAPI 3.1 Endpoints) | Health Check (`200 OK` + Correlation ID) |
| :---: | :---: |
| ![Swagger UI Endpoints](docs/screenshots/01_swagger_endpoints.png) | ![Swagger Health 200](docs/screenshots/02_swagger_health_200.png) |

### Outbound ITSM Webhook Delivery (`http://localhost:8001/webhooks/events`)

![ITSM Webhook Events](docs/screenshots/03_itsm_webhook_events.png)

---

## 7. Project Structure

```text
Enterprise-System-Integration-API-Gateway/
├── app/
│   ├── main.py                  # FastAPI app, lifespan seeding, structured JSON logging middleware
│   ├── config.py                # Pydantic Settings configuration
│   ├── database.py              # SQLAlchemy 2.0 engine & session dependency
│   ├── models.py                # Inventory, Orders, Idempotency, ITSM Tickets, Audit Logs
│   ├── schemas.py               # Pydantic v2 request/response contracts
│   ├── security.py              # X-API-Key header validation
│   ├── logging_config.py        # Structured JSON log formatter
│   ├── routers/                 # Modular route handlers (health, inventory, orders, tickets, logs)
│   └── services/                # XML transformer, atomic order/inventory, ITSM SLA & webhook, audit
├── webhook_receiver/
│   └── main.py                  # Lightweight ITSM / Mock ERP webhook receiver service
├── scripts/
│   └── populate_sample_data.py  # Live integration & audit log seeding script
├── tests/                       # Pytest suite (orders, XML, ITSM, idempotency, auth)
├── docs/
│   ├── postman_collection.json  # Ready-to-import Postman collection
│   └── screenshots/             # Swagger UI & webhook screenshots
├── .github/workflows/ci.yml     # GitHub Actions (Ruff + Pytest + Docker build)
├── Dockerfile                   # Multi-stage production Dockerfile
├── docker-compose.yml           # API Gateway + PostgreSQL 16 + ITSM Webhook Receiver
└── requirements.txt
```
