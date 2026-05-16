from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AgentRun, Anomaly, Recommendation
from app.services.metrics import MetricService


def priority_score(impact: Decimal, confidence: Decimal, urgency: int, evidence_count: int) -> int:
    impact_score = min(45, int(impact / Decimal("1000")))
    confidence_score = int(confidence * 25)
    evidence_score = min(15, evidence_count * 3)
    return min(100, impact_score + confidence_score + urgency + evidence_score)


class ExecutiveOpsAgent:
    name = "executive_ops_agent"

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.metrics = MetricService(session)

    async def run(self, merchant_id: str) -> dict[str, Any]:
        run = AgentRun(merchant_id=merchant_id, agent_name=self.name)
        self.session.add(run)
        await self.session.flush()
        await self.session.execute(delete(Recommendation).where(Recommendation.merchant_id == merchant_id))
        await self.session.execute(delete(Anomaly).where(Anomaly.merchant_id == merchant_id))
        await self.session.flush()
        findings: list[dict[str, Any]] = []
        findings.extend(await self._refund_spike(merchant_id))
        findings.extend(await self._poor_roas(merchant_id))
        findings.extend(await self._support_surge(merchant_id))
        findings.extend(await self._falling_aov(merchant_id))
        findings.extend(await self._high_cac(merchant_id))
        findings.sort(key=lambda item: item["operational_priority_score"], reverse=True)
        recommendations = []
        for finding in findings:
            anomaly = Anomaly(
                merchant_id=merchant_id,
                anomaly_type=finding["anomaly_type"],
                title=finding["title"],
                severity=finding["severity"],
                operational_priority_score=finding["operational_priority_score"],
                confidence=finding["confidence"],
                signal_freshness=finding["signal_freshness"],
                why_this_matters=finding["why_this_matters"],
                evidence_graph=finding["evidence_graph"],
                citations=finding["citations"],
            )
            self.session.add(anomaly)
            await self.session.flush()
            recommendation = Recommendation(
                merchant_id=merchant_id,
                anomaly_id=anomaly.id,
                category=finding["category"],
                title=finding["title"],
                recommended_action=finding["recommended_action"],
                recommended_next_investigation=finding["recommended_next_investigation"],
                estimated_weekly_impact=finding["estimated_weekly_impact"],
                severity=finding["severity"],
                operational_priority_score=finding["operational_priority_score"],
                confidence=finding["confidence"],
                signal_freshness=finding["signal_freshness"],
                why_this_matters=finding["why_this_matters"],
                evidence_graph=finding["evidence_graph"] | {"anomaly_id": anomaly.id},
                citations=finding["citations"],
            )
            self.session.add(recommendation)
            await self.session.flush()
            recommendations.append(recommendation)
        snapshot = await self._snapshot(merchant_id)
        run.status = "completed"
        run.reasoning_summary = f"Evaluated five detectors and produced {len(recommendations)} prioritized recommendations."
        run.output_snapshot = snapshot
        run.completed_at = datetime.now(UTC)
        await self.session.commit()
        return snapshot

    async def latest_brief(self, merchant_id: str) -> dict[str, Any]:
        return await self._snapshot(merchant_id)

    async def _refund_spike(self, merchant_id: str) -> list[dict[str, Any]]:
        results = await self.metrics.refund_spike_by_sku(merchant_id)
        findings = []
        for result in results:
            confidence = Decimal("0.86")
            impact = result["estimated_weekly_impact"]
            citations = result["citations"]
            findings.append(
                self._finding(
                    category="risk",
                    anomaly_type="refund_spike",
                    title=f"Refund spike on {result['product_title'] or result['sku']}",
                    severity="critical",
                    confidence=confidence,
                    impact=impact,
                    urgency=15,
                    citations=citations,
                    freshness=result["freshness"],
                    why=f"Refunds rose from {result['prior_count']} to {result['current_count']} in the latest 7-day window, exposing roughly ₹{impact} in weekly leakage.",
                    action=f"Investigate {result['sku']} refund reasons and pause aggressive acquisition until sizing/quality complaints are understood.",
                    investigation=f"Read recent Zendesk tickets mentioning {result['sku']} and compare refund notes against product variant sizing.",
                    metric_query_run_id=result["metric_query_run_id"],
                )
            )
        return findings

    async def _poor_roas(self, merchant_id: str) -> list[dict[str, Any]]:
        results = await self.metrics.poor_roas_campaigns(merchant_id)
        findings = []
        for result in results:
            impact = result["estimated_weekly_impact"]
            findings.append(
                self._finding(
                    category="waste",
                    anomaly_type="poor_roas_campaign",
                    title=f"Campaign waste in {result['campaign_name']}",
                    severity="high",
                    confidence=Decimal("0.90"),
                    impact=impact,
                    urgency=14,
                    citations=result["citations"],
                    freshness=result["freshness"],
                    why=f"{result['campaign_name']} spent ₹{result['spend']} at {result['roas']}x ROAS, making it the clearest current spend leak.",
                    action=f"Pause or cap {result['campaign_name']} and reallocate budget only after creative/audience review.",
                    investigation="Inspect ad creative, audience type, and post-click SKU mix before turning spend back up.",
                    metric_query_run_id=result["metric_query_run_id"],
                )
            )
        return findings

    async def _support_surge(self, merchant_id: str) -> list[dict[str, Any]]:
        results = await self.metrics.support_ticket_surge(merchant_id)
        return [
            self._finding(
                category="risk",
                anomaly_type="support_ticket_surge",
                title=f"Support surge around {r['topic']}",
                severity="medium",
                confidence=Decimal("0.78"),
                impact=r["estimated_weekly_impact"],
                urgency=10,
                citations=r["citations"],
                freshness=r["freshness"],
                why=f"{r['current_count']} tickets appeared for {r['topic']} versus {r['prior_count']} in the prior window, suggesting an operational issue is reaching customers.",
                action=f"Review the {r['topic']} ticket cluster and publish an internal response macro.",
                investigation=f"Open the cited Zendesk tickets and group them by complaint wording for {r['topic']}.",
                metric_query_run_id=r["metric_query_run_id"],
            )
            for r in results
        ]

    async def _falling_aov(self, merchant_id: str) -> list[dict[str, Any]]:
        results = await self.metrics.falling_aov(merchant_id)
        return [
            self._finding(
                category="opportunity",
                anomaly_type="falling_aov",
                title="Average order value is falling",
                severity="medium",
                confidence=Decimal("0.74"),
                impact=r["estimated_weekly_impact"],
                urgency=8,
                citations=r["citations"],
                freshness=r["freshness"],
                why=f"AOV dropped from ₹{r['prior_aov']} to ₹{r['current_aov']}, which can quietly compress contribution margin.",
                action="Review bundle, discount, and landing-page mix for the latest order cohort.",
                investigation="Compare current order line items against the prior week to identify lost attach products.",
                metric_query_run_id=r["metric_query_run_id"],
            )
            for r in results
        ]

    async def _high_cac(self, merchant_id: str) -> list[dict[str, Any]]:
        results = await self.metrics.high_cac(merchant_id)
        return [
            self._finding(
                category="waste",
                anomaly_type="high_cac",
                title="Customer acquisition cost is elevated",
                severity="high",
                confidence=Decimal("0.80"),
                impact=r["estimated_weekly_impact"],
                urgency=12,
                citations=r["citations"],
                freshness=r["freshness"],
                why=f"Blended CAC is ₹{r['cac']} across ₹{r['spend']} of spend and {r['purchases']} purchases.",
                action="Shift spend away from high-CAC prospecting until campaign-level efficiency recovers.",
                investigation="Compare retargeting and prospecting campaigns to identify the best reallocation target.",
                metric_query_run_id=r["metric_query_run_id"],
            )
            for r in results
        ]

    def _finding(
        self,
        *,
        category: str,
        anomaly_type: str,
        title: str,
        severity: str,
        confidence: Decimal,
        impact: Decimal,
        urgency: int,
        citations: list[dict[str, Any]],
        freshness: str,
        why: str,
        action: str,
        investigation: str,
        metric_query_run_id: str,
    ) -> dict[str, Any]:
        score = priority_score(impact, confidence, urgency, sum(len(c["row_ids"]) for c in citations))
        evidence_graph = {
            "recommendation": title,
            "anomaly_type": anomaly_type,
            "metric_query_run_id": metric_query_run_id,
            "normalized_rows": [{"table": c["table"], "row_ids": c["row_ids"]} for c in citations],
            "raw_payload_ids": [raw_id for c in citations for raw_id in c.get("raw_payload_ids", [])],
        }
        return {
            "category": category,
            "anomaly_type": anomaly_type,
            "title": title,
            "severity": severity,
            "operational_priority_score": score,
            "confidence": confidence,
            "signal_freshness": freshness,
            "why_this_matters": why,
            "recommended_action": action,
            "recommended_next_investigation": investigation,
            "estimated_weekly_impact": impact,
            "citations": citations,
            "evidence_graph": evidence_graph,
        }

    async def _snapshot(self, merchant_id: str) -> dict[str, Any]:
        rows = list(
            (
                await self.session.scalars(
                    select(Recommendation)
                    .where(Recommendation.merchant_id == merchant_id)
                    .order_by(Recommendation.operational_priority_score.desc(), Recommendation.created_at.desc())
                    .limit(20)
                )
            ).all()
        )
        biggest_risk = next((r for r in rows if r.category == "risk"), None)
        biggest_waste = next((r for r in rows if r.category == "waste"), None)
        biggest_opportunity = next((r for r in rows if r.category == "opportunity"), None)
        return {
            "merchant_id": merchant_id,
            "biggest_risk": self._serialize(biggest_risk),
            "biggest_waste": self._serialize(biggest_waste),
            "biggest_opportunity": self._serialize(biggest_opportunity),
            "recommended_actions": [self._serialize(row) for row in rows[:5]],
            "estimated_weekly_savings": str(sum((r.estimated_weekly_impact for r in rows[:5]), Decimal("0"))),
        }

    def _serialize(self, row: Recommendation | None) -> dict[str, Any] | None:
        if not row:
            return None
        return {
            "id": row.id,
            "category": row.category,
            "title": row.title,
            "severity": row.severity,
            "operational_priority_score": row.operational_priority_score,
            "confidence": float(row.confidence),
            "signal_freshness": row.signal_freshness,
            "why_this_matters": row.why_this_matters,
            "recommended_action": row.recommended_action,
            "recommended_next_investigation": row.recommended_next_investigation,
            "estimated_weekly_impact": str(row.estimated_weekly_impact),
            "citations": row.citations,
            "evidence_graph": row.evidence_graph,
        }
