from __future__ import annotations

from functools import lru_cache
from typing import Iterable

import numpy as np
from sentence_transformers import SentenceTransformer


def _normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True) + 1e-12
    return (v / n).astype(np.float32)


@lru_cache(maxsize=2)
def _load_model(model_name: str) -> SentenceTransformer:
    return SentenceTransformer(model_name)


class TextEmbedder:
    def __init__(self, model_name: str, matryoshka_dim: int | None = None):
        self.model_name = model_name
        self.matryoshka_dim = matryoshka_dim

    def embed(self, texts: Iterable[str]) -> np.ndarray:
        texts_list = list(texts)
        if not texts_list:
            return np.zeros((0, 1), dtype=np.float32)

        model = _load_model(self.model_name)
        emb = model.encode(
            texts_list,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        ).astype(np.float32)

        if self.matryoshka_dim and 1 <= self.matryoshka_dim < emb.shape[1]:
            emb = emb[:, : self.matryoshka_dim]
            emb = _normalize(emb)
        return emb

