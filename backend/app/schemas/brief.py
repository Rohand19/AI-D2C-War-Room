from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class Citation(BaseModel):
    source: str
    table: str
    row_ids: list[str]
    raw_payload_ids: list[str] = Field(default_factory=list)


class WarRoomSignal(BaseModel):
    id: str
    category: str
    title: str
    severity: str
    operational_priority_score: int
    confidence: float
    signal_freshness: str
    why_this_matters: str
    recommended_action: str
    recommended_next_investigation: str
    estimated_weekly_impact: Decimal
    citations: list[Citation]
    evidence_graph: dict[str, Any]


class DailyBrief(BaseModel):
    merchant_id: str
    biggest_risk: WarRoomSignal | None = None
    biggest_waste: WarRoomSignal | None = None
    biggest_opportunity: WarRoomSignal | None = None
    recommended_actions: list[WarRoomSignal]
    estimated_weekly_savings: Decimal


class AskWarRoomRequest(BaseModel):
    merchant_id: str
    question: str


class AskWarRoomResponse(BaseModel):
    answer: str
    citations: list[Citation]

