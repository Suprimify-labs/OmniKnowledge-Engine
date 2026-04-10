from __future__ import annotations

import numpy as np

from app.db.vector_store import VectorStore


def test_vector_store_add_and_search(tmp_path):
    vs = VectorStore(index_dir=str(tmp_path))
    ids = ["a", "b", "c"]
    vecs = np.asarray(
        [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float32,
    )
    metas = [{"i": i} for i in range(3)]
    vs.add("chunks", ids, vecs, metas)

    q = np.asarray([1.0, 0.0, 0.0], dtype=np.float32)
    hits = vs.search("chunks", q, k=2)
    assert hits
    assert hits[0]._id == "a"

