import json
from pathlib import Path

from app.models import RawPayload
from app.normalization import normalize_payload


def test_replay_shopify_payload_normalizes_with_provenance() -> None:
    data = json.loads(Path("replay_data/shopify.json").read_text())
    first = data["records"][0]
    raw = RawPayload(
        id="raw-1",
        merchant_id="demo-merchant",
        sync_run_id="sync-1",
        source="shopify",
        source_object_type=first["source_object_type"],
        source_record_id=first["source_record_id"],
        payload=first["payload"],
    )
    rows = normalize_payload(raw)
    assert rows
    assert all(row.merchant_id == "demo-merchant" for row in rows)
    assert all(row.raw_payload_id == "raw-1" for row in rows)
    assert all(row.provenance["transform_version"].startswith("shopify") for row in rows)


def test_replay_meta_payload_normalizes_to_campaign_and_spend() -> None:
    data = json.loads(Path("replay_data/meta.json").read_text())
    first = data["records"][0]
    raw = RawPayload(
        id="raw-2",
        merchant_id="demo-merchant",
        sync_run_id="sync-1",
        source="meta",
        source_object_type=first["source_object_type"],
        source_record_id=first["source_record_id"],
        payload=first["payload"],
    )
    rows = normalize_payload(raw)
    table_names = {row.__tablename__ for row in rows}
    assert {"campaigns", "ad_spend"} == table_names

