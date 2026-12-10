"""Tests for ITSM ticket auto-escalation, SLA assignment, and webhook delivery."""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient


def test_itsm_critical_alert_escalation_and_webhook_success(client: TestClient, auth_headers: dict[str, str]):
    mock_response = MagicMock()
    mock_response.status_code = 202
    mock_response.text = '{"accepted": true}'

    with patch("app.services.ticket_service.httpx.post", return_value=mock_response) as mock_post:
        resp = client.post(
            "/api/v1/integrations/tickets",
            json={
                "external_alert_id": "ZBX-JUB-5501",
                "plant": "Jubail",
                "system_name": "SCADA-PLC-04",
                "category": "OT_Network",
                "severity": "critical",
                "production_impact": True,
                "target_itsm": "GLPI",
                "summary": "Core OT switch packet loss > 40%",
                "description": "Sustained packet loss on Jubail SCADA uplink.",
            },
            headers=auth_headers,
        )

    assert resp.status_code == 201
    data = resp.json()
    assert data["sla_priority"] == "Critical"
    assert data["sla_response_minutes"] == 15
    assert data["assignment_group"] == "Jubail-OT-Network-Ops"
    assert data["webhook_status"] == "DELIVERED"
    assert data["webhook_response_code"] == 202
    assert mock_post.called


def test_itsm_sla_priority_rules_and_listing(client: TestClient, auth_headers: dict[str, str]):
    mock_response = MagicMock()
    mock_response.status_code = 202
    mock_response.text = '{"accepted": true}'

    with patch("app.services.ticket_service.httpx.post", return_value=mock_response):
        resp_low = client.post(
            "/api/v1/integrations/tickets",
            json={
                "external_alert_id": "MON-DHA-1002",
                "plant": "Dhahran",
                "system_name": "Print-Spooler-02",
                "category": "Hardware_Failure",
                "severity": "low",
                "production_impact": False,
                "target_itsm": "ServiceNow",
                "summary": "Printer toner low warning",
                "description": "Office printer toner level at 10%.",
            },
            headers=auth_headers,
        )
    assert resp_low.status_code == 201
    assert resp_low.json()["sla_priority"] == "Low"
    assert resp_low.json()["sla_response_minutes"] == 480

    list_resp = client.get("/api/v1/integrations/tickets", params={"plant": "Dhahran"}, headers=auth_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) >= 1
