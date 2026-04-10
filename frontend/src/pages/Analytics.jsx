import React, { useEffect, useState } from "react";
import { getAnalyticsSummary } from "../api.js";

export default function Analytics() {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState(null);

  async function load() {
    setError(null);
    try {
      const s = await getAnalyticsSummary(30);
      setSummary(s);
    } catch (e) {
      setError(String(e?.message || e));
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="grid two">
      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <b>Query analytics</b>
            <div className="muted">Rolling window: 30 days</div>
          </div>
          <button className="btn" onClick={load}>
            Refresh
          </button>
        </div>

        <div style={{ height: 12 }} />

        <div className="panel" style={{ padding: 12 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <span className="muted">Total queries</span>
            <b>{summary?.total_queries ?? "—"}</b>
          </div>
        </div>

        <div style={{ height: 12 }} />

        <b>By route</b>
        <div style={{ height: 8 }} />
        <table className="table">
          <thead>
            <tr>
              <th>Route</th>
              <th>Count</th>
              <th>Cache hits</th>
            </tr>
          </thead>
          <tbody>
            {(summary?.by_route || []).map((r) => (
              <tr key={r.route}>
                <td>
                  <b>{r.route}</b>
                </td>
                <td className="muted">{r.c}</td>
                <td className="muted">{r.cache_hits ?? 0}</td>
              </tr>
            ))}
            {!summary?.by_route?.length ? (
              <tr>
                <td colSpan={3} className="muted">
                  No data yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
        {error ? <div className="muted" style={{ marginTop: 10 }}>Error: {error}</div> : null}
      </div>

      <div className="panel">
        <b>Top queries</b>
        <div className="muted" style={{ marginTop: 8 }}>
          Helps you spot repeated questions (and measure cache benefit).
        </div>
        <div style={{ height: 10 }} />
        <table className="table">
          <thead>
            <tr>
              <th>Query</th>
              <th style={{ width: 90 }}>Count</th>
            </tr>
          </thead>
          <tbody>
            {(summary?.top_queries || []).map((q) => (
              <tr key={q.query_text}>
                <td>{q.query_text}</td>
                <td className="muted">{q.c}</td>
              </tr>
            ))}
            {!summary?.top_queries?.length ? (
              <tr>
                <td colSpan={2} className="muted">
                  No data yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}

