from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import UploadFile

from app.db.postgres_store import PostgresStore, utc_now_iso
from app.db.neo4j_store import Neo4jStore
from app.services.settings import Settings
from ml.ingestion.chunking import chunk_text
from ml.ingestion.document_processor import DocumentProcessor
from ml.ingestion.text_embedder import TextEmbedder
from ml.knowledge.tree_kg_builder import TreeKGBuilder


@dataclass
class IngestedDoc:
    doc_id: str
    filename: str
    title: str | None
    tags: list[str]
    content_type: str | None
    created_at: str


class DocumentsService:
    def __init__(self, settings: Settings, db: PostgresStore, vectors, kg: Neo4jStore):
        self.settings = settings
        self.db = db
        self.vectors = vectors  # retained for backward-compat; chunk retrieval now uses pgvector
        self.kg = kg
        self.processor = DocumentProcessor()
        self.embedder = TextEmbedder(model_name=settings.embed_model, matryoshka_dim=settings.embed_dim)
        self.kg_builder = TreeKGBuilder()

        self.data_dir = Path(settings.data_dir)
        self.upload_dir = self.data_dir / "uploads"

    async def ingest_upload(self, file: UploadFile, tags: list[str] | None = None) -> dict[str, Any]:
        tags = tags or []
        doc_id = uuid.uuid4().hex
        safe_name = Path(file.filename or f"{doc_id}.bin").name
        storage_path = self.upload_dir / f"{doc_id}__{safe_name}"

        # Persist bytes
        content = await file.read()
        storage_path.write_bytes(content)

        processed = self.processor.process_path(str(storage_path), content_type=file.content_type)
        created_at = utc_now_iso()

        await self.db.execute(
            """
            INSERT INTO documents (doc_id, filename, title, tags_json, content_type, storage_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                safe_name,
                processed.title,
                self.db.json_dumps(tags),
                processed.content_type,
                str(storage_path),
                created_at,
            ),
        )

        # Chunk + store chunks
        chunks = chunk_text(doc_id=doc_id, text=processed.text, chunk_size=self.settings.chunk_size, overlap=self.settings.chunk_overlap)
        if chunks:
            await self.db.execute_many(
                """
                INSERT INTO chunks (chunk_id, doc_id, section, start_char, end_char, text, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.chunk_id,
                        doc_id,
                        c.section,
                        c.start_char,
                        c.end_char,
                        c.text,
                        created_at,
                    )
                    for c in chunks
                ],
            )

            # Embed + store embeddings in Postgres (pgvector)
            vecs = self.embedder.embed([c.text for c in chunks])
            # Insert embeddings as vector literals like '[0.1,0.2,...]'
            def to_vec_literal(v):
                return "[" + ",".join(f"{float(x):.8f}" for x in v.tolist()) + "]"

            await self.db.execute_many(
                """
                INSERT INTO chunk_embeddings (chunk_id, doc_id, embedding)
                VALUES (?, ?, ?::vector)
                ON CONFLICT(chunk_id) DO UPDATE SET embedding=excluded.embedding, doc_id=excluded.doc_id
                """,
                [(c.chunk_id, doc_id, to_vec_literal(vecs[i])) for i, c in enumerate(chunks)],
            )

        # KG: document node + entity extraction/linking will be expanded in Tree-KG builder,
        await self.kg.upsert_document(doc_id=doc_id, title=processed.title or safe_name, tags=tags)
        try:
            artifact = self.kg_builder.build(processed.text)
            ops = self.kg_builder.to_neo4j_ops(doc_id=doc_id, artifact=artifact)
            # Upsert entities and connect mentions
            for e in ops["entities"]:
                await self.kg.upsert_entity(entity_id=e["entity_id"], name=e["name"], kind=e["kind"])
                await self.kg.link_entity_to_document(entity_id=e["entity_id"], doc_id=doc_id, weight=float(e["count"]))
            # Topics and edges
            for src, dst, rel, w in ops["edges"]:
                if rel == "IN_TOPIC" and str(dst).startswith("topic_"):
                    await self.kg.upsert_topic(topic_id=dst, name=dst.replace("topic_", "Topic "))
                    await self.kg.link_entity_to_topic(entity_id=src, topic_id=dst, weight=float(w))
                else:
                    await self.kg.link_entities(source_id=src, target_id=dst, rel_type=rel, weight=float(w))
        except Exception:
            # KG is best-effort; retrieval still works without it.
            pass

        return IngestedDoc(
            doc_id=doc_id,
            filename=safe_name,
            title=processed.title,
            tags=tags,
            content_type=processed.content_type,
            created_at=created_at,
        ).__dict__

    async def list_documents(self, limit: int, offset: int) -> list[dict[str, Any]]:
        rows = await self.db.fetch_all(
            """
            SELECT doc_id, filename, title, tags_json, content_type, created_at
            FROM documents
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        for r in rows:
            r["tags"] = self.db.json_loads(r.pop("tags_json"))
        return rows

    async def get_document(self, doc_id: str) -> dict[str, Any] | None:
        row = await self.db.fetch_one(
            """
            SELECT doc_id, filename, title, tags_json, content_type, storage_path, created_at
            FROM documents WHERE doc_id = ?
            """,
            (doc_id,),
        )
        if not row:
            return None
        row["tags"] = self.db.json_loads(row.pop("tags_json"))
        return row

    async def list_chunks(self, doc_id: str, limit: int, offset: int) -> list[dict[str, Any]]:
        return await self.db.fetch_all(
            """
            SELECT chunk_id, doc_id, section, start_char, end_char, text, created_at
            FROM chunks
            WHERE doc_id = ?
            ORDER BY chunk_id ASC
            LIMIT ? OFFSET ?
            """,
            (doc_id, limit, offset),
        )

    async def delete_document(self, doc_id: str) -> bool:
        doc = await self.get_document(doc_id)
        if not doc:
            return False

        # Remove embeddings for this document
        await self.db.execute("DELETE FROM chunk_embeddings WHERE doc_id = ?", (doc_id,))

        # Remove from DB (cascades chunks/messages where relevant)
        await self.db.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))

        # Remove file
        try:
            Path(doc["storage_path"]).unlink(missing_ok=True)
        except Exception:
            pass

        # Remove from KG
        await self.kg.delete_document(doc_id)
        return True

