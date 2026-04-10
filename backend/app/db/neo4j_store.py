from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from neo4j import AsyncGraphDatabase
import networkx as nx


@dataclass(frozen=True)
class Neo4jSettings:
    uri: str
    user: str
    password: str

    @classmethod
    def from_env(cls) -> "Neo4jSettings":
        return cls(
            uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", "neo4jpassword"),
        )


class Neo4jStore:
    def __init__(self, settings: Neo4jSettings, disabled: bool = False):
        self.settings = settings
        self._driver = None
        self.disabled = disabled
        self._g = nx.DiGraph() if disabled else None

    @classmethod
    def from_env(cls) -> "Neo4jStore":
        disabled = os.getenv("NEO4J_DISABLED", "0").strip() in {"1", "true", "yes"}
        return cls(Neo4jSettings.from_env(), disabled=disabled)

    async def connect(self) -> None:
        if self.disabled:
            return
        if self._driver:
            return
        self._driver = AsyncGraphDatabase.driver(
            self.settings.uri,
            auth=(self.settings.user, self.settings.password),
        )
        # Migrations / constraints
        async with self._driver.session() as s:
            await s.run("CREATE CONSTRAINT doc_id IF NOT EXISTS FOR (d:Document) REQUIRE d.doc_id IS UNIQUE")
            await s.run("CREATE CONSTRAINT ent_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.entity_id IS UNIQUE")
            await s.run("CREATE CONSTRAINT topic_id IF NOT EXISTS FOR (t:Topic) REQUIRE t.topic_id IS UNIQUE")

    async def close(self) -> None:
        if self.disabled:
            return
        if self._driver:
            await self._driver.close()
        self._driver = None

    @property
    def driver(self):
        if not self._driver:
            raise RuntimeError("Neo4jStore not connected")
        return self._driver

    async def upsert_document(self, doc_id: str, title: str, tags: list[str]) -> None:
        if self.disabled:
            self._g.add_node(f"doc:{doc_id}", labels=["Document"], doc_id=doc_id, title=title, tags=tags)
            return
        async with self.driver.session() as s:
            await s.run(
                """
                MERGE (d:Document {doc_id: $doc_id})
                SET d.title = $title, d.tags = $tags
                """,
                doc_id=doc_id,
                title=title,
                tags=tags,
            )

    async def delete_document(self, doc_id: str) -> None:
        if self.disabled:
            node = f"doc:{doc_id}"
            if self._g.has_node(node):
                self._g.remove_node(node)
            return
        async with self.driver.session() as s:
            await s.run(
                """
                MATCH (d:Document {doc_id: $doc_id})
                DETACH DELETE d
                """,
                doc_id=doc_id,
            )

    async def upsert_entity(self, entity_id: str, name: str, kind: str | None = None) -> None:
        if self.disabled:
            self._g.add_node(f"ent:{entity_id}", labels=["Entity"], entity_id=entity_id, name=name, kind=kind)
            return
        async with self.driver.session() as s:
            await s.run(
                """
                MERGE (e:Entity {entity_id: $entity_id})
                SET e.name = $name, e.kind = $kind
                """,
                entity_id=entity_id,
                name=name,
                kind=kind,
            )

    async def upsert_topic(self, topic_id: str, name: str) -> None:
        if self.disabled:
            self._g.add_node(f"topic:{topic_id}", labels=["Topic"], topic_id=topic_id, name=name)
            return
        async with self.driver.session() as s:
            await s.run(
                """
                MERGE (t:Topic {topic_id: $topic_id})
                SET t.name = $name
                """,
                topic_id=topic_id,
                name=name,
            )

    async def link_entity_to_topic(self, entity_id: str, topic_id: str, weight: float = 1.0) -> None:
        if self.disabled:
            a = f"ent:{entity_id}"
            b = f"topic:{topic_id}"
            if not self._g.has_node(a):
                self._g.add_node(a, labels=["Entity"], entity_id=entity_id, name=entity_id, kind=None)
            if not self._g.has_node(b):
                self._g.add_node(b, labels=["Topic"], topic_id=topic_id, name=topic_id)
            w = float(self._g.get_edge_data(a, b, default={}).get("weight", 0.0))
            self._g.add_edge(a, b, type="IN_TOPIC", weight=w + float(weight))
            return
        async with self.driver.session() as s:
            await s.run(
                """
                MATCH (e:Entity {entity_id: $entity_id})
                MATCH (t:Topic {topic_id: $topic_id})
                MERGE (e)-[r:IN_TOPIC]->(t)
                SET r.weight = coalesce(r.weight, 0.0) + $weight
                """,
                entity_id=entity_id,
                topic_id=topic_id,
                weight=weight,
            )

    async def link_entity_to_document(self, entity_id: str, doc_id: str, weight: float = 1.0) -> None:
        if self.disabled:
            a = f"ent:{entity_id}"
            b = f"doc:{doc_id}"
            if not self._g.has_node(a):
                self._g.add_node(a, labels=["Entity"], entity_id=entity_id, name=entity_id, kind=None)
            if not self._g.has_node(b):
                self._g.add_node(b, labels=["Document"], doc_id=doc_id, title=doc_id, tags=[])
            w = float(self._g.get_edge_data(a, b, default={}).get("weight", 0.0))
            self._g.add_edge(a, b, type="MENTIONED_IN", weight=w + float(weight))
            return
        async with self.driver.session() as s:
            await s.run(
                """
                MATCH (e:Entity {entity_id: $entity_id})
                MATCH (d:Document {doc_id: $doc_id})
                MERGE (e)-[r:MENTIONED_IN]->(d)
                SET r.weight = coalesce(r.weight, 0.0) + $weight
                """,
                entity_id=entity_id,
                doc_id=doc_id,
                weight=weight,
            )

    async def link_entities(self, source_id: str, target_id: str, rel_type: str = "RELATED_TO", weight: float = 1.0) -> None:
        if self.disabled:
            a = f"ent:{source_id}"
            b = f"ent:{target_id}"
            if not self._g.has_node(a):
                self._g.add_node(a, labels=["Entity"], entity_id=source_id, name=source_id, kind=None)
            if not self._g.has_node(b):
                self._g.add_node(b, labels=["Entity"], entity_id=target_id, name=target_id, kind=None)
            w = float(self._g.get_edge_data(a, b, default={}).get("weight", 0.0))
            self._g.add_edge(a, b, type=rel_type, weight=w + float(weight))
            return
        rel_type = "".join(ch for ch in rel_type.upper() if ch.isalnum() or ch == "_") or "RELATED_TO"
        q = f"""
        MATCH (a:Entity {{entity_id: $a}})
        MATCH (b:Entity {{entity_id: $b}})
        MERGE (a)-[r:{rel_type}]->(b)
        SET r.weight = coalesce(r.weight, 0.0) + $weight
        """
        async with self.driver.session() as s:
            await s.run(q, a=source_id, b=target_id, weight=weight)

    async def stats(self) -> dict[str, Any]:
        if self.disabled:
            return {"nodes": int(self._g.number_of_nodes()), "edges": int(self._g.number_of_edges())}
        async with self.driver.session() as s:
            n = await (await s.run("MATCH (n) RETURN count(n) AS c")).single()
            r = await (await s.run("MATCH ()-[r]->() RETURN count(r) AS c")).single()
        return {"nodes": int(n["c"]), "edges": int(r["c"])}

    async def subgraph(self, limit_nodes: int = 250, limit_edges: int = 500) -> dict[str, Any]:
        if self.disabled:
            nodes = []
            for n, data in list(self._g.nodes(data=True))[:limit_nodes]:
                labels = data.get("labels") or []
                _id = data.get("entity_id") or data.get("doc_id") or data.get("topic_id") or n
                label = data.get("name") or data.get("title") or _id
                nodes.append({"labels": labels, "id": _id, "label": label})
            edges = []
            for a, b, data in list(self._g.edges(data=True))[:limit_edges]:
                src = self._g.nodes[a].get("entity_id") or self._g.nodes[a].get("doc_id") or self._g.nodes[a].get("topic_id") or a
                dst = self._g.nodes[b].get("entity_id") or self._g.nodes[b].get("doc_id") or self._g.nodes[b].get("topic_id") or b
                edges.append({"source": src, "target": dst, "type": data.get("type"), "weight": data.get("weight", 1.0)})
            return {"nodes": nodes, "edges": edges}
        async with self.driver.session() as s:
            nodes_res = await s.run(
                """
                MATCH (n)
                RETURN labels(n) AS labels,
                       coalesce(n.entity_id, n.doc_id, n.topic_id) AS id,
                       coalesce(n.name, n.title) AS label
                LIMIT $limit
                """,
                limit=limit_nodes,
            )
            nodes = [dict(r) for r in await nodes_res.data()]
            edges_res = await s.run(
                """
                MATCH (a)-[r]->(b)
                RETURN coalesce(a.entity_id, a.doc_id, a.topic_id) AS source,
                       coalesce(b.entity_id, b.doc_id, b.topic_id) AS target,
                       type(r) AS type, coalesce(r.weight, 1.0) AS weight
                LIMIT $limit
                """,
                limit=limit_edges,
            )
            edges = [dict(r) for r in await edges_res.data()]
        return {"nodes": nodes, "edges": edges}

    async def search_entities(self, q: str, limit: int = 20) -> list[dict[str, Any]]:
        if self.disabled:
            ql = (q or "").lower()
            out = []
            for _, data in self._g.nodes(data=True):
                if "Entity" not in (data.get("labels") or []):
                    continue
                name = (data.get("name") or "").lower()
                if ql in name:
                    out.append({"entity_id": data.get("entity_id"), "name": data.get("name"), "kind": data.get("kind")})
            return out[:limit]
        async with self.driver.session() as s:
            res = await s.run(
                """
                MATCH (e:Entity)
                WHERE toLower(e.name) CONTAINS toLower($q)
                RETURN e.entity_id AS entity_id, e.name AS name, e.kind AS kind
                LIMIT $limit
                """,
                q=q,
                limit=limit,
            )
            return [dict(r) for r in await res.data()]

    async def neighbors(self, entity_id: str, limit: int = 50) -> dict[str, Any]:
        if self.disabled:
            node = f"ent:{entity_id}"
            rows = []
            if self._g.has_node(node):
                for nbr in list(self._g.predecessors(node)) + list(self._g.successors(node)):
                    rel = self._g.get_edge_data(node, nbr) or self._g.get_edge_data(nbr, node) or {}
                    nd = self._g.nodes[nbr]
                    rows.append(
                        {
                            "entity_id": entity_id,
                            "name": self._g.nodes[node].get("name"),
                            "rel": rel.get("type"),
                            "labels": nd.get("labels"),
                            "neighbor_id": nd.get("entity_id") or nd.get("doc_id") or nd.get("topic_id"),
                            "neighbor_label": nd.get("name") or nd.get("title"),
                            "weight": rel.get("weight", 1.0),
                        }
                    )
            return {"neighbors": rows[:limit]}
        async with self.driver.session() as s:
            res = await s.run(
                """
                MATCH (e:Entity {entity_id: $id})-[r]-(n)
                RETURN e.entity_id AS entity_id, e.name AS name,
                       type(r) AS rel, labels(n) AS labels,
                       coalesce(n.entity_id, n.doc_id) AS neighbor_id,
                       coalesce(n.name, n.title) AS neighbor_label,
                       coalesce(r.weight, 1.0) AS weight
                LIMIT $limit
                """,
                id=entity_id,
                limit=limit,
            )
            rows = [dict(r) for r in await res.data()]
        return {"neighbors": rows}

    async def path_between(self, source: str, target: str, max_hops: int = 4) -> dict[str, Any]:
        if self.disabled:
            src = None
            dst = None
            for n, data in self._g.nodes(data=True):
                if "Entity" not in (data.get("labels") or []):
                    continue
                if (data.get("name") or "").lower() == (source or "").lower():
                    src = n
                if (data.get("name") or "").lower() == (target or "").lower():
                    dst = n
            if not src or not dst:
                return {"nodes": [], "rels": []}
            try:
                path = nx.shortest_path(self._g.to_undirected(), src, dst)
            except Exception:
                return {"nodes": [], "rels": []}
            nodes = []
            rels = []
            for i, n in enumerate(path):
                d = self._g.nodes[n]
                nodes.append({"id": d.get("entity_id"), "name": d.get("name"), "kind": d.get("kind")})
                if i < len(path) - 1:
                    ed = self._g.get_edge_data(path[i], path[i + 1]) or self._g.get_edge_data(path[i + 1], path[i]) or {}
                    rels.append({"type": ed.get("type"), "weight": ed.get("weight", 1.0)})
            return {"nodes": nodes, "rels": rels}
        async with self.driver.session() as s:
            res = await s.run(
                """
                MATCH (a:Entity), (b:Entity)
                WHERE toLower(a.name) = toLower($source) AND toLower(b.name) = toLower($target)
                MATCH p = shortestPath((a)-[*..$max_hops]-(b))
                RETURN [n IN nodes(p) | {id: n.entity_id, name: n.name, kind: n.kind}] AS nodes,
                       [r IN relationships(p) | {type: type(r), weight: coalesce(r.weight, 1.0)}] AS rels
                LIMIT 1
                """,
                source=source,
                target=target,
                max_hops=max_hops,
            )
            row = await res.single()
        return row.data() if row else {"nodes": [], "rels": []}

