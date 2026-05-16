from typing import Any

from app.models.ops import RawPayload
from app.normalization.meta import normalize_meta
from app.normalization.shopify import normalize_shopify
from app.normalization.zendesk import normalize_zendesk


def normalize_payload(payload: RawPayload) -> list[Any]:
    if payload.source == "shopify":
        return normalize_shopify(payload)
    if payload.source == "meta":
        return normalize_meta(payload)
    if payload.source == "zendesk":
        return normalize_zendesk(payload)
    raise ValueError(f"Unsupported source for normalization: {payload.source}")

