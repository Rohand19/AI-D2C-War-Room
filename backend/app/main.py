from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import ExecutiveOpsAgent
from app.api import router
from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(title="AI D2C War Room", version="0.1.0")
app.include_router(router)
templates = Jinja2Templates(directory="backend/app/frontend")


@app.get("/", response_class=HTMLResponse)
async def home(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> HTMLResponse:
    brief = await ExecutiveOpsAgent(session).latest_brief(settings.default_merchant_id)
    return templates.TemplateResponse(
        request,
        "index.html",
        {"brief": brief, "merchant_id": settings.default_merchant_id},
    )
