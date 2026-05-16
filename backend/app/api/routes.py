from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import ExecutiveOpsAgent
from app.chat import AskWarRoomService
from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.errors import CitationValidationError, MissingCredentialError
from app.models import Recommendation
from app.schemas.brief import AskWarRoomRequest
from app.services.ingestion import IngestionService
from app.services.metrics import MetricService

router = APIRouter(prefix="/api")


def merchant_param(settings: Settings, merchant_id: str | None = None) -> str:
    return merchant_id or settings.default_merchant_id


@router.post("/sync/{source}")
async def sync_source(
    source: str,
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        return await IngestionService(session, settings).sync_source(source, merchant_param(settings, merchant_id), "live")
    except MissingCredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sync/all")
async def sync_all(
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    try:
        return await IngestionService(session, settings).sync_all(merchant_param(settings, merchant_id), "live")
    except MissingCredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/replay/load")
async def replay_load(
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    return await IngestionService(session, settings).sync_all(merchant_param(settings, merchant_id), "replay")


@router.post("/replay/run")
async def replay_run(
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    merchant = merchant_param(settings, merchant_id)
    await IngestionService(session, settings).sync_all(merchant, "replay")
    return await ExecutiveOpsAgent(session).run(merchant)


@router.post("/agents/executive-ops/run")
async def run_agent(
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    return await ExecutiveOpsAgent(session).run(merchant_param(settings, merchant_id))


@router.get("/brief/latest")
async def latest_brief(
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    return await ExecutiveOpsAgent(session).latest_brief(merchant_param(settings, merchant_id))


@router.post("/ask-war-room")
async def ask_war_room(
    request: AskWarRoomRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        return await AskWarRoomService(session, settings).ask(request.merchant_id, request.question)
    except (MissingCredentialError, CitationValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/recommendations")
async def recommendations(
    merchant_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    merchant = merchant_param(settings, merchant_id)
    rows = (
        await session.scalars(
            select(Recommendation)
            .where(Recommendation.merchant_id == merchant)
            .order_by(Recommendation.operational_priority_score.desc(), Recommendation.created_at.desc())
        )
    ).all()
    return [
        {
            "id": row.id,
            "category": row.category,
            "title": row.title,
            "priority": row.operational_priority_score,
            "confidence": float(row.confidence),
            "freshness": row.signal_freshness,
            "estimated_weekly_impact": str(row.estimated_weekly_impact),
        }
        for row in rows
    ]


@router.get("/evidence/{recommendation_id}")
async def evidence(recommendation_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    row = await session.get(Recommendation, recommendation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    return {"recommendation_id": recommendation_id, "evidence_graph": row.evidence_graph, "citations": row.citations}


@router.get("/provenance/{table}/{row_id}")
async def provenance(table: str, row_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    result = await MetricService(session).lookup_provenance(table, row_id)
    if not result:
        raise HTTPException(status_code=404, detail="Provenance not found")
    return result

