from __future__ import annotations

import uuid
from typing import Any

from app.db.postgres_store import utc_now_iso


class MemoryStore:
    def __init__(self, db):
        self.db = db

    async def ensure_session(self, session_id: str | None) -> str:
        if session_id:
            exists = await self.db.fetch_one("SELECT session_id FROM sessions WHERE session_id = $1", (session_id,))
            if exists:
                return session_id
        new_id = session_id or uuid.uuid4().hex
        await self.db.execute(
            "INSERT INTO sessions (session_id, created_at) VALUES ($1, $2) ON CONFLICT(session_id) DO NOTHING",
            (new_id, utc_now_iso()),
        )
        return new_id

    async def add_message(self, session_id: str, role: str, content: str) -> None:
        await self.db.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES ($1, $2, $3, $4)",
            (session_id, role, content, utc_now_iso()),
        )

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        s = await self.db.fetch_one("SELECT session_id, created_at FROM sessions WHERE session_id = $1", (session_id,))
        if not s:
            return None
        msgs = await self.db.fetch_all(
            """
            SELECT role, content, created_at
            FROM messages WHERE session_id = $1
            ORDER BY id ASC
            """,
            (session_id,),
        )
        return {"session": s, "messages": msgs}

    async def get_recent_context(self, session_id: str, max_messages: int = 12) -> list[dict[str, str]]:
        rows = await self.db.fetch_all(
            """
            SELECT role, content
            FROM messages
            WHERE session_id = $1
            ORDER BY id DESC
            LIMIT $2
            """,
            (session_id, max_messages),
        )
        rows.reverse()
        return [{"role": r["role"], "content": r["content"]} for r in rows]

