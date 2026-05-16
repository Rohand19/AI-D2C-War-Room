from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors import build_connector
from app.connectors.base import RawRecord, SyncContext
from app.core.config import Settings
from app.models import Merchant, RawPayload, SyncRun
from app.normalization import normalize_payload


class IngestionService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def ensure_merchant(self, merchant_id: str) -> None:
        existing = await self.session.get(Merchant, merchant_id)
        if not existing:
            self.session.add(Merchant(id=merchant_id, name=merchant_id))
            await self.session.flush()

    async def sync_source(self, source: str, merchant_id: str, mode: str = "live") -> dict[str, Any]:
        await self.ensure_merchant(merchant_id)
        sync_run = SyncRun(merchant_id=merchant_id, source=source, mode=mode)
        self.session.add(sync_run)
        await self.session.flush()
        connector = build_connector(source, self.settings, mode=mode)
        try:
            records = await connector.incremental_sync(SyncContext(merchant_id=merchant_id, source=source, mode=mode))
            raw_payloads = await self.persist_raw_records(records, sync_run)
            normalized_count = await self.normalize_and_upsert(raw_payloads)
            sync_run.status = "completed"
            sync_run.completed_at = datetime.now(UTC)
            await self.session.commit()
            return {
                "sync_run_id": sync_run.id,
                "source": source,
                "mode": mode,
                "raw_records": len(raw_payloads),
                "normalized_records": normalized_count,
            }
        except Exception as exc:
            sync_run.status = "failed"
            sync_run.error_summary = str(exc)
            sync_run.completed_at = datetime.now(UTC)
            await self.session.commit()
            raise
        finally:
            await connector.close()

    async def sync_all(self, merchant_id: str, mode: str = "live") -> list[dict[str, Any]]:
        results = []
        for source in ["shopify", "meta", "zendesk"]:
            results.append(await self.sync_source(source, merchant_id, mode))
        return results

    async def persist_raw_records(self, records: Iterable[RawRecord], sync_run: SyncRun) -> list[RawPayload]:
        payloads: list[RawPayload] = []
        for record in records:
            existing = await self.session.scalar(
                select(RawPayload).where(
                    RawPayload.merchant_id == sync_run.merchant_id,
                    RawPayload.source == record.source,
                    RawPayload.source_object_type == record.source_object_type,
                    RawPayload.source_record_id == record.source_record_id,
                )
            )
            if existing:
                existing.payload = record.payload
                existing.sync_run_id = sync_run.id
                existing.fetched_at = datetime.now(UTC)
                payloads.append(existing)
            else:
                payload = RawPayload(
                    merchant_id=sync_run.merchant_id,
                    sync_run_id=sync_run.id,
                    source=record.source,
                    source_object_type=record.source_object_type,
                    source_record_id=record.source_record_id,
                    payload=record.payload,
                )
                self.session.add(payload)
                payloads.append(payload)
        await self.session.flush()
        return payloads

    async def normalize_and_upsert(self, raw_payloads: Iterable[RawPayload]) -> int:
        count = 0
        for payload in raw_payloads:
            for row in normalize_payload(payload):
                await self.upsert_normalized(row)
                count += 1
        await self.session.flush()
        return count

    async def upsert_normalized(self, row: Any) -> None:
        model = type(row)
        existing = await self.session.scalar(
            select(model).where(
                model.merchant_id == row.merchant_id,
                model.source == row.source,
                model.source_record_id == row.source_record_id,
            )
        )
        if existing:
            for key, value in row.__dict__.items():
                if not key.startswith("_") and key != "id":
                    setattr(existing, key, value)
        else:
            self.session.add(row)

