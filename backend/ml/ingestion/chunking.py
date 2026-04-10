from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Chunk:
    chunk_id: str
    section: str | None
    start_char: int
    end_char: int
    text: str


_heading_re = re.compile(r"^\s{0,3}(#{1,6})\s+(.*)$")


def chunk_text(doc_id: str, text: str, chunk_size: int = 1200, overlap: int = 200) -> list[Chunk]:
    """
    Paragraph-aware chunking with optional markdown section tracking.
    Produces chunks with stable ids: {doc_id}:{i}.
    """
    text = text.strip()
    if not text:
        return []

    # Split into "blocks" while tracking absolute char offsets.
    blocks: list[tuple[str, int, int, str | None]] = []
    section: str | None = None
    cursor = 0
    for part in re.split(r"(\n{2,})", text):
        if part.startswith("\n"):
            cursor += len(part)
            continue
        start = cursor
        end = cursor + len(part)
        cursor = end

        m = _heading_re.match(part.splitlines()[0] if part else "")
        if m:
            section = m.group(2).strip()[:200] or section
        blocks.append((part.strip(), start, end, section))

    # Build chunks by concatenating blocks until chunk_size exceeded.
    chunks: list[Chunk] = []
    cur_text = ""
    cur_start = None
    cur_end = None
    cur_section = None

    def flush():
        nonlocal cur_text, cur_start, cur_end, cur_section
        if cur_start is None or cur_end is None:
            return
        idx = len(chunks)
        chunk_id = f"{doc_id}:{idx}"
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                section=cur_section,
                start_char=cur_start,
                end_char=cur_end,
                text=cur_text.strip(),
            )
        )
        cur_text = ""
        cur_start = None
        cur_end = None
        cur_section = None

    for blk, start, end, sec in blocks:
        if not blk:
            continue
        if cur_start is None:
            cur_start = start
            cur_end = end
            cur_section = sec
            cur_text = blk
            continue

        candidate = (cur_text + "\n\n" + blk).strip()
        if len(candidate) <= chunk_size:
            cur_text = candidate
            cur_end = end
            cur_section = cur_section or sec
            continue

        flush()
        cur_start = start
        cur_end = end
        cur_section = sec
        cur_text = blk

    flush()

    # Add overlap by extending each chunk backwards with preceding tail.
    if overlap > 0 and len(chunks) > 1:
        for i in range(1, len(chunks)):
            prev = chunks[i - 1]
            cur = chunks[i]
            tail = prev.text[-overlap:]
            if tail and tail not in cur.text:
                cur.text = (tail + "\n" + cur.text).strip()
                cur.start_char = max(0, cur.start_char - len(tail))
    return chunks

