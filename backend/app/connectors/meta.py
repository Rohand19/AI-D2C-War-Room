from datetime import UTC, datetime, timedelta

from app.connectors.base import BaseConnector, RawRecord, SyncContext
from app.core.config import Settings


class MetaAdsConnector(BaseConnector):
    source = "meta"

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings

    async def authenticate(self) -> None:
        self.require(
            "Meta Ads",
            {
                "META_ACCESS_TOKEN": self.settings.meta_access_token,
                "META_AD_ACCOUNT_ID": self.settings.meta_ad_account_id,
            },
        )

    async def fetch_data(self, context: SyncContext) -> list[RawRecord]:
        assert self.settings.meta_access_token
        assert self.settings.meta_ad_account_id
        since = (context.since or datetime.now(UTC) - timedelta(days=30)).date().isoformat()
        until = (context.until or datetime.now(UTC)).date().isoformat()
        url = (
            f"https://graph.facebook.com/{self.settings.meta_api_version}/"
            f"{self.settings.meta_ad_account_id}/insights"
        )
        params = {
            "access_token": self.settings.meta_access_token,
            "level": "campaign",
            "time_increment": "1",
            "time_range": f'{{"since":"{since}","until":"{until}"}}',
            "fields": ",".join(
                [
                    "campaign_id",
                    "campaign_name",
                    "date_start",
                    "date_stop",
                    "spend",
                    "impressions",
                    "clicks",
                    "actions",
                    "action_values",
                    "purchase_roas",
                ]
            ),
            "limit": "100",
        }
        records: list[RawRecord] = []
        next_url: str | None = url
        next_params = params
        while next_url:
            data = await self.request_json("GET", next_url, params=next_params)
            for item in data.get("data", []):
                record_id = f"{item.get('campaign_id')}:{item.get('date_start')}"
                records.append(
                    RawRecord(
                        source=self.source,
                        source_object_type="ad_insight",
                        source_record_id=record_id,
                        payload=item,
                    )
                )
            next_url = data.get("paging", {}).get("next")
            next_params = {}
        return records

