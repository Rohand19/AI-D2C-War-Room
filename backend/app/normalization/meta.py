from app.models import AdSpend, Campaign
from app.models.ops import RawPayload
from app.normalization.utils import first_action_value, money, parse_date


def normalize_meta(payload: RawPayload) -> list[Campaign | AdSpend]:
    item = payload.payload
    purchases = first_action_value(item.get("actions"), "purchase")
    purchase_value = first_action_value(item.get("action_values"), "purchase")
    spend = money(item.get("spend"))
    roas_value = money((item.get("purchase_roas") or [{}])[0].get("value"))
    if not roas_value and spend:
        roas_value = purchase_value / spend
    cac = spend / purchases if purchases else spend
    audience_type = "retargeting" if "retarget" in item.get("campaign_name", "").lower() else "prospecting"
    provenance = {
        "source_object_type": payload.source_object_type,
        "raw_payload_id": payload.id,
        "transform_version": "meta.v1",
        "date_start": item.get("date_start"),
        "date_stop": item.get("date_stop"),
    }
    return [
        Campaign(
            merchant_id=payload.merchant_id,
            source=payload.source,
            source_record_id=item["campaign_id"],
            raw_payload_id=payload.id,
            provenance=provenance,
            campaign_name=item.get("campaign_name", "Unnamed campaign"),
            channel="meta",
            objective=item.get("objective"),
        ),
        AdSpend(
            merchant_id=payload.merchant_id,
            source=payload.source,
            source_record_id=payload.source_record_id,
            raw_payload_id=payload.id,
            provenance=provenance,
            campaign_source_record_id=item["campaign_id"],
            campaign_name=item.get("campaign_name", "Unnamed campaign"),
            date=parse_date(item.get("date_start")),
            spend=spend,
            impressions=int(item.get("impressions") or 0),
            clicks=int(item.get("clicks") or 0),
            purchases=int(purchases),
            purchase_value=purchase_value,
            roas=roas_value,
            cac=cac,
            audience_type=audience_type,
            currency="INR",
        ),
    ]

