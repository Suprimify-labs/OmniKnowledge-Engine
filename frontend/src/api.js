const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

export function getApiBase() {
  return API_BASE;
}

export async function listDocuments() {
  const r = await fetch(`${API_BASE}/documents`);
  if (!r.ok) throw new Error(`Failed to list documents: ${r.status}`);
  return r.json();
}

export async function uploadDocuments(files, tags = []) {
  const fd = new FormData();
  for (const f of files) fd.append("files", f);
  fd.append("tags", JSON.stringify(tags));
  const r = await fetch(`${API_BASE}/documents/upload`, { method: "POST", body: fd });
  if (!r.ok) throw new Error(`Upload failed: ${r.status}`);
  return r.json();
}

export async function deleteDocument(docId) {
  const r = await fetch(`${API_BASE}/documents/${docId}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`Delete failed: ${r.status}`);
  return r.json();
}

export async function getDocument(docId) {
  const r = await fetch(`${API_BASE}/documents/${docId}`);
  if (!r.ok) throw new Error(`Get doc failed: ${r.status}`);
  return r.json();
}

export async function getKgSubgraph() {
  const r = await fetch(`${API_BASE}/knowledge-graph/subgraph`);
  if (!r.ok) throw new Error(`KG subgraph failed: ${r.status}`);
  return r.json();
}

export async function getKgStats() {
  const r = await fetch(`${API_BASE}/knowledge-graph/stats`);
  if (!r.ok) throw new Error(`KG stats failed: ${r.status}`);
  return r.json();
}

export async function getAnalyticsSummary(days = 30) {
  const r = await fetch(`${API_BASE}/admin/analytics/summary?days=${encodeURIComponent(days)}`);
  if (!r.ok) throw new Error(`Analytics failed: ${r.status}`);
  return r.json();
}

function parseSSE(text, onEvent) {
  // Parses chunks that may contain multiple SSE events.
  const events = text.split("\n\n");
  for (const evt of events) {
    const lines = evt.split("\n").filter(Boolean);
    if (!lines.length) continue;
    let eventName = "message";
    let dataLines = [];
    for (const line of lines) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    const dataStr = dataLines.join("\n");
    if (!dataStr) continue;
    try {
      onEvent(eventName, JSON.parse(dataStr));
    } catch {
      onEvent(eventName, { raw: dataStr });
    }
  }
}

export async function searchStream(payload, { onEvent, signal } = {}) {
  const r = await fetch(`${API_BASE}/search/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal
  });
  if (!r.ok) throw new Error(`Search stream failed: ${r.status}`);

  const reader = r.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    // Only parse complete events.
    const parts = buf.split("\n\n");
    buf = parts.pop() || "";
    for (const p of parts) parseSSE(p + "\n\n", onEvent || (() => {}));
  }
  if (buf.trim()) parseSSE(buf, onEvent || (() => {}));
}

