from __future__ import annotations

import hashlib
import itertools
import re
from dataclasses import dataclass
from typing import Iterable

import networkx as nx

from ml.knowledge.entity_extractor import Entity, EntityExtractor


def _entity_id(name: str) -> str:
    norm = re.sub(r"\s+", " ", name.strip().lower())
    h = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]
    return f"ent_{h}"


@dataclass
class KGArtifact:
    entities: list[Entity]
    edges: list[tuple[str, str, str, float]]  # (src_id, dst_id, rel_type, weight)


class TreeKGBuilder:
    """
    Practical "Tree-KG" builder:
    - Extract entities
    - Build co-occurrence graph (within windowed paragraphs)
    - Compute a simple hierarchy by community detection (clusters -> parent "Topic" nodes)

    The hierarchy itself is represented as `IN_TOPIC` edges to topic IDs (topic_{cluster_id}).
    """

    def __init__(self, extractor: EntityExtractor | None = None):
        self.extractor = extractor or EntityExtractor()

    def build(self, text: str, paragraph_window: int = 2) -> KGArtifact:
        entities = self.extractor.extract(text)
        if not entities:
            return KGArtifact(entities=[], edges=[])

        # Keep top entities for graph stability.
        top = entities[: min(50, len(entities))]
        name_to_id = {e.name: _entity_id(e.name) for e in top}

        paragraphs = [p.strip() for p in re.split(r"\n{2,}", (text or "")) if p.strip()]
        para_entities: list[list[str]] = []
        for p in paragraphs:
            found = []
            for e in top:
                if e.name in p:
                    found.append(e.name)
            if found:
                para_entities.append(found)

        # Co-occurrence edges
        edge_weights: dict[tuple[str, str], float] = {}
        for i, ents in enumerate(para_entities):
            window = para_entities[i : i + paragraph_window]
            flattened = list(dict.fromkeys(itertools.chain.from_iterable(window)))
            for a, b in itertools.combinations(sorted(flattened), 2):
                key = (name_to_id[a], name_to_id[b])
                edge_weights[key] = edge_weights.get(key, 0.0) + 1.0

        edges: list[tuple[str, str, str, float]] = []
        for (a, b), w in edge_weights.items():
            edges.append((a, b, "RELATED_TO", float(w)))

        # Simple hierarchy via greedy modularity communities.
        g = nx.Graph()
        for e in top:
            g.add_node(name_to_id[e.name], label=e.name)
        for (a, b), w in edge_weights.items():
            g.add_edge(a, b, weight=w)

        try:
            from networkx.algorithms.community import greedy_modularity_communities

            communities = list(greedy_modularity_communities(g, weight="weight"))
        except Exception:
            communities = [set(g.nodes())]

        for idx, comm in enumerate(communities[:12]):
            topic_id = f"topic_{idx}"
            for ent_id in comm:
                edges.append((ent_id, topic_id, "IN_TOPIC", 1.0))

        return KGArtifact(entities=top, edges=edges)

    @staticmethod
    def to_neo4j_ops(doc_id: str, artifact: KGArtifact) -> dict:
        # Convenience bundle for callers.
        entities = [
            {"entity_id": _entity_id(e.name), "name": e.name, "kind": e.kind, "count": e.count} for e in artifact.entities
        ]
        edges = artifact.edges
        return {"doc_id": doc_id, "entities": entities, "edges": edges}

