from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db.postgres_store import PostgresStore, utc_now_iso


class AnalyticsStore:
    def __init__(self, db: PostgresStore):
        self.db = db

    async def log_query(self, session_id: str | None, query_text: str, route: str, cache_hit: bool) -> None:
        await self.db.execute(
            """
            INSERT INTO query_logs (session_id, query_text, route, cache_hit, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, query_text, route, 1 if cache_hit else 0, utc_now_iso()),
        )

    async def summary(self, days: int = 30) -> dict[str, Any]:
        since = datetime.now(timezone.utc) - timedelta(days=int(days))
        since_iso = since.isoformat()

        total = await self.db.fetch_one(
            "SELECT count(*) AS c FROM query_logs WHERE created_at >= ?",
            (since_iso,),
        )
        by_route = await self.db.fetch_all(
            """
            SELECT route, count(*) AS c, sum(cache_hit) AS cache_hits
            FROM query_logs
            WHERE created_at >= ?
            GROUP BY route
            ORDER BY c DESC
            """,
            (since_iso,),
        )
        top_queries = await self.db.fetch_all(
            """
            SELECT query_text, count(*) AS c
            FROM query_logs
            WHERE created_at >= ?
            GROUP BY query_text
            ORDER BY c DESC
            LIMIT 25
            """,
            (since_iso,),
        )
        return {
            "since": since_iso,
            "total_queries": int(total["c"]) if total else 0,
            "by_route": by_route,
            "top_queries": top_queries,
        }

