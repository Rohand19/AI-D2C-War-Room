from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AdSpend, MetricQueryRun, Order, RawPayload, Refund, SupportTicket


def _freshness_from_dt(value: datetime | date | None) -> str:
    if not value:
        return "unknown"
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, datetime.min.time(), tzinfo=UTC)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    hours = max(0, int((datetime.now(UTC) - value).total_seconds() // 3600))
    if hours < 1:
        return "just now"
    if hours < 48:
        return f"{hours} hours ago"
    return f"{hours // 24} days ago"


class MetricService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def refund_spike_by_sku(self, merchant_id: str) -> list[dict[str, Any]]:
        refunds = list((await self.session.scalars(select(Refund).where(Refund.merchant_id == merchant_id))).all())
        orders = list((await self.session.scalars(select(Order).where(Order.merchant_id == merchant_id))).all())
        latest = max([r.occurred_at for r in refunds] + [o.occurred_at for o in orders], default=datetime.now(UTC))
        current_start = latest - timedelta(days=7)
        prior_start = latest - timedelta(days=14)
        by_sku: dict[str, dict[str, Any]] = defaultdict(lambda: {"current": [], "prior": [], "orders": []})
        for refund in refunds:
            sku = refund.product_sku or "unknown"
            if refund.occurred_at >= current_start:
                by_sku[sku]["current"].append(refund)
            elif refund.occurred_at >= prior_start:
                by_sku[sku]["prior"].append(refund)
        for order in orders:
            sku = order.product_sku or "unknown"
            if order.occurred_at >= current_start:
                by_sku[sku]["orders"].append(order)
        results = []
        for sku, bucket in by_sku.items():
            current_amount = sum((r.amount for r in bucket["current"]), Decimal("0"))
            prior_amount = sum((r.amount for r in bucket["prior"]), Decimal("0"))
            current_count = len(bucket["current"])
            prior_count = len(bucket["prior"])
            if current_count >= 2 and current_count > prior_count:
                row_ids = [r.id for r in bucket["current"]]
                raw_ids = [r.raw_payload_id for r in bucket["current"]]
                increase_pct = Decimal("100") if prior_count == 0 else Decimal(current_count - prior_count) / Decimal(prior_count) * 100
                results.append(
                    {
                        "query_key": "refund_spike_by_sku",
                        "sku": sku,
                        "product_title": bucket["current"][0].product_title,
                        "current_count": current_count,
                        "prior_count": prior_count,
                        "increase_pct": round(increase_pct, 2),
                        "current_amount": current_amount,
                        "estimated_weekly_impact": current_amount,
                        "freshness": _freshness_from_dt(max(r.occurred_at for r in bucket["current"])),
                        "citations": [{"source": "shopify", "table": "refunds", "row_ids": row_ids, "raw_payload_ids": raw_ids}],
                    }
                )
        return await self._record_runs(merchant_id, results)

    async def poor_roas_campaigns(self, merchant_id: str) -> list[dict[str, Any]]:
        rows = list((await self.session.scalars(select(AdSpend).where(AdSpend.merchant_id == merchant_id))).all())
        by_campaign: dict[str, list[AdSpend]] = defaultdict(list)
        for row in rows:
            by_campaign[row.campaign_name].append(row)
        results = []
        for campaign, bucket in by_campaign.items():
            spend = sum((r.spend for r in bucket), Decimal("0"))
            value = sum((r.purchase_value for r in bucket), Decimal("0"))
            purchases = sum(r.purchases for r in bucket)
            roas = value / spend if spend else Decimal("0")
            if spend >= Decimal("1000") and roas < Decimal("1.0"):
                results.append(
                    {
                        "query_key": "poor_roas_campaigns",
                        "campaign_name": campaign,
                        "spend": spend,
                        "purchase_value": value,
                        "purchases": purchases,
                        "roas": round(roas, 2),
                        "estimated_weekly_impact": spend,
                        "freshness": _freshness_from_dt(max(r.date for r in bucket)),
                        "citations": [{"source": "meta", "table": "ad_spend", "row_ids": [r.id for r in bucket], "raw_payload_ids": [r.raw_payload_id for r in bucket]}],
                    }
                )
        return await self._record_runs(merchant_id, results)

    async def support_ticket_surge(self, merchant_id: str) -> list[dict[str, Any]]:
        tickets = list((await self.session.scalars(select(SupportTicket).where(SupportTicket.merchant_id == merchant_id))).all())
        latest = max((t.created_at for t in tickets), default=datetime.now(UTC))
        current_start = latest - timedelta(days=7)
        prior_start = latest - timedelta(days=14)
        by_topic: dict[str, dict[str, list[SupportTicket]]] = defaultdict(lambda: {"current": [], "prior": []})
        for ticket in tickets:
            key = ticket.topic or ticket.product_sku or "general"
            if ticket.created_at >= current_start:
                by_topic[key]["current"].append(ticket)
            elif ticket.created_at >= prior_start:
                by_topic[key]["prior"].append(ticket)
        results = []
        for topic, bucket in by_topic.items():
            if len(bucket["current"]) >= 2 and len(bucket["current"]) > len(bucket["prior"]):
                results.append(
                    {
                        "query_key": "support_ticket_surge",
                        "topic": topic,
                        "current_count": len(bucket["current"]),
                        "prior_count": len(bucket["prior"]),
                        "freshness": _freshness_from_dt(max(t.created_at for t in bucket["current"])),
                        "estimated_weekly_impact": Decimal(len(bucket["current"]) * 500),
                        "citations": [{"source": "zendesk", "table": "support_tickets", "row_ids": [t.id for t in bucket["current"]], "raw_payload_ids": [t.raw_payload_id for t in bucket["current"]]}],
                    }
                )
        return await self._record_runs(merchant_id, results)

    async def falling_aov(self, merchant_id: str) -> list[dict[str, Any]]:
        orders = list((await self.session.scalars(select(Order).where(Order.merchant_id == merchant_id))).all())
        latest = max((o.occurred_at for o in orders), default=datetime.now(UTC))
        current = [o for o in orders if o.occurred_at >= latest - timedelta(days=7)]
        prior = [o for o in orders if latest - timedelta(days=14) <= o.occurred_at < latest - timedelta(days=7)]
        if len(current) < 3 or len(prior) < 2:
            return []
        current_aov = sum((o.net_revenue for o in current), Decimal("0")) / len(current)
        prior_aov = sum((o.net_revenue for o in prior), Decimal("0")) / len(prior)
        if current_aov >= prior_aov * Decimal("0.85"):
            return []
        delta = prior_aov - current_aov
        result = {
            "query_key": "falling_aov",
            "current_aov": round(current_aov, 2),
            "prior_aov": round(prior_aov, 2),
            "estimated_weekly_impact": delta * len(current),
            "freshness": _freshness_from_dt(max(o.occurred_at for o in current)),
            "citations": [{"source": "shopify", "table": "orders", "row_ids": [o.id for o in current + prior], "raw_payload_ids": [o.raw_payload_id for o in current + prior]}],
        }
        return await self._record_runs(merchant_id, [result])

    async def high_cac(self, merchant_id: str) -> list[dict[str, Any]]:
        rows = list((await self.session.scalars(select(AdSpend).where(AdSpend.merchant_id == merchant_id))).all())
        if not rows:
            return []
        total_spend = sum((r.spend for r in rows), Decimal("0"))
        total_purchases = sum(r.purchases for r in rows)
        cac = total_spend / total_purchases if total_purchases else total_spend
        if cac < Decimal("1200"):
            return []
        result = {
            "query_key": "high_cac",
            "cac": round(cac, 2),
            "spend": total_spend,
            "purchases": total_purchases,
            "estimated_weekly_impact": total_spend * Decimal("0.15"),
            "freshness": _freshness_from_dt(max(r.date for r in rows)),
            "citations": [{"source": "meta", "table": "ad_spend", "row_ids": [r.id for r in rows], "raw_payload_ids": [r.raw_payload_id for r in rows]}],
        }
        return await self._record_runs(merchant_id, [result])

    async def lookup_provenance(self, table: str, row_id: str) -> dict[str, Any] | None:
        model_by_table = {"raw_payloads": RawPayload, "orders": Order, "refunds": Refund, "ad_spend": AdSpend, "support_tickets": SupportTicket}
        model = model_by_table.get(table)
        if not model:
            return None
        row = await self.session.get(model, row_id)
        if not row:
            return None
        raw_payload = await self.session.get(RawPayload, getattr(row, "raw_payload_id", row.id))
        return {
            "table": table,
            "row_id": row_id,
            "source": getattr(row, "source", raw_payload.source if raw_payload else None),
            "source_record_id": getattr(row, "source_record_id", raw_payload.source_record_id if raw_payload else None),
            "provenance": getattr(row, "provenance", {}),
            "raw_payload": raw_payload.payload if raw_payload else None,
        }

    async def _record_runs(self, merchant_id: str, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for result in results:
            run = MetricQueryRun(
                merchant_id=merchant_id,
                tool_name="query_metric",
                query_key=result["query_key"],
                parameters={k: str(v) for k, v in result.items() if k not in {"citations"}},
                result={k: str(v) for k, v in result.items() if k not in {"citations"}},
                cited_rows=result["citations"],
            )
            self.session.add(run)
            await self.session.flush()
            result["metric_query_run_id"] = run.id
        return results
