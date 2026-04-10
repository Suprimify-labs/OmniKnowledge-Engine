import React, { useMemo, useRef, useState } from "react";
import { searchStream } from "../api.js";

function Modal({ title, children, onClose }) {
  return (
    <div className="modalBackdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <b>{title}</b>
          <button className="btn" onClick={onClose}>
            Close
          </button>
        </div>
        <div style={{ height: 10 }} />
        {children}
      </div>
    </div>
  );
}

export default function SearchChat() {
  const [sessionId, setSessionId] = useState(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [route, setRoute] = useState(null);
  const [cacheHit, setCacheHit] = useState(false);
  const [citations, setCitations] = useState([]);
  const [modal, setModal] = useState(null);
  const abortRef = useRef(null);

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Upload some docs first, then ask questions. I’ll answer with citations and show you a provenance trail."
    }
  ]);

  const canSend = useMemo(() => input.trim().length > 0 && !busy, [input, busy]);

  async function onSend() {
    const q = input.trim();
    if (!q) return;
    setInput("");
    setBusy(true);
    setCitations([]);
    setRoute(null);
    setCacheHit(false);

    const nextMsgs = [...messages, { role: "user", content: q }, { role: "assistant", content: "" }];
    setMessages(nextMsgs);

    const controller = new AbortController();
    abortRef.current = controller;

    let assistantIndex = nextMsgs.length - 1;
    let acc = "";

    try {
      await searchStream(
        {
          session_id: sessionId,
          messages: [{ role: "user", content: q }],
          top_k: 6,
          route_hint: "auto",
          stream: true
        },
        {
          signal: controller.signal,
          onEvent: (event, data) => {
            if (event === "meta" && data?.session_id) setSessionId(data.session_id);
            if (event === "route") {
              setRoute(data?.route);
              setCacheHit(Boolean(data?.cache_hit));
            }
            if (event === "citations") setCitations(data?.citations || []);
            if (event === "answer") {
              acc = data?.text || "";
              setMessages((m) => {
                const cp = [...m];
                cp[assistantIndex] = { role: "assistant", content: acc };
                return cp;
              });
            }
            if (event === "answer_delta") {
              acc += data?.delta || "";
              setMessages((m) => {
                const cp = [...m];
                cp[assistantIndex] = { role: "assistant", content: acc };
                return cp;
              });
            }
          }
        }
      );
    } catch (e) {
      setMessages((m) => {
        const cp = [...m];
        cp[assistantIndex] = {
          role: "assistant",
          content: `Request failed: ${String(e?.message || e)}`
        };
        return cp;
      });
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  function onStop() {
    abortRef.current?.abort();
  }

  return (
    <div className="grid two">
      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div>
            <b>Multi-turn search</b>
            <div className="muted">
              Route: <b>{route || "—"}</b> {cacheHit ? "(cache hit)" : ""}
            </div>
          </div>
          <div className="row">
            {busy ? (
              <button className="btn" onClick={onStop}>
                Stop
              </button>
            ) : null}
            <button className="btn" onClick={() => setSessionId(null)}>
              New session
            </button>
          </div>
        </div>

        <div style={{ height: 12 }} />

        <div className="chat">
          {messages.map((m, idx) => (
            <div key={idx} className={`bubble ${m.role}`}>
              {m.content}
            </div>
          ))}
        </div>

        <div style={{ height: 12 }} />

        <div className="row" style={{ alignItems: "flex-end" }}>
          <textarea
            rows={3}
            placeholder="Ask a question…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === "Enter") onSend();
            }}
          />
          <button className="btn primary" disabled={!canSend} onClick={onSend}>
            Send
          </button>
        </div>
        <div className="muted" style={{ marginTop: 8 }}>
          Tip: press <b>Ctrl+Enter</b> to send.
        </div>
      </div>

      <div className="panel">
        <b>Citation provenance trail</b>
        <div className="muted" style={{ marginTop: 6 }}>
          Click a citation to inspect the exact source chunk (id + snippet + offsets).
        </div>

        <div style={{ height: 10 }} />

        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {citations?.length ? (
            citations.map((c, i) => (
              <div
                key={`${c.chunk_id}_${i}`}
                className="cite"
                onClick={() => setModal({ title: c.title || c.doc_id, citation: c })}
                role="button"
                tabIndex={0}
              >
                <div>
                  <b>[{i + 1}]</b> {c.title || c.doc_id}
                </div>
                <div className="muted">
                  chunk: <b>{c.chunk_id}</b> • score: <b>{Number(c.score || 0).toFixed(3)}</b>
                </div>
                <div className="muted" style={{ marginTop: 6 }}>
                  {c.snippet}
                </div>
              </div>
            ))
          ) : (
            <div className="muted">No citations yet. Upload docs and ask a question.</div>
          )}
        </div>
      </div>

      {modal ? (
        <Modal
          title={`Provenance: ${modal.title}`}
          onClose={() => setModal(null)}
        >
          <div className="muted">
            chunk_id: <b>{modal.citation.chunk_id}</b>
            {" • "}
            doc_id: <b>{modal.citation.doc_id}</b>
          </div>
          <div className="muted" style={{ marginTop: 6 }}>
            start_char: <b>{String(modal.citation.start_char ?? "—")}</b>
            {" • "}
            end_char: <b>{String(modal.citation.end_char ?? "—")}</b>
          </div>
          <div style={{ height: 12 }} />
          <div className="panel" style={{ padding: 12 }}>
            {modal.citation.snippet}
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

