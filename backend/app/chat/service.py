import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import ExecutiveOpsAgent
from app.chat.gemini import GeminiVertexClient, compact_tool_context
from app.core.config import Settings
from app.core.errors import CitationValidationError
from app.services.citations import CitationEnforcer
from app.services.metrics import MetricService


class AskWarRoomService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.metrics = MetricService(session)
        self.enforcer = CitationEnforcer()

    async def ask(self, merchant_id: str, question: str) -> dict:
        tool_results = await self._run_tools(merchant_id, question)
        brief = await ExecutiveOpsAgent(self.session).latest_brief(merchant_id)
        tool_results.append({"tool": "get_latest_brief", "result": brief})
        prompt = [
            {
                "role": "system",
                "content": (
                    "You are Ask War Room, an operational analyst for a D2C founder. "
                    "Answer only using the provided tool results. Every numerical claim must appear "
                    "verbatim in the tool context and must include citations. Return JSON with keys "
                    "answer and citations."
                ),
            },
            {
                "role": "user",
                "content": f"Question: {question}\n\nTool context:\n{compact_tool_context(tool_results)}",
            },
        ]
        raw = await GeminiVertexClient(self.settings).complete_json(prompt)
        parsed = json.loads(raw)
        answer = parsed.get("answer", "")
        try:
            self.enforcer.validate_structured_claims(answer, tool_results)
        except CitationValidationError:
            raise
        citations = parsed.get("citations") or self._fallback_citations(tool_results)
        return {"answer": answer, "citations": citations}

    async def _run_tools(self, merchant_id: str, question: str) -> list[dict]:
        lower = question.lower()
        results = []
        if "refund" in lower or "risk" in lower:
            results.append({"tool": "query_metric", "metric": "refund_spike_by_sku", "result": await self.metrics.refund_spike_by_sku(merchant_id)})
        if "roas" in lower or "campaign" in lower or "spend" in lower or "waste" in lower:
            results.append({"tool": "query_metric", "metric": "poor_roas_campaigns", "result": await self.metrics.poor_roas_campaigns(merchant_id)})
        if "ticket" in lower or "support" in lower or "complaint" in lower:
            results.append({"tool": "query_metric", "metric": "support_ticket_surge", "result": await self.metrics.support_ticket_surge(merchant_id)})
        if "aov" in lower or "order value" in lower:
            results.append({"tool": "query_metric", "metric": "falling_aov", "result": await self.metrics.falling_aov(merchant_id)})
        if "cac" in lower or "acquisition" in lower:
            results.append({"tool": "query_metric", "metric": "high_cac", "result": await self.metrics.high_cac(merchant_id)})
        if not results:
            results.extend(
                [
                    {"tool": "query_metric", "metric": "refund_spike_by_sku", "result": await self.metrics.refund_spike_by_sku(merchant_id)},
                    {"tool": "query_metric", "metric": "poor_roas_campaigns", "result": await self.metrics.poor_roas_campaigns(merchant_id)},
                    {"tool": "query_metric", "metric": "support_ticket_surge", "result": await self.metrics.support_ticket_surge(merchant_id)},
                ]
            )
        return results

    def _fallback_citations(self, tool_results: list[dict]) -> list[dict]:
        citations = []
        for tool_result in tool_results:
            result = tool_result.get("result")
            if isinstance(result, list):
                for item in result:
                    citations.extend(item.get("citations", []))
            elif isinstance(result, dict):
                for signal in result.get("recommended_actions", []):
                    citations.extend(signal.get("citations", []))
        return citations

