import json
from pathlib import Path

from app.connectors.base import BaseConnector, RawRecord, SyncContext


class ReplayConnector(BaseConnector):
    def __init__(self, source: str, replay_dir: Path) -> None:
        super().__init__()
        self.source = source
        self.replay_dir = replay_dir

    async def authenticate(self) -> None:
        if not self.replay_dir.exists():
            raise FileNotFoundError(f"Replay dataset directory not found: {self.replay_dir}")

    async def fetch_data(self, context: SyncContext) -> list[RawRecord]:
        path = self.replay_dir / f"{self.source}.json"
        if not path.exists():
            raise FileNotFoundError(f"Replay dataset not found for {self.source}: {path}")
        data = json.loads(path.read_text())
        records: list[RawRecord] = []
        for item in data["records"]:
            records.append(
                RawRecord(
                    source=self.source,
                    source_object_type=item["source_object_type"],
                    source_record_id=str(item["source_record_id"]),
                    payload=item["payload"],
                )
            )
        return records

