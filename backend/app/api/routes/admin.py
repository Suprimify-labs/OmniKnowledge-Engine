from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

router = APIRouter()


class GuardrailsConfigIn(BaseModel):
    blocked_terms: list[str] = Field(default_factory=list)
    redact_pii: bool = True
    allowed_tags: list[str] | None = None
    max_answer_chars: int = 8000


@router.get("/guardrails")
async def get_guardrails(request: Request):
    runtime = request.app.state.runtime
    return await runtime.guardrails.get_config()


@router.put("/guardrails")
async def set_guardrails(cfg: GuardrailsConfigIn, request: Request):
    runtime = request.app.state.runtime
    await runtime.guardrails.set_config(cfg.model_dump())
    return await runtime.guardrails.get_config()


@router.get("/analytics/summary")
async def analytics_summary(request: Request, days: int = 30):
    runtime = request.app.state.runtime
    return await runtime.analytics.summary(days=days)

