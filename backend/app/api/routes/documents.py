from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

router = APIRouter()


class DocumentOut(BaseModel):
    doc_id: str
    filename: str
    title: str | None = None
    tags: list[str] = Field(default_factory=list)
    content_type: str | None = None
    created_at: str


@router.post("/upload")
async def upload_documents(
    request: Request,
    files: Annotated[list[UploadFile], File(..., description="One or more documents")],
    tags: Annotated[str | None, Form(description="JSON array of tags, e.g. [\"hr\",\"policy\"]")] = None,
):
    runtime = request.app.state.runtime
    parsed_tags: list[str] = []
    if tags:
        try:
            parsed = json.loads(tags)
            if isinstance(parsed, list):
                parsed_tags = [str(t) for t in parsed]
        except Exception:
            return JSONResponse({"error": "invalid_tags_json"}, status_code=400)

    ingested = []
    for f in files:
        doc = await runtime.documents.ingest_upload(file=f, tags=parsed_tags)
        ingested.append(doc)
    return {"ingested": ingested}


@router.get("", response_model=list[DocumentOut])
async def list_documents(request: Request, limit: int = 200, offset: int = 0):
    runtime = request.app.state.runtime
    rows = await runtime.documents.list_documents(limit=limit, offset=offset)
    return [DocumentOut(**r) for r in rows]


@router.get("/{doc_id}")
async def get_document(doc_id: str, request: Request):
    runtime = request.app.state.runtime
    doc = await runtime.documents.get_document(doc_id)
    if not doc:
        return JSONResponse({"error": "not_found"}, status_code=404)
    chunks = await runtime.documents.list_chunks(doc_id, limit=5000, offset=0)
    return {"document": doc, "chunks": chunks}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, request: Request):
    runtime = request.app.state.runtime
    ok = await runtime.documents.delete_document(doc_id)
    if not ok:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return {"deleted": True, "doc_id": doc_id}

