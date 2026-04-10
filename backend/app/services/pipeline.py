from __future__ import annotations

import re
import uuid
from typing import Any, AsyncIterator

from app.services.generator import AnswerGenerator
from app.services.retriever import HybridRetriever


_REL_HINT_RE = re.compile(r"\b(relationship|related|connect(ed)?|between|path)\b", re.IGNORECASE)


class SearchPipeline:
    def __init__(self, runtime):
        self.runtime = runtime
        self.retriever = HybridRetriever(
            db=runtime.db,
            vectors=runtime.vectors,
            embed_model=runtime.settings.embed_model,
            matryoshka_dim=runtime.settings.embed_dim,
        )
        self.generator = AnswerGenerator(
            provider=runtime.settings.llm_provider,
            openai_api_key=runtime.settings.openai_api_key,
            openai_model=runtime.settings.openai_model,
            gemini_api_key=runtime.settings.gemini_api_key,
            gemini_model=runtime.settings.gemini_model,
            anthropic_api_key=runtime.settings.anthropic_api_key,
            claude_model=runtime.settings.claude_model,
            local_llm_base_url=runtime.settings.local_llm_base_url,
            local_llm_model=runtime.settings.local_llm_model,
        )

    @staticmethod
    def _extract_question(payload: dict[str, Any]) -> str:
        msgs = payload.get("messages") or []
        for m in reversed(msgs):
            if m.get("role") == "user" and (m.get("content") or "").strip():
                return m["content"].strip()
        return (payload.get("query") or "").strip()

    def _decide_route(self, question: str, route_hint: str) -> str:
        if route_hint in {"kg", "hybrid", "cache"}:
            return route_hint
        if _REL_HINT_RE.search(question):
            return "kg"
        return "hybrid"

    async def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        session_id = await self.runtime.memory.ensure_session(payload.get("session_id"))
        question = self._extract_question(payload)
        top_k = int(payload.get("top_k") or 6)
        route_hint = payload.get("route_hint") or "auto"

        cfg = await self.runtime.guardrails.get_config()

        # Episodic memory: store incoming user message(s)
        for m in payload.get("messages") or []:
            if m.get("role") in {"user", "assistant"} and (m.get("content") or "").strip():
                await self.runtime.memory.add_message(session_id, m["role"], m["content"].strip())

        # 1) Semantic cache (auto or forced)
        cache_hit = False
        if route_hint in {"auto", "cache"} and question:
            hit = await self.runtime.cache.lookup(
                query=question,
                model_name=self.runtime.settings.embed_model,
                matryoshka_dim=self.runtime.settings.embed_dim,
            )
            if hit:
                cache_hit = True
                await self.runtime.analytics.log_query(session_id=session_id, query_text=question, route="cache", cache_hit=True)
                answer = self.runtime.guardrails.enforce_output(cfg, hit.answer)
                citations = self.runtime.guardrails.filter_citations(cfg, hit.citations)
                await self.runtime.memory.add_message(session_id, "assistant", answer)
                return {
                    "session_id": session_id,
                    "route": "cache",
                    "answer": answer,
                    "citations": _citations_out(citations),
                    "cache_hit": True,
                }

        # 2) Route: KG vs hybrid
        route = self._decide_route(question, route_hint)

        citations: list[dict[str, Any]] = []
        if route == "kg":
            # KG multi-hop: attempt to find a path between two entities.
            kg_answer, kg_citations = await _kg_reasoning(self.runtime, question)
            if kg_answer:
                citations = kg_citations
                gen = kg_answer
            else:
                route = "hybrid"  # fallback if KG lacks entities/edges
                gen = ""
        else:
            gen = ""

        # 3) Hybrid retrieval + generation
        if route == "hybrid":
            chunks = await self.retriever.retrieve(question, top_k=top_k, fetch_k=max(24, top_k * 4))
            citations = [
                {
                    "doc_id": c.doc_id,
                    "chunk_id": c.chunk_id,
                    "title": c.title,
                    "snippet": c.snippet,
                    "score": c.score,
                    "start_char": c.start_char,
                    "end_char": c.end_char,
                    "tags": c.tags,
                    "text": c.text,
                }
                for c in chunks
            ]
            citations = self.runtime.guardrails.filter_citations(cfg, citations)

            convo = await self.runtime.memory.get_recent_context(session_id)
            generated = await self.generator.generate(question=question, context_chunks=citations, conversation=convo)
            gen = generated.answer

        answer = self.runtime.guardrails.enforce_output(cfg, gen)
        await self.runtime.memory.add_message(session_id, "assistant", answer)

        await self.runtime.analytics.log_query(session_id=session_id, query_text=question, route=route, cache_hit=False)

        # 4) Insert into semantic cache (only for non-policy-blocked answers)
        if question and answer and "policy" not in answer.lower():
            try:
                await self.runtime.cache.put(
                    query=question,
                    answer=answer,
                    citations=[_strip_for_cache(c) for c in citations],
                    route=route,
                    model_name=self.runtime.settings.embed_model,
                    matryoshka_dim=self.runtime.settings.embed_dim,
                )
            except Exception:
                pass

        return {
            "session_id": session_id,
            "route": route,
            "answer": answer,
            "citations": _citations_out(citations),
            "cache_hit": cache_hit,
        }

    async def run_stream(self, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        session_id = await self.runtime.memory.ensure_session(payload.get("session_id"))
        payload = dict(payload)
        payload["session_id"] = session_id
        question = self._extract_question(payload)
        route_hint = payload.get("route_hint") or "auto"

        yield {"event": "route_hint", "data": {"route_hint": route_hint}}

        # Cache fast-path
        if route_hint in {"auto", "cache"} and question:
            hit = await self.runtime.cache.lookup(
                query=question,
                model_name=self.runtime.settings.embed_model,
                matryoshka_dim=self.runtime.settings.embed_dim,
            )
            if hit:
                cfg = await self.runtime.guardrails.get_config()
                answer = self.runtime.guardrails.enforce_output(cfg, hit.answer)
                citations = self.runtime.guardrails.filter_citations(cfg, hit.citations)
                yield {"event": "route", "data": {"route": "cache", "cache_hit": True}}
                yield {"event": "citations", "data": {"citations": _citations_out(citations)}}
                yield {"event": "answer", "data": {"text": answer}}
                return

        result = await self.run(payload)
        yield {"event": "route", "data": {"route": result["route"], "cache_hit": False}}
        yield {"event": "citations", "data": {"citations": result["citations"]}}
        # naive streaming: sentence-ish chunks
        text = result["answer"] or ""
        for part in _stream_parts(text, max_part=220):
            yield {"event": "answer_delta", "data": {"delta": part}}


def _stream_parts(text: str, max_part: int = 220) -> list[str]:
    if not text:
        return []
    parts: list[str] = []
    buf = ""
    for token in re.split(r"(\s+)", text):
        if len(buf) + len(token) > max_part and buf.strip():
            parts.append(buf)
            buf = ""
        buf += token
    if buf.strip():
        parts.append(buf)
    return parts


def _citations_out(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for c in citations:
        out.append(
            {
                "doc_id": c.get("doc_id"),
                "chunk_id": c.get("chunk_id"),
                "title": c.get("title"),
                "snippet": c.get("snippet"),
                "score": float(c.get("score") or 0.0),
                "start_char": c.get("start_char"),
                "end_char": c.get("end_char"),
            }
        )
    return out


def _strip_for_cache(c: dict[str, Any]) -> dict[str, Any]:
    # Keep provenance + snippet but avoid storing full chunk text in cache table.
    keep = dict(c)
    keep.pop("text", None)
    return keep


async def _kg_reasoning(runtime, question: str) -> tuple[str | None, list[dict[str, Any]]]:
    # Try to infer two entity names from query by splitting around "between" or "and".
    q = (question or "").strip()
    if not q:
        return None, []

    # Basic pattern: "relationship between X and Y"
    m = re.search(r"between\s+(.+?)\s+and\s+(.+?)(?:\?|$)", q, flags=re.IGNORECASE)
    if m:
        a, b = m.group(1).strip(" \"'"), m.group(2).strip(" \"'")
    else:
        # Fallback: first two quoted spans
        quoted = re.findall(r"\"([^\"]{2,80})\"", q)
        if len(quoted) >= 2:
            a, b = quoted[0], quoted[1]
        else:
            return None, []

    path = await runtime.kg.path_between(source=a, target=b, max_hops=4)
    nodes = path.get("nodes") or []
    rels = path.get("rels") or []
    if not nodes:
        return None, []

    # Turn KG path into an answer with explicit provenance (graph path).
    steps = []
    for i, n in enumerate(nodes):
        steps.append(n.get("name") or n.get("id"))
        if i < len(rels):
            steps.append(f"--{rels[i].get('type')}-->")
    text = "KG path:\n" + " ".join(steps)
    citations = [
        {
            "doc_id": "neo4j",
            "chunk_id": "kg:path",
            "title": "Knowledge Graph",
            "snippet": text,
            "score": 1.0,
            "start_char": None,
            "end_char": None,
            "tags": [],
        }
    ]
    return text, citations

