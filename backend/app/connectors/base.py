from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.errors import MissingCredentialError

ConnectorMode = Literal["live", "replay"]


@dataclass(frozen=True)
class SyncContext:
    merchant_id: str
    source: str
    mode: ConnectorMode = "live"
    cursor: str | None = None
    since: datetime | None = None
    until: datetime | None = None


@dataclass(frozen=True)
class RawRecord:
    source: str
    source_object_type: str
    source_record_id: str
    payload: dict[str, Any]


class BaseConnector(ABC):
    source: str

    def __init__(self, timeout_seconds: float = 30.0) -> None:
        self.client = httpx.AsyncClient(timeout=timeout_seconds)

    async def close(self) -> None:
        await self.client.aclose()

    @abstractmethod
    async def authenticate(self) -> None:
        pass

    @abstractmethod
    async def fetch_data(self, context: SyncContext) -> list[RawRecord]:
        pass

    async def incremental_sync(self, context: SyncContext) -> list[RawRecord]:
        await self.authenticate()
        return await self.fetch_data(context)

    def require(self, provider: str, values: dict[str, str | None]) -> None:
        missing = [key for key, value in values.items() if not value]
        if missing:
            raise MissingCredentialError(provider, missing)

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError)),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    async def request_json(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        response = await self.client.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()

