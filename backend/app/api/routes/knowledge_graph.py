from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/stats")
async def kg_stats(request: Request):
    runtime = request.app.state.runtime
    return await runtime.kg.stats()


@router.get("/subgraph")
async def kg_subgraph(request: Request, limit_nodes: int = 250, limit_edges: int = 500):
    runtime = request.app.state.runtime
    return await runtime.kg.subgraph(limit_nodes=limit_nodes, limit_edges=limit_edges)


@router.get("/entities/search")
async def search_entities(request: Request, q: str, limit: int = 20):
    runtime = request.app.state.runtime
    return {"query": q, "results": await runtime.kg.search_entities(q=q, limit=limit)}


@router.get("/neighbors/{entity_id}")
async def entity_neighbors(request: Request, entity_id: str, limit: int = 50):
    runtime = request.app.state.runtime
    return await runtime.kg.neighbors(entity_id=entity_id, limit=limit)


@router.get("/path")
async def entity_path(request: Request, source: str, target: str, max_hops: int = 4):
    runtime = request.app.state.runtime
    return await runtime.kg.path_between(source=source, target=target, max_hops=max_hops)

