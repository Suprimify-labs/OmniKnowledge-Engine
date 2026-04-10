from __future__ import annotations

import re
from typing import Any

from app.db.postgres_store import PostgresStore, utc_now_iso


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]?)?\d{3,4}[-.\s]?\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


class GuardrailsService:
    def __init__(self, db: PostgresStore):
        self.db = db

    async def ensure_defaults(self) -> None:
        existing = await self.db.fetch_one("SELECT config_json FROM guardrails_config WHERE singleton_id = 1")
        if existing:
            return
        default = {
            "blocked_terms": ["password", "ssn", "credit card"],
            "redact_pii": True,
            "allowed_tags": None,
            "max_answer_chars": 8000,
        }
        await self.set_config(default)

    async def get_config(self) -> dict[str, Any]:
        row = await self.db.fetch_one("SELECT config_json, updated_at FROM guardrails_config WHERE singleton_id = 1")
        if not row:
            await self.ensure_defaults()
            row = await self.db.fetch_one("SELECT config_json, updated_at FROM guardrails_config WHERE singleton_id = 1")
        cfg = self.db.json_loads(row["config_json"])
        cfg["_updated_at"] = row["updated_at"]
        return cfg

    async def set_config(self, cfg: dict[str, Any]) -> None:
        cfg = dict(cfg)
        cfg.setdefault("blocked_terms", [])
        cfg.setdefault("redact_pii", True)
        cfg.setdefault("allowed_tags", None)
        cfg.setdefault("max_answer_chars", 8000)

        await self.db.execute(
            """
            INSERT INTO guardrails_config (singleton_id, config_json, updated_at)
            VALUES (1, ?, ?)
            ON CONFLICT(singleton_id) DO UPDATE SET config_json=excluded.config_json, updated_at=excluded.updated_at
            """,
            (self.db.json_dumps(cfg), utc_now_iso()),
        )

    def filter_citations(self, cfg: dict[str, Any], citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        allowed_tags = cfg.get("allowed_tags")
        if not allowed_tags:
            return citations
        allowed = {str(t).lower() for t in allowed_tags}
        out = []
        for c in citations:
            tags = {str(t).lower() for t in (c.get("tags") or [])}
            if tags & allowed:
                out.append(c)
        return out

    def enforce_output(self, cfg: dict[str, Any], answer: str) -> str:
        answer = answer or ""
        blocked_terms = [str(t).lower() for t in cfg.get("blocked_terms", []) if str(t).strip()]
        lower = answer.lower()
        if any(t in lower for t in blocked_terms):
            return "I can’t help with that request due to policy restrictions."

        if cfg.get("redact_pii", True):
            answer = _EMAIL_RE.sub("[REDACTED_EMAIL]", answer)
            answer = _PHONE_RE.sub("[REDACTED_PHONE]", answer)
            answer = _SSN_RE.sub("[REDACTED_SSN]", answer)

        max_chars = int(cfg.get("max_answer_chars", 8000))
        if len(answer) > max_chars:
            answer = answer[: max_chars - 1].rstrip() + "…"
        return answer

