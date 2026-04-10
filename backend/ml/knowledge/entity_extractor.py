from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Entity:
    name: str
    kind: str
    count: int


_CODE_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")
_CAMEL_RE = re.compile(r"\b[A-Z][a-z]+(?:[A-Z][a-z0-9]+)+\b")
_PROPER_NOUN_PHRASE_RE = re.compile(
    r"\b(?:[A-Z][a-z]{2,}|Neo4j|FastAPI|React|Python|Docker|Kubernetes|Terraform|FAISS|Milvus|TruLens|DeepEval|OpenAI)"
    r"(?:\s+(?:[A-Z][a-z]{2,}|Neo4j|FastAPI|React|Python|Docker|Kubernetes|Terraform|FAISS|Milvus|TruLens|DeepEval|OpenAI))*\b"
)


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip())


def _kind_for(name: str) -> str:
    n = name.lower()
    if n in {"python", "react", "fastapi"}:
        return "TECH"
    if n in {"neo4j", "faiss", "milvus"}:
        return "DB"
    if n in {"docker", "kubernetes", "terraform"}:
        return "INFRA"
    if "api" in n:
        return "API"
    if _CAMEL_RE.fullmatch(name):
        return "CODE"
    return "ENTITY"


class EntityExtractor:
    """
    Lightweight entity extraction with deterministic heuristics:
    - Proper noun phrases (title-cased sequences)
    - CamelCase identifiers (classes/products)
    - Frequent code identifiers (functions/modules) with filtering
    """

    def __init__(self, max_entities: int = 80):
        self.max_entities = max_entities

    def extract(self, text: str) -> list[Entity]:
        text = (text or "").strip()
        if not text:
            return []

        phrases = [_norm(m.group(0)) for m in _PROPER_NOUN_PHRASE_RE.finditer(text)]
        camels = [_norm(m.group(0)) for m in _CAMEL_RE.finditer(text)]

        # code identifiers: filter out common stopwords/short tokens
        raw_ids = [m.group(0) for m in _CODE_IDENT_RE.finditer(text)]
        stop = {
            "the",
            "and",
            "for",
            "with",
            "from",
            "this",
            "that",
            "return",
            "true",
            "false",
            "none",
            "null",
            "class",
            "def",
            "import",
            "async",
            "await",
            "http",
            "https",
        }
        code_ids = [t for t in raw_ids if len(t) >= 4 and t.lower() not in stop and not t.isdigit()]

        counts = Counter(phrases + camels + code_ids)
        items = counts.most_common(self.max_entities)

        entities: list[Entity] = []
        for name, c in items:
            name = _norm(name)
            if len(name) < 3:
                continue
            kind = _kind_for(name)
            entities.append(Entity(name=name, kind=kind, count=int(c)))
        return entities

