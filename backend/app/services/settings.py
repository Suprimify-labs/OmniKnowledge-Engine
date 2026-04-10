from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    data_dir: str
    embed_model: str
    embed_dim: int | None
    chunk_size: int
    chunk_overlap: int

    llm_provider: str
    openai_api_key: str | None
    openai_model: str
    gemini_api_key: str | None
    gemini_model: str | None
    anthropic_api_key: str | None
    claude_model: str | None
    local_llm_base_url: str | None
    local_llm_model: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        embed_dim = os.getenv("EMBED_DIM")
        return cls(
            data_dir=os.getenv("DATA_DIR", "./data"),
            embed_model=os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
            embed_dim=int(embed_dim) if embed_dim else None,
            chunk_size=int(os.getenv("CHUNK_SIZE", "1200")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "200")),
            llm_provider=os.getenv("LLM_PROVIDER", "openai"),
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            gemini_api_key=os.getenv("GEMINI_API_KEY"),
            gemini_model=os.getenv("GEMINI_MODEL"),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            claude_model=os.getenv("CLAUDE_MODEL"),
            local_llm_base_url=os.getenv("LOCAL_LLM_BASE_URL"),
            local_llm_model=os.getenv("LOCAL_LLM_MODEL"),
        )

