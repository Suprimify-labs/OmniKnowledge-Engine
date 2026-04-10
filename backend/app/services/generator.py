from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import os
import httpx


@dataclass
class GeneratedAnswer:
    answer: str
    used_citations: list[dict[str, Any]]


class AnswerGenerator:
    """
    Uses a pluggable LLM provider (OpenAI, Gemini, Claude, or a local HTTP LLM)
    when configured; otherwise falls back to a deterministic extractive answer.
    Always returns answer + the citations that were considered/used.
    """

    def __init__(
        self,
        provider: str = "openai",
        openai_api_key: str | None = None,
        openai_model: str = "gpt-4o-mini",
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        anthropic_api_key: str | None = None,
        claude_model: str | None = None,
        local_llm_base_url: str | None = None,
        local_llm_model: str | None = None,
    ):
        self.provider = (provider or "openai").lower()
        self.openai_api_key = openai_api_key
        self.openai_model = openai_model
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model
        self.anthropic_api_key = anthropic_api_key
        self.claude_model = claude_model
        self.local_llm_base_url = local_llm_base_url
        self.local_llm_model = local_llm_model

    async def generate(
        self,
        question: str,
        context_chunks: list[dict[str, Any]],
        conversation: list[dict[str, str]] | None = None,
    ) -> GeneratedAnswer:
        conversation = conversation or []

        # Keep a compact, citation-friendly context.
        ctx_lines = []
        for i, c in enumerate(context_chunks, start=1):
            title = c.get("title") or c.get("doc_id")
            chunk_id = c.get("chunk_id")
            snippet = c.get("snippet") or (c.get("text") or "")[:600]
            ctx_lines.append(f"[{i}] {title} ({chunk_id}): {snippet}")
        ctx = "\n\n".join(ctx_lines)

        # Try LLM provider first, fall back to extractive mode on any failure.
        try:
            text = await self._call_llm(question=question, ctx=ctx, conversation=conversation)
            if text is not None:
                return GeneratedAnswer(answer=text.strip(), used_citations=context_chunks)
        except Exception:
            # Fall through to extractive mode if provider call fails.
            pass

        # Extractive fallback: concise synthesis + bullet citations.
        bullets = []
        for i, c in enumerate(context_chunks[:6], start=1):
            s = (c.get("snippet") or "").strip()
            if not s:
                s = (c.get("text") or "").strip()[:280]
            if s:
                bullets.append(f"- [{i}] {s}")

        answer = (
            "Here’s what I found in the indexed documents:\n\n"
            + "\n".join(bullets[:6])
            + "\n\nIf you want, I can narrow this down—tell me what part matters (API, policy, steps, etc.)."
        ).strip()
        return GeneratedAnswer(answer=answer, used_citations=context_chunks)

    async def _call_llm(
        self,
        question: str,
        ctx: str,
        conversation: list[dict[str, str]],
    ) -> str | None:
        provider = self.provider
        if provider == "openai" and self.openai_api_key:
            return await self._call_openai(question, ctx, conversation)
        if provider == "gemini" and self.gemini_api_key:
            return await self._call_gemini(question, ctx, conversation)
        if provider in {"claude", "anthropic"} and self.anthropic_api_key:
            return await self._call_claude(question, ctx, conversation)
        if provider in {"local", "custom"} and self.local_llm_base_url:
            return await self._call_local(question, ctx, conversation)
        return None

    async def _call_openai(
        self,
        question: str,
        ctx: str,
        conversation: list[dict[str, str]],
    ) -> str | None:
        from openai import AsyncOpenAI  # type: ignore

        client = AsyncOpenAI(api_key=self.openai_api_key)
        sys = (
            "You are an enterprise knowledge assistant. "
            "Answer using ONLY the provided sources. "
            "Cite sources inline like [1], [2]. If unsure, say you don't know."
        )
        msgs: list[dict[str, str]] = [{"role": "system", "content": sys}]
        for m in conversation[-10:]:
            if m["role"] in {"user", "assistant", "system"}:
                msgs.append({"role": m["role"], "content": m["content"]})
        user = f"Question:\n{question}\n\nSources:\n{ctx}"
        msgs.append({"role": "user", "content": user})
        resp = await client.chat.completions.create(
            model=self.openai_model,
            messages=msgs,  # type: ignore[arg-type]
            temperature=0.2,
        )
        return resp.choices[0].message.content or ""

    async def _call_gemini(
        self,
        question: str,
        ctx: str,
        conversation: list[dict[str, str]],
    ) -> str | None:
        # Simple HTTP client for Gemini's REST API.
        api_key = self.gemini_api_key
        model = self.gemini_model or os.getenv("GEMINI_MODEL", "gemini-1.5-pro")
        if not api_key:
            return None

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        history = "\n".join(f"{m['role']}: {m['content']}" for m in conversation[-10:])
        prompt = (
            "You are an enterprise knowledge assistant. "
            "Answer using ONLY the provided sources. "
            "Cite sources inline like [1], [2]. If unsure, say you don't know.\n\n"
            f"Conversation so far:\n{history}\n\nQuestion:\n{question}\n\nSources:\n{ctx}"
        )
        payload = {
            "contents": [
                {
                    "parts": [{"text": prompt}],
                }
            ]
        }
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
        candidates = data.get("candidates") or []
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts)
        return text

    async def _call_claude(
        self,
        question: str,
        ctx: str,
        conversation: list[dict[str, str]],
    ) -> str | None:
        api_key = self.anthropic_api_key
        model = self.claude_model or os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-latest")
        if not api_key:
            return None

        url = "https://api.anthropic.com/v1/messages"
        history = [
            {"role": m["role"], "content": m["content"]}
            for m in conversation[-10:]
            if m["role"] in {"user", "assistant"}
        ]
        system = (
            "You are an enterprise knowledge assistant. "
            "Answer using ONLY the provided sources. "
            "Cite sources inline like [1], [2]. If unsure, say you don't know."
        )
        history.append(
            {
                "role": "user",
                "content": f"Question:\n{question}\n\nSources:\n{ctx}",
            }
        )
        payload = {
            "model": model,
            "max_tokens": 1024,
            "system": system,
            "messages": history,
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(url, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        content = data.get("content") or []
        text = "".join(part.get("text", "") for part in content if part.get("type") == "text")
        return text

    async def _call_local(
        self,
        question: str,
        ctx: str,
        conversation: list[dict[str, str]],
    ) -> str | None:
        """
        Call a local LLM that exposes an OpenAI-compatible /v1/chat/completions API.
        Example base URL: http://localhost:11434/v1
        """
        base_url = self.local_llm_base_url
        model = self.local_llm_model or "local-model"
        if not base_url:
            return None

        url = base_url.rstrip("/") + "/v1/chat/completions"
        sys = (
            "You are an enterprise knowledge assistant. "
            "Answer using ONLY the provided sources. "
            "Cite sources inline like [1], [2]. If unsure, say you don't know."
        )
        msgs: list[dict[str, str]] = [{"role": "system", "content": sys}]
        for m in conversation[-10:]:
            if m["role"] in {"user", "assistant", "system"}:
                msgs.append({"role": m["role"], "content": m["content"]})
        user = f"Question:\n{question}\n\nSources:\n{ctx}"
        msgs.append({"role": "user", "content": user})
        payload = {
            "model": model,
            "messages": msgs,
            "temperature": 0.2,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
        choices = data.get("choices") or []
        if not choices:
            return None
        message = choices[0].get("message") or {}
        return message.get("content") or ""

