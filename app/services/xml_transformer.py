"""Legacy ERP XML payload ingestion and JSON normalization service."""

from typing import Any

import xmltodict
from lxml import etree

from app.schemas import OrderIntegrationRequest


def parse_erp_order_xml(raw_xml: str | bytes) -> tuple[OrderIntegrationRequest, dict[str, Any]]:
    """
    Parse a legacy ERP XML purchase/material order into a validated OrderIntegrationRequest.

    Uses lxml with entity resolution and network access disabled to prevent XXE attacks,
    then normalizes single/multiple <Item> elements into a canonical JSON structure.
    """
    xml_bytes = raw_xml.encode("utf-8") if isinstance(raw_xml, str) else raw_xml
    if not xml_bytes or not xml_bytes.strip():
        raise ValueError("Empty XML payload.")

    try:
        parser = etree.XMLParser(resolve_entities=False, no_network=True, dtd_validation=False)
        root = etree.fromstring(xml_bytes, parser=parser)
        sanitized_xml = etree.tostring(root, encoding="utf-8")
        parsed = xmltodict.parse(sanitized_xml)
    except (etree.XMLSyntaxError, Exception) as exc:
        raise ValueError(f"Malformed ERP XML payload: {exc}") from exc

    po_node = parsed.get("PurchaseOrder") or parsed.get("MaterialOrder")
    if not isinstance(po_node, dict):
        raise ValueError("XML root element must be <PurchaseOrder> or <MaterialOrder>.")

    items_container = po_node.get("Items")
    if not isinstance(items_container, dict) or "Item" not in items_container:
        raise ValueError("XML payload must contain <Items><Item>...</Item></Items>.")

    raw_items = items_container["Item"]
    if isinstance(raw_items, dict):
        raw_items = [raw_items]
    elif not isinstance(raw_items, list):
        raise ValueError("Invalid <Items><Item> structure in XML payload.")

    normalized_items: list[dict[str, Any]] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            raise ValueError("Each <Item> element must contain <SKU> and <Quantity>.")
        normalized_items.append(
            {
                "sku": entry.get("SKU") or entry.get("sku"),
                "quantity": entry.get("Quantity") or entry.get("quantity"),
            }
        )

    normalized_dict: dict[str, Any] = {
        "order_reference": po_node.get("OrderReference") or po_node.get("order_reference"),
        "source_system": po_node.get("SourceSystem") or po_node.get("source_system") or "SAP-ECC-XML",
        "plant": po_node.get("Plant") or po_node.get("plant"),
        "cost_center": po_node.get("CostCenter") or po_node.get("cost_center"),
        "items": normalized_items,
    }

    order_request = OrderIntegrationRequest.model_validate(normalized_dict)
    return order_request, order_request.model_dump(mode="json")
