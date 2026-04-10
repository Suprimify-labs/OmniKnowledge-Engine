from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.services.analytics import AnalyticsStore
from app.services.cache import SemanticCache
from app.services.documents_service import DocumentsService
from app.services.guardrails import GuardrailsService
from app.services.memory import MemoryStore
from app.services.settings import Settings
from app.db.neo4j_store import Neo4jStore
from app.db.postgres_store import PostgresStore
from app.db.vector_store import VectorStore


@dataclass
class Runtime:
    settings: Settings
    db: PostgresStore
    vectors: VectorStore
    kg: Neo4jStore
    documents: DocumentsService
    cache: SemanticCache
    guardrails: GuardrailsService
    memory: MemoryStore
    analytics: AnalyticsStore

    @classmethod
    def from_env(cls) -> "Runtime":
        settings = Settings.from_env()
        data_dir = Path(settings.data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "uploads").mkdir(parents=True, exist_ok=True)
        (data_dir / "indexes").mkdir(parents=True, exist_ok=True)

        database_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/enterprise_search")
        db = PostgresStore(database_url=database_url)
        vectors = VectorStore(index_dir=str(data_dir / "indexes"))
        kg = Neo4jStore.from_env()

        memory = MemoryStore(db)
        analytics = AnalyticsStore(db)
        guardrails = GuardrailsService(db)
        cache = SemanticCache(db=db, vectors=vectors, namespace="semantic_cache")
        documents = DocumentsService(
            settings=settings,
            db=db,
            vectors=vectors,
            kg=kg,
        )
        return cls(
            settings=settings,
            db=db,
            vectors=vectors,
            kg=kg,
            documents=documents,
            cache=cache,
            guardrails=guardrails,
            memory=memory,
            analytics=analytics,
        )

    async def start(self) -> None:
        await self.db.connect()
        await self.db.migrate()
        await self.vectors.load()
        await self.kg.connect()
        await self.guardrails.ensure_defaults()

    async def stop(self) -> None:
        await self.kg.close()
        await self.db.close()
        await self.vectors.save()

