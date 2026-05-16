from pathlib import Path

from app.connectors.base import BaseConnector
from app.connectors.meta import MetaAdsConnector
from app.connectors.replay import ReplayConnector
from app.connectors.shopify import ShopifyConnector
from app.connectors.zendesk import ZendeskConnector
from app.core.config import Settings


def build_connector(source: str, settings: Settings, mode: str = "live") -> BaseConnector:
    if mode == "replay":
        return ReplayConnector(source=source, replay_dir=Path("replay_data"))
    if source == "shopify":
        return ShopifyConnector(settings)
    if source == "meta":
        return MetaAdsConnector(settings)
    if source == "zendesk":
        return ZendeskConnector(settings)
    raise ValueError(f"Unsupported source: {source}")

