from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.db.postgres_store import PostgresStore
from ml.ingestion.text_embedder import TextEmbedder


_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")


def _tokens(s: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(s or "")}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / max(1, union)


@dataclass
class RetrievedChunk:
    doc_id: str
    chunk_id: str
    title: str | None
    text: str
    snippet: str
    start_char: int | None
    end_char: int | None
    score: float
    tags: list[str]


class HybridRetriever:
    def __init__(self, db: PostgresStore, vectors, embed_model: str, matryoshka_dim: int | None = None):
        self.db = db
        self.vectors = vectors  # retained for backward-compat; pgvector drives primary retrieval
        self.embedder = TextEmbedder(model_name=embed_model, matryoshka_dim=matryoshka_dim)

    async def retrieve(self, query: str, top_k: int = 6, fetch_k: int = 24) -> list[RetrievedChunk]:
        qv = self.embedder.embed([query])[0]

        def to_vec_literal(v):
            return "[" + ",".join(f"{float(x):.8f}" for x in v.tolist()) + "]"

        # Vector search in Postgres using pgvector cosine distance (<=>).
        rows = await self.db.fetch_all(
            """
            SELECT c.chunk_id, c.doc_id, c.section, c.start_char, c.end_char, c.text,
                   d.title AS title, d.tags_json AS tags_json,
                   (1.0 - (ce.embedding <=> ?::vector)) AS vscore
            FROM chunk_embeddings ce
            JOIN chunks c ON c.chunk_id = ce.chunk_id
            JOIN documents d ON d.doc_id = c.doc_id
            ORDER BY ce.embedding <=> ?::vector
            LIMIT ?
            """,
            (to_vec_literal(qv), to_vec_literal(qv), max(fetch_k, top_k)),
        )

        if not rows:
            return []

        q_toks = _tokens(query)
        rescored: list[RetrievedChunk] = []
        for r in rows:
            txt = r["text"]
            kw = _jaccard(q_toks, _tokens(txt[:4000]))
            vscore = float(r.get("vscore") or 0.0)
            score = float(0.80 * vscore + 0.20 * kw)
            tags = self.db.json_loads(r["tags_json"]) if r.get("tags_json") else []
            snippet = txt[:500] + ("…" if len(txt) > 500 else "")
            rescored.append(
                RetrievedChunk(
                    doc_id=r["doc_id"],
                    chunk_id=r["chunk_id"],
                    title=r.get("title"),
                    text=txt,
                    snippet=snippet,
                    start_char=r.get("start_char"),
                    end_char=r.get("end_char"),
                    score=score,
                    tags=tags,
                )
            )

        rescored.sort(key=lambda x: x.score, reverse=True)
        return rescored[:top_k]

