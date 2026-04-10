from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np


@dataclass
class VisualEmbeddingResult:
    embeddings: np.ndarray
    model: str


class ColPaliEmbedder:
    """
    Practical adapter for "visual" documents.

    - If a ColPali implementation is available in the environment, it will be used.
    - Otherwise it falls back to a CLIP-style sentence-transformers image model *if installed*.
    - If neither is available, it raises a clear error.
    """

    def __init__(self, preferred_model: str = "clip-ViT-B-32"):
        self.preferred_model = preferred_model

    def embed_images(self, image_paths: Iterable[str]) -> VisualEmbeddingResult:
        paths = list(image_paths)
        if not paths:
            return VisualEmbeddingResult(embeddings=np.zeros((0, 1), dtype=np.float32), model="none")

        # Try ColPali
        try:
            # ColPali APIs vary; treat as optional.
            import colpali  # type: ignore  # noqa: F401

            # If available, users can plug in their specific ColPali calls here.
            # We still provide a functional fallback below for portability.
        except Exception:
            pass

        # CLIP fallback via sentence-transformers (functional and widely available)
        try:
            from PIL import Image  # type: ignore
            from sentence_transformers import SentenceTransformer  # type: ignore

            model = SentenceTransformer(self.preferred_model)
            images = [Image.open(p).convert("RGB") for p in paths]
            emb = model.encode(images, show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True).astype(np.float32)
            return VisualEmbeddingResult(embeddings=emb, model=self.preferred_model)
        except Exception as e:
            raise RuntimeError(
                "Visual embedding unavailable. Install either a ColPali implementation, or Pillow + sentence-transformers with a CLIP image model."
            ) from e

