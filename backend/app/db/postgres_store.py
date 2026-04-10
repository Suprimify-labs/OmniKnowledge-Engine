from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import asyncpg


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PostgresStore:
    """
    Async Postgres store with a minimal interface mirroring SqliteStore:
    - connect/close/migrate
    - fetch_one/fetch_all/execute/execute_many
    """

    def __init__(self, database_url: str):
        self.database_url = database_url
        self._pool: asyncpg.Pool | None = None

    @staticmethod
    def _qmark_to_asyncpg(sql: str) -> str:
        """
        Translate SQLite-style '?' placeholders into asyncpg '$1..$n'.
        This lets the rest of the codebase keep simple portable SQL.
        """
        if "?" not in sql:
            return sql
        # If the query already uses $1-style placeholders, don't translate.
        if "$1" in sql:
            return sql
        parts = sql.split("?")
        out = [parts[0]]
        for i, p in enumerate(parts[1:], start=1):
            out.append(f"${i}")
            out.append(p)
        return "".join(out)

    @property
    def pool(self) -> asyncpg.Pool:
        if not self._pool:
            raise RuntimeError("PostgresStore not connected")
        return self._pool

    async def connect(self) -> None:
        if self._pool:
            return
        self._pool = await asyncpg.create_pool(self.database_url, min_size=1, max_size=10)

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
        self._pool = None

    async def migrate(self) -> None:
        stmts = [
            # pgvector extension (required for vector DB in Postgres).
            "CREATE EXTENSION IF NOT EXISTS vector;",
            """
            CREATE TABLE IF NOT EXISTS documents (
              doc_id TEXT PRIMARY KEY,
              filename TEXT NOT NULL,
              title TEXT,
              tags_json TEXT NOT NULL,
              content_type TEXT,
              storage_path TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS chunks (
              chunk_id TEXT PRIMARY KEY,
              doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
              section TEXT,
              start_char INTEGER,
              end_char INTEGER,
              text TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id);",
            """
            CREATE TABLE IF NOT EXISTS chunk_embeddings (
              chunk_id TEXT PRIMARY KEY REFERENCES chunks(chunk_id) ON DELETE CASCADE,
              doc_id TEXT NOT NULL,
              embedding vector NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_doc_id ON chunk_embeddings(doc_id);",
            """
            CREATE TABLE IF NOT EXISTS sessions (
              session_id TEXT PRIMARY KEY,
              created_at TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS messages (
              id BIGSERIAL PRIMARY KEY,
              session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
              role TEXT NOT NULL,
              content TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);",
            """
            CREATE TABLE IF NOT EXISTS guardrails_config (
              singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
              config_json TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS semantic_cache (
              cache_id TEXT PRIMARY KEY,
              query_text TEXT NOT NULL,
              embedding vector NOT NULL,
              answer TEXT NOT NULL,
              citations_json TEXT NOT NULL,
              route TEXT NOT NULL,
              created_at TEXT NOT NULL,
              hit_count INTEGER NOT NULL DEFAULT 0
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_semantic_cache_created_at ON semantic_cache(created_at);",
            """
            CREATE TABLE IF NOT EXISTS query_logs (
              id BIGSERIAL PRIMARY KEY,
              session_id TEXT,
              query_text TEXT NOT NULL,
              route TEXT NOT NULL,
              cache_hit INTEGER NOT NULL,
              created_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_query_logs_created_at ON query_logs(created_at);",
        ]

        async with self.pool.acquire() as conn:
            for s in stmts:
                try:
                    await conn.execute(s)
                except asyncpg.UndefinedObjectError:
                    # If pgvector isn't installed in the DB, creating the extension (or vector columns) will fail.
                    # In that case, you must install pgvector server-side (Compose uses a pgvector image).
                    raise

            # Best-effort ANN indexes (may fail on older pgvector versions; safe to skip).
            try:
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_hnsw ON chunk_embeddings USING hnsw (embedding vector_cosine_ops);"
                )
            except Exception:
                pass
            try:
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_semantic_cache_hnsw ON semantic_cache USING hnsw (embedding vector_cosine_ops);"
                )
            except Exception:
                pass

    async def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(self._qmark_to_asyncpg(sql), *params)
            return dict(row) if row else None

    async def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(self._qmark_to_asyncpg(sql), *params)
            return [dict(r) for r in rows]

    async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        async with self.pool.acquire() as conn:
            await conn.execute(self._qmark_to_asyncpg(sql), *params)

    async def execute_many(self, sql: str, param_seq: list[tuple[Any, ...]]) -> None:
        if not param_seq:
            return
        async with self.pool.acquire() as conn:
            await conn.executemany(self._qmark_to_asyncpg(sql), param_seq)

    @staticmethod
    def json_dumps(v: Any) -> str:
        return json.dumps(v, ensure_ascii=False)

    @staticmethod
    def json_loads(s: str) -> Any:
        return json.loads(s)

