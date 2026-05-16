from datetime import UTC, datetime, timedelta

from app.connectors.base import BaseConnector, RawRecord, SyncContext
from app.core.config import Settings


class ZendeskConnector(BaseConnector):
    source = "zendesk"

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings

    async def authenticate(self) -> None:
        self.require(
            "Zendesk",
            {
                "ZENDESK_SUBDOMAIN": self.settings.zendesk_subdomain,
                "ZENDESK_EMAIL": self.settings.zendesk_email,
                "ZENDESK_API_TOKEN": self.settings.zendesk_api_token,
            },
        )

    async def fetch_data(self, context: SyncContext) -> list[RawRecord]:
        assert self.settings.zendesk_subdomain
        assert self.settings.zendesk_email
        assert self.settings.zendesk_api_token
        start_time = int((context.since or datetime.now(UTC) - timedelta(days=30)).timestamp())
        url = (
            f"https://{self.settings.zendesk_subdomain}.zendesk.com/api/v2/"
            "incremental/tickets/cursor.json"
        )
        records: list[RawRecord] = []
        params = {"start_time": start_time, "include": "users"}
        auth = (f"{self.settings.zendesk_email}/token", self.settings.zendesk_api_token)
        next_url: str | None = url
        while next_url:
            data = await self.request_json("GET", next_url, params=params, auth=auth)
            for ticket in data.get("tickets", []):
                records.append(
                    RawRecord(
                        source=self.source,
                        source_object_type="ticket",
                        source_record_id=str(ticket["id"]),
                        payload=ticket,
                    )
                )
            if data.get("end_of_stream") or not data.get("after_url"):
                next_url = None
            else:
                next_url = data["after_url"]
                params = {}
        return records

