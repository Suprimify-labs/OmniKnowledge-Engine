from __future__ import annotations

from ml.ingestion.chunking import chunk_text


def test_chunk_text_produces_stable_ids_and_offsets():
    text = "# Title\n\nPara one.\n\nPara two is a bit longer.\n\nPara three."
    chunks = chunk_text(doc_id="doc123", text=text, chunk_size=20, overlap=5)
    assert len(chunks) >= 2
    assert chunks[0].chunk_id == "doc123:0"
    assert chunks[1].chunk_id == "doc123:1"
    assert chunks[0].start_char >= 0
    assert chunks[0].end_char > chunks[0].start_char

