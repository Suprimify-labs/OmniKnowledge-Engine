from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class Case:
    question: str
    must_include: list[str]


def run_smoke_cases(api_base: str = "http://localhost:8000") -> dict[str, Any]:
    """
    Dependency-light evaluation that always works:
    - Calls /search
    - Verifies answer includes required keywords (cheap regression guard)
    """
    cases = [
        Case("What is a knowledge graph?", ["graph"]),
        Case("What is FAISS used for?", ["vector"]),
    ]
    results = []
    with httpx.Client(timeout=60) as client:
        for c in cases:
            r = client.post(f"{api_base}/search", json={"messages": [{"role": "user", "content": c.question}], "stream": False})
            r.raise_for_status()
            data = r.json()
            ans = (data.get("answer") or "").lower()
            ok = all(k.lower() in ans for k in c.must_include)
            results.append({"question": c.question, "ok": ok, "must_include": c.must_include})
    return {"type": "smoke", "results": results, "pass": all(r["ok"] for r in results)}


def try_deepeval(api_base: str = "http://localhost:8000") -> dict[str, Any]:
    """
    If DeepEval is installed, run a small RAG evaluation; otherwise run smoke cases.
    """
    try:
        from deepeval import assert_test  # type: ignore
        from deepeval.metrics import AnswerRelevancyMetric  # type: ignore
        from deepeval.test_case import LLMTestCase  # type: ignore
    except Exception:
        return run_smoke_cases(api_base=api_base)

    metric = AnswerRelevancyMetric(threshold=0.5)

    q = "Explain what semantic caching is in this platform."
    with httpx.Client(timeout=60) as client:
        r = client.post(f"{api_base}/search", json={"messages": [{"role": "user", "content": q}], "stream": False})
        r.raise_for_status()
        data = r.json()

    test_case = LLMTestCase(input=q, actual_output=data.get("answer") or "")
    assert_test(test_case, [metric])
    return {"type": "deepeval", "metric": "AnswerRelevancyMetric", "threshold": 0.5, "pass": True}


if __name__ == "__main__":
    print(json.dumps(try_deepeval(), indent=2))

