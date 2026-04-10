import React, { useEffect, useRef, useState } from "react";
import { getKgStats, getKgSubgraph } from "../api.js";
import { Network } from "vis-network/standalone";

export default function KnowledgeGraph() {
  const ref = useRef(null);
  const netRef = useRef(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);

  async function load() {
    setError(null);
    try {
      const [s, g] = await Promise.all([getKgStats(), getKgSubgraph()]);
      setStats(s);

      const nodes = (g.nodes || []).map((n) => ({
        id: n.id,
        label: n.label,
        group: (n.labels || [])[0] || "Node"
      }));
      const edges = (g.edges || []).map((e, idx) => ({
        id: idx,
        from: e.source,
        to: e.target,
        label: e.type,
        value: e.weight || 1
      }));

      const data = { nodes, edges };
      const options = {
        nodes: {
          shape: "dot",
          size: 14,
          font: { color: "#ffffff" }
        },
        edges: {
          color: { color: "rgba(255,255,255,0.35)" },
          font: { color: "rgba(255,255,255,0.75)", size: 10 },
          smooth: { type: "dynamic" }
        },
        physics: {
          stabilization: true
        }
      };

      if (!netRef.current) {
        netRef.current = new Network(ref.current, data, options);
      } else {
        netRef.current.setData(data);
      }
    } catch (e) {
      setError(String(e?.message || e));
    }
  }

  useEffect(() => {
    load();
    return () => {
      netRef.current?.destroy();
      netRef.current = null;
    };
  }, []);

  return (
    <div className="grid two">
      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <b>Knowledge Graph Explorer</b>
            <div className="muted">
              Nodes: <b>{stats?.nodes ?? "—"}</b> • Edges: <b>{stats?.edges ?? "—"}</b>
            </div>
          </div>
          <button className="btn" onClick={load}>
            Refresh
          </button>
        </div>
        <div style={{ height: 12 }} />
        <div
          ref={ref}
          className="panel"
          style={{ height: 620, padding: 0, overflow: "hidden" }}
        />
        {error ? <div className="muted" style={{ marginTop: 10 }}>Error: {error}</div> : null}
      </div>

      <div className="panel">
        <b>How to use</b>
        <div className="muted" style={{ marginTop: 8 }}>
          - Upload documents to extract entities and build edges.
          <br />
          - Pan/zoom and drag nodes to explore clusters.
          <br />
          - Use Search page queries like: <b>relationship between "FastAPI" and "Neo4j"</b>
        </div>
      </div>
    </div>
  );
}

