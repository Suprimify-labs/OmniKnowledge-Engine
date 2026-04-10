from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

try:
    import faiss  # type: ignore

    _HAS_FAISS = True
except Exception:
    faiss = None
    _HAS_FAISS = False

try:
    import hnswlib  # type: ignore

    _HAS_HNSWLIB = True
except Exception:
    hnswlib = None
    _HAS_HNSWLIB = False


def _as_f32(x: np.ndarray) -> np.ndarray:
    if x.dtype != np.float32:
        return x.astype(np.float32)
    return x


def _normalize(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True) + 1e-12
    return (x / n).astype(np.float32)


@dataclass
class SearchHit:
    _id: str
    score: float
    metadata: dict[str, Any]


class _NamespaceIndex:
    def __init__(self, name: str, index_dir: Path):
        self.name = name
        self.index_dir = index_dir
        self.dim: int | None = None
        self.ids: list[str] = []
        self.metadatas: list[dict[str, Any]] = []
        self._id_to_pos: dict[str, int] = {}

        self._faiss_index = None
        self._hnsw_index = None
        self._vectors: np.ndarray | None = None  # used for brute force and persistence

    @property
    def meta_path(self) -> Path:
        return self.index_dir / f"{self.name}.meta.json"

    @property
    def vec_path(self) -> Path:
        return self.index_dir / f"{self.name}.vectors.npy"

    @property
    def faiss_path(self) -> Path:
        return self.index_dir / f"{self.name}.faiss"

    @property
    def hnsw_path(self) -> Path:
        return self.index_dir / f"{self.name}.hnsw"

    def _ensure_dim(self, vectors: np.ndarray) -> None:
        if self.dim is None:
            self.dim = int(vectors.shape[1])
        elif int(vectors.shape[1]) != self.dim:
            raise ValueError(f"vector dim mismatch: expected {self.dim}, got {vectors.shape[1]}")

    def add(self, ids: list[str], vectors: np.ndarray, metadatas: list[dict[str, Any]]) -> None:
        vectors = _as_f32(vectors)
        vectors = _normalize(vectors)
        self._ensure_dim(vectors)

        new_vecs = []
        new_metas = []
        new_ids = []
        for _id, vec, meta in zip(ids, vectors, metadatas, strict=True):
            if _id in self._id_to_pos:
                continue
            self._id_to_pos[_id] = len(self.ids)
            self.ids.append(_id)
            self.metadatas.append(meta)
            new_ids.append(_id)
            new_vecs.append(vec)
            new_metas.append(meta)

        if not new_ids:
            return

        add_vecs = np.vstack(new_vecs).astype(np.float32)
        if self._vectors is None:
            self._vectors = add_vecs
        else:
            self._vectors = np.vstack([self._vectors, add_vecs]).astype(np.float32)

        # Build/extend indexes
        if _HAS_FAISS:
            if self._faiss_index is None:
                self._faiss_index = faiss.IndexFlatIP(self.dim)
                self._faiss_index.add(self._vectors)
            else:
                self._faiss_index.add(add_vecs)
        elif _HAS_HNSWLIB:
            if self._hnsw_index is None:
                self._hnsw_index = hnswlib.Index(space="cosine", dim=self.dim)
                self._hnsw_index.init_index(max_elements=max(10000, len(self.ids) * 2), ef_construction=200, M=16)
                self._hnsw_index.set_ef(64)
                self._hnsw_index.add_items(self._vectors, np.arange(len(self.ids)))
            else:
                # ensure capacity
                max_el = self._hnsw_index.get_max_elements()
                if len(self.ids) + 1 > max_el:
                    self._hnsw_index.resize_index(max_el * 2)
                self._hnsw_index.add_items(add_vecs, np.arange(len(self.ids) - len(add_vecs), len(self.ids)))

    def search(self, q: np.ndarray, k: int) -> list[SearchHit]:
        if self._vectors is None or len(self.ids) == 0:
            return []
        q = _as_f32(q.reshape(1, -1))
        q = _normalize(q)
        if self.dim is None:
            return []
        if q.shape[1] != self.dim:
            raise ValueError(f"query dim mismatch: expected {self.dim}, got {q.shape[1]}")

        if _HAS_FAISS and self._faiss_index is not None:
            scores, idxs = self._faiss_index.search(q, k)
            idxs = idxs[0].tolist()
            scores = scores[0].tolist()
        elif _HAS_HNSWLIB and self._hnsw_index is not None:
            idxs, distances = self._hnsw_index.knn_query(q, k=k)
            idxs = idxs[0].tolist()
            # hnswlib cosine distance: 0 is identical, so convert to similarity
            scores = [float(1.0 - d) for d in distances[0].tolist()]
        else:
            # brute force cosine sim since vectors are normalized
            sims = (self._vectors @ q.T).reshape(-1)
            top = np.argsort(-sims)[:k]
            idxs = top.tolist()
            scores = [float(sims[i]) for i in idxs]

        hits: list[SearchHit] = []
        for i, s in zip(idxs, scores, strict=True):
            if i < 0 or i >= len(self.ids):
                continue
            hits.append(SearchHit(_id=self.ids[i], score=float(s), metadata=self.metadatas[i]))
        return hits

    def delete_where(self, predicate) -> int:
        # Simple tombstone rebuild (keeps correctness; ok for demo-scale).
        if self._vectors is None:
            return 0
        keep_ids: list[str] = []
        keep_meta: list[dict[str, Any]] = []
        keep_vecs: list[np.ndarray] = []
        deleted = 0
        for _id, meta, vec in zip(self.ids, self.metadatas, self._vectors, strict=True):
            if predicate(_id, meta):
                deleted += 1
                continue
            keep_ids.append(_id)
            keep_meta.append(meta)
            keep_vecs.append(vec)

        if deleted == 0:
            return 0

        self.ids = keep_ids
        self.metadatas = keep_meta
        self._id_to_pos = {_id: i for i, _id in enumerate(self.ids)}
        self._vectors = np.vstack(keep_vecs).astype(np.float32) if keep_vecs else None
        self._faiss_index = None
        self._hnsw_index = None
        if self._vectors is not None and len(self.ids) > 0 and self.dim is not None:
            if _HAS_FAISS:
                self._faiss_index = faiss.IndexFlatIP(self.dim)
                self._faiss_index.add(self._vectors)
            elif _HAS_HNSWLIB:
                self._hnsw_index = hnswlib.Index(space="cosine", dim=self.dim)
                self._hnsw_index.init_index(max_elements=max(10000, len(self.ids) * 2), ef_construction=200, M=16)
                self._hnsw_index.set_ef(64)
                self._hnsw_index.add_items(self._vectors, np.arange(len(self.ids)))
        return deleted

    def save(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        meta = {"name": self.name, "dim": self.dim, "ids": self.ids, "metadatas": self.metadatas}
        self.meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        if self._vectors is not None:
            np.save(self.vec_path, self._vectors)
        if _HAS_FAISS and self._faiss_index is not None:
            faiss.write_index(self._faiss_index, str(self.faiss_path))
        if _HAS_HNSWLIB and self._hnsw_index is not None:
            self._hnsw_index.save_index(str(self.hnsw_path))

    def load(self) -> None:
        if not self.meta_path.exists():
            return
        meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        self.dim = meta.get("dim")
        self.ids = list(meta.get("ids", []))
        self.metadatas = list(meta.get("metadatas", []))
        self._id_to_pos = {_id: i for i, _id in enumerate(self.ids)}
        if self.vec_path.exists():
            self._vectors = np.load(self.vec_path).astype(np.float32)
        if self._vectors is not None and self.dim is None:
            self.dim = int(self._vectors.shape[1])
        # Rebuild index from vectors for portability across environments.
        self._faiss_index = None
        self._hnsw_index = None
        if self._vectors is not None and len(self.ids) > 0 and self.dim is not None:
            if _HAS_FAISS:
                self._faiss_index = faiss.IndexFlatIP(self.dim)
                self._faiss_index.add(self._vectors)
            elif _HAS_HNSWLIB:
                self._hnsw_index = hnswlib.Index(space="cosine", dim=self.dim)
                self._hnsw_index.init_index(max_elements=max(10000, len(self.ids) * 2), ef_construction=200, M=16)
                self._hnsw_index.set_ef(64)
                self._hnsw_index.add_items(self._vectors, np.arange(len(self.ids)))


class VectorStore:
    def __init__(self, index_dir: str):
        self.index_dir = Path(index_dir)
        self._namespaces: dict[str, _NamespaceIndex] = {}

    def _ns(self, name: str) -> _NamespaceIndex:
        if name not in self._namespaces:
            self._namespaces[name] = _NamespaceIndex(name=name, index_dir=self.index_dir)
        return self._namespaces[name]

    async def load(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        for p in self.index_dir.glob("*.meta.json"):
            name = p.name.replace(".meta.json", "")
            self._ns(name).load()

    async def save(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        for ns in self._namespaces.values():
            ns.save()

    def add(self, namespace: str, ids: list[str], vectors: np.ndarray, metadatas: list[dict[str, Any]]) -> None:
        self._ns(namespace).add(ids=ids, vectors=vectors, metadatas=metadatas)

    def search(self, namespace: str, query_vector: np.ndarray, k: int) -> list[SearchHit]:
        return self._ns(namespace).search(q=query_vector, k=k)

    def delete_namespace_where(self, namespace: str, predicate) -> int:
        return self._ns(namespace).delete_where(predicate)

