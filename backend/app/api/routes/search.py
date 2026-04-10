from __future__ import annotations

import json
from typing import Any, AsyncIterator, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.services.pipeline import SearchPipeline

router = APIRouter()


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class SearchRequest(BaseModel):
    session_id: str | None = Field(default=None, description="Conversation/session id for episodic memory.")
    messages: list[ChatMessage] = Field(default_factory=list)
    stream: bool = Field(default=True)
    top_k: int = Field(default=6, ge=1, le=20)
    route_hint: Literal["auto", "kg", "hybrid", "cache"] = Field(default="auto")


class Citation(BaseModel):
    doc_id: str
    chunk_id: str
    title: str | None = None
    snippet: str
    score: float
    start_char: int | None = None
    end_char: int | None = None


class SearchResponse(BaseModel):
    session_id: str
    route: str
    answer: str
    citations: list[Citation]
    cache_hit: bool


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/search", response_model=SearchResponse)
async def search_endpoint(req: SearchRequest, request: Request):
    runtime = request.app.state.runtime
    pipeline = SearchPipeline(runtime=runtime)
    result = await pipeline.run(req.model_dump())
    return SearchResponse(**result)


@router.post("/search/stream")
async def search_stream_endpoint(req: SearchRequest, request: Request):
    runtime = request.app.state.runtime
    pipeline = SearchPipeline(runtime=runtime)

    async def gen() -> AsyncIterator[str]:
        yield _sse("meta", {"session_id": req.session_id})
        async for evt in pipeline.run_stream(req.model_dump()):
            yield _sse(evt["event"], evt["data"])
        yield _sse("done", {"ok": True})

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/search/sessions/{session_id}")
async def get_session(session_id: str, request: Request):
    runtime = request.app.state.runtime
    s = await runtime.memory.get_session(session_id)
    if not s:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return s

