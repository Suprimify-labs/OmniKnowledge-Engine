from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, documents, knowledge_graph, search
from app.services.runtime import Runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    runtime = Runtime.from_env()
    await runtime.start()
    app.state.runtime = runtime
    try:
        yield
    finally:
        await runtime.stop()


app = FastAPI(
    title="Enterprise Search & Knowledge Management (RAG)",
    version="0.1.0",
    lifespan=lifespan,
)

cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in cors_origins if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search.router, tags=["search"])
app.include_router(documents.router, prefix="/documents", tags=["documents"])
app.include_router(knowledge_graph.router, prefix="/knowledge-graph", tags=["knowledge-graph"])
app.include_router(admin.router, prefix="/admin", tags=["admin"])


@app.get("/healthz")
async def healthz():
    return {"ok": True}

