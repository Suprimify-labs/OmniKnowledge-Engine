from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.db.postgres_store import PostgresStore, utc_now_iso
from ml.ingestion.text_embedder import TextEmbedder


@dataclass
class CacheHit:
    cache_id: str
    score: float
    answer: str
    citations: list[dict[str, Any]]
    route: str


class SemanticCache:
    def __init__(self, db: PostgresStore, vectors=None, namespace: str = "semantic_cache"):
        self.db = db
        self.vectors = vectors  # retained but unused; cache is now in Postgres via pgvector
        self.namespace = namespace
        self._embedder: TextEmbedder | None = None
        self._dim: int | None = None

    def _get_embedder(self, model_name: str, matryoshka_dim: int | None) -> TextEmbedder:
        if not self._embedder:
            self._embedder = TextEmbedder(model_name=model_name, matryoshka_dim=matryoshka_dim)
        return self._embedder

    def _ensure_dim(self, v: np.ndarray) -> int:
        d = int(v.shape[-1])
        if self._dim is None:
            self._dim = d
        return d

    async def lookup(
        self,
        query: str,
        model_name: str,
        matryoshka_dim: int | None,
        threshold: float = 0.92,
    ) -> CacheHit | None:
        embedder = self._get_embedder(model_name, matryoshka_dim)
        qv = embedder.embed([query])[0]
        self._ensure_dim(qv)
        vec = "[" + ",".join(f"{float(x):.8f}" for x in qv.tolist()) + "]"

        row = await self.db.fetch_one(
            """
            SELECT cache_id, answer, citations_json, route,
                   (1.0 - (embedding <=> ?::vector)) AS score
            FROM semantic_cache
            ORDER BY embedding <=> ?::vector
            LIMIT 1
            """,
            (vec, vec),
        )
        if not row:
            return None
        if float(row.get("score") or 0.0) < threshold:
            return None

        await self.db.execute(
            "UPDATE semantic_cache SET hit_count = hit_count + 1 WHERE cache_id = ?",
            (row["cache_id"],),
        )

        return CacheHit(
            cache_id=row["cache_id"],
            score=float(row.get("score") or 0.0),
            answer=row["answer"],
            citations=self.db.json_loads(row["citations_json"]),
            route=row["route"],
        )

    async def put(
        self,
        query: str,
        answer: str,
        citations: list[dict[str, Any]],
        route: str,
        model_name: str,
        matryoshka_dim: int | None,
    ) -> str:
        embedder = self._get_embedder(model_name, matryoshka_dim)
        qv = embedder.embed([query])[0]
        self._ensure_dim(qv)
        cache_id = uuid.uuid4().hex

        vec = "[" + ",".join(f"{float(x):.8f}" for x in qv.tolist()) + "]"
        await self.db.execute(
            """
            INSERT INTO semantic_cache (cache_id, query_text, embedding, answer, citations_json, route, created_at)
            VALUES (?, ?, ?::vector, ?, ?, ?, ?)
            """,
            (
                cache_id,
                query,
                vec,
                answer,
                self.db.json_dumps(citations),
                route,
                utc_now_iso(),
            ),
        )
        return cache_id

