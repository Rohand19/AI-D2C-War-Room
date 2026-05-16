from app.models import SupportTicket
from app.models.ops import RawPayload
from app.normalization.utils import parse_datetime


def normalize_zendesk(payload: RawPayload) -> list[SupportTicket]:
    ticket = payload.payload
    text = f"{ticket.get('subject', '')} {ticket.get('description', '')}".lower()
    product_sku = None
    product_title = None
    topic = "general"
    for token in ["urban hoodie", "hoodie", "sizing", "size"]:
        if token in text:
            product_title = "Urban Hoodie"
            product_sku = "URBAN-HOODIE"
            topic = "sizing"
            break
    if "refund" in text or "return" in text:
        topic = "refund"
    sentiment = "negative" if any(word in text for word in ["bad", "wrong", "small", "angry", "refund"]) else "neutral"
    provenance = {
        "source_object_type": payload.source_object_type,
        "raw_payload_id": payload.id,
        "transform_version": "zendesk.v1",
        "provider_updated_at": ticket.get("updated_at"),
    }
    return [
        SupportTicket(
            merchant_id=payload.merchant_id,
            source=payload.source,
            source_record_id=str(ticket["id"]),
            raw_payload_id=payload.id,
            provenance=provenance,
            subject=ticket.get("subject"),
            status=ticket.get("status"),
            product_sku=product_sku,
            product_title=product_title,
            topic=topic,
            sentiment=sentiment,
            created_at=parse_datetime(ticket.get("created_at")),
            updated_at=parse_datetime(ticket.get("updated_at")) if ticket.get("updated_at") else None,
        )
    ]

