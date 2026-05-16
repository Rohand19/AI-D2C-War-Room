from typing import Any

from app.models import Customer, Order, Product, Refund
from app.models.ops import RawPayload
from app.normalization.utils import parse_datetime, shop_money


def normalize_shopify(payload: RawPayload) -> list[Any]:
    order = payload.payload
    provenance = {
        "source_object_type": payload.source_object_type,
        "raw_payload_id": payload.id,
        "transform_version": "shopify.v1",
        "provider_updated_at": order.get("updatedAt"),
    }
    normalized: list[Any] = []
    customer = order.get("customer") or {}
    if customer.get("id") or order.get("email"):
        normalized.append(
            Customer(
                merchant_id=payload.merchant_id,
                source=payload.source,
                source_record_id=customer.get("id") or f"email:{order.get('email')}",
                raw_payload_id=payload.id,
                provenance=provenance,
                email=customer.get("email") or order.get("email"),
                name=customer.get("displayName"),
                first_seen_at=parse_datetime(customer.get("createdAt")),
            )
        )
    gross, currency = shop_money(order.get("currentTotalPriceSet"))
    net, _ = shop_money(order.get("netPaymentSet"))
    line_edges = order.get("lineItems", {}).get("edges", []) or [{"node": {}}]
    for edge in line_edges:
        line = edge.get("node", {})
        sku = line.get("sku")
        title = line.get("title")
        if sku or title:
            normalized.append(
                Product(
                    merchant_id=payload.merchant_id,
                    source=payload.source,
                    source_record_id=line.get("id") or f"{order['id']}:{sku or title}",
                    raw_payload_id=payload.id,
                    provenance=provenance,
                    sku=sku,
                    title=title or "Unknown product",
                )
            )
        normalized.append(
            Order(
                merchant_id=payload.merchant_id,
                source=payload.source,
                source_record_id=f"{order['id']}:{line.get('id', 'order')}",
                raw_payload_id=payload.id,
                provenance=provenance,
                order_number=order.get("name"),
                customer_email=order.get("email"),
                product_sku=sku,
                product_title=title,
                occurred_at=parse_datetime(order.get("createdAt")),
                gross_revenue=gross,
                net_revenue=net,
                currency=currency,
            )
        )
    for refund in order.get("refunds", []) or []:
        amount, refund_currency = shop_money(refund.get("totalRefundedSet"))
        refund_lines = refund.get("refundLineItems", {}).get("edges", []) or [{"node": {}}]
        for edge in refund_lines:
            node = edge.get("node", {})
            line_item = node.get("lineItem") or {}
            normalized.append(
                Refund(
                    merchant_id=payload.merchant_id,
                    source=payload.source,
                    source_record_id=f"{refund['id']}:{line_item.get('id', 'refund')}",
                    raw_payload_id=payload.id,
                    provenance=provenance,
                    order_source_record_id=order["id"],
                    product_sku=line_item.get("sku"),
                    product_title=line_item.get("title"),
                    occurred_at=parse_datetime(refund.get("createdAt")),
                    amount=amount,
                    reason=refund.get("note"),
                    currency=refund_currency,
                )
            )
    return normalized

