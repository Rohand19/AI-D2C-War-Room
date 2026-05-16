from datetime import UTC, datetime, timedelta
from typing import Any

from app.connectors.base import BaseConnector, RawRecord, SyncContext
from app.core.config import Settings


class ShopifyConnector(BaseConnector):
    source = "shopify"

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings

    async def authenticate(self) -> None:
        self.require(
            "Shopify",
            {
                "SHOPIFY_SHOP_DOMAIN": self.settings.shopify_shop_domain,
                "SHOPIFY_ADMIN_TOKEN": self.settings.shopify_admin_token,
            },
        )

    async def fetch_data(self, context: SyncContext) -> list[RawRecord]:
        assert self.settings.shopify_shop_domain
        assert self.settings.shopify_admin_token
        since = context.since or datetime.now(UTC) - timedelta(days=30)
        cursor_clause = f', after: "{context.cursor}"' if context.cursor else ""
        query_filter = f"updated_at:>={since.isoformat()}"
        query = """
        query Orders($query: String!) {
          orders(first: 50, query: $query%s, sortKey: UPDATED_AT) {
            pageInfo { hasNextPage endCursor }
            edges {
              node {
                id name createdAt updatedAt email
                currentTotalPriceSet { shopMoney { amount currencyCode } }
                netPaymentSet { shopMoney { amount currencyCode } }
                customer { id displayName email createdAt }
                lineItems(first: 25) {
                  edges { node { id title sku quantity originalUnitPriceSet { shopMoney { amount currencyCode } } } }
                }
                refunds {
                  id createdAt note
                  totalRefundedSet { shopMoney { amount currencyCode } }
                  refundLineItems(first: 25) {
                    edges { node { lineItem { id title sku } quantity subtotalSet { shopMoney { amount currencyCode } } } }
                  }
                }
              }
            }
          }
        }
        """ % cursor_clause
        url = (
            f"https://{self.settings.shopify_shop_domain}/admin/api/"
            f"{self.settings.shopify_api_version}/graphql.json"
        )
        data = await self.request_json(
            "POST",
            url,
            headers={
                "X-Shopify-Access-Token": self.settings.shopify_admin_token,
                "Content-Type": "application/json",
            },
            json={"query": query, "variables": {"query": query_filter}},
        )
        records: list[RawRecord] = []
        for edge in data.get("data", {}).get("orders", {}).get("edges", []):
            order: dict[str, Any] = edge["node"]
            records.append(
                RawRecord(
                    source=self.source,
                    source_object_type="order",
                    source_record_id=order["id"],
                    payload=order,
                )
            )
        return records

