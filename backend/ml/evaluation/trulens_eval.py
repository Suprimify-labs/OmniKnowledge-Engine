from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx


@dataclass
class RunConfig:
    api_base: str = "http://localhost:8000"
    out_dir: str = "./eval_runs"
    max_examples: int = 20


async def _call_search(client: httpx.AsyncClient, api_base: str, query: str) -> dict[str, Any]:
    r = await client.post(f"{api_base}/search", json={"messages": [{"role": "user", "content": query}], "stream": False})
    r.raise_for_status()
    return r.json()


async def run_traces(queries: list[str], cfg: RunConfig) -> Path:
    out = Path(cfg.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "traces.jsonl"

    async with httpx.AsyncClient(timeout=60) as client, path.open("w", encoding="utf-8") as f:
        for q in queries[: cfg.max_examples]:
            resp = await _call_search(client, cfg.api_base, q)
            f.write(json.dumps({"query": q, "response": resp}, ensure_ascii=False) + "\n")
    return path


async def try_trulens(queries: list[str], cfg: RunConfig) -> dict[str, Any]:
    """
    If TruLens is installed, record the same traces into Tru's DB; otherwise just writes JSONL.
    """
    traces_path = await run_traces(queries, cfg)

    try:
        from trulens_eval import Tru  # type: ignore
    except Exception:
        return {"recorded": False, "traces": str(traces_path), "note": "trulens_eval not available; wrote JSONL traces instead"}

    tru = Tru()
    # Lightweight: store traces as custom records (still useful for later feedback scoring).
    records = []
    for line in Path(traces_path).read_text(encoding="utf-8").splitlines():
        records.append(json.loads(line))
    # Persist into TruLens DB using built-in add_record if present.
    if hasattr(tru, "add_record"):
        for r in records:
            tru.add_record(r)  # type: ignore[attr-defined]
        return {"recorded": True, "traces": str(traces_path), "note": "stored raw traces into TruLens DB via add_record"}

    return {"recorded": False, "traces": str(traces_path), "note": "TruLens present but add_record not found; wrote JSONL traces"}


def main() -> None:
    queries = [
        "What is FastAPI used for?",
        "How does semantic caching work in this system?",
        "Show the relationship between Neo4j and Knowledge Graph in this platform.",
    ]
    cfg = RunConfig()
    result = asyncio.run(try_trulens(queries, cfg))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

