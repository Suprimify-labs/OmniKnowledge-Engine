import React, { useEffect, useMemo, useState } from "react";
import { deleteDocument, getDocument, listDocuments, uploadDocuments } from "../api.js";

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

export default function DocumentManager() {
  const [docs, setDocs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [files, setFiles] = useState([]);
  const [tagsText, setTagsText] = useState("tech,docs");
  const [modal, setModal] = useState(null);

  const tags = useMemo(
    () =>
      tagsText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean),
    [tagsText]
  );

  async function refresh() {
    setError(null);
    try {
      const data = await listDocuments();
      setDocs(data);
    } catch (e) {
      setError(String(e?.message || e));
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function onUpload() {
    if (!files?.length) return;
    setBusy(true);
    setError(null);
    try {
      await uploadDocuments(files, tags);
      setFiles([]);
      await refresh();
    } catch (e) {
      setError(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(docId) {
    if (!confirm("Delete this document?")) return;
    setBusy(true);
    setError(null);
    try {
      await deleteDocument(docId);
      await refresh();
    } catch (e) {
      setError(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  async function onView(docId) {
    setBusy(true);
    setError(null);
    try {
      const data = await getDocument(docId);
      setModal(data);
    } catch (e) {
      setError(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid two">
      <div className="panel">
        <b>Upload documents</b>
        <div className="muted" style={{ marginTop: 6 }}>
          PDFs/HTML/Text are extracted, chunked, embedded, indexed, and added to the knowledge graph.
        </div>
        <div style={{ height: 10 }} />

        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <input
            type="file"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
          />
          <input
            value={tagsText}
            onChange={(e) => setTagsText(e.target.value)}
            placeholder="tags (comma-separated)"
          />
          <div className="row">
            <button className="btn primary" disabled={busy || !files.length} onClick={onUpload}>
              Upload
            </button>
            <button className="btn" disabled={busy} onClick={refresh}>
              Refresh
            </button>
          </div>
          {error ? <div className="muted">Error: {error}</div> : null}
        </div>
      </div>

      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <b>Documents</b>
          <div className="muted">{docs.length} total</div>
        </div>
        <div style={{ height: 10 }} />

        <table className="table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Tags</th>
              <th style={{ width: 180 }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.doc_id}>
                <td>
                  <b>{d.title || d.filename}</b>
                  <div className="muted">{d.doc_id}</div>
                </td>
                <td className="muted">{(d.tags || []).join(", ") || "—"}</td>
                <td>
                  <div className="row">
                    <button className="btn" disabled={busy} onClick={() => onView(d.doc_id)}>
                      View
                    </button>
                    <button className="btn danger" disabled={busy} onClick={() => onDelete(d.doc_id)}>
                      Delete
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {!docs.length ? (
              <tr>
                <td colSpan={3} className="muted">
                  No documents uploaded yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      {modal ? (
        <Modal title={`Document: ${modal.document?.title || modal.document?.filename}`} onClose={() => setModal(null)}>
          <div className="muted">
            doc_id: <b>{modal.document?.doc_id}</b>
          </div>
          <div className="muted" style={{ marginTop: 6 }}>
            chunks: <b>{modal.chunks?.length || 0}</b>
          </div>
          <div style={{ height: 12 }} />
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(modal.chunks || []).slice(0, 30).map((c) => (
              <div key={c.chunk_id} className="panel" style={{ padding: 12 }}>
                <div className="muted">
                  <b>{c.chunk_id}</b>{" "}
                  {c.section ? `• ${c.section}` : ""}{" "}
                  {c.start_char != null && c.end_char != null ? `• ${c.start_char}-${c.end_char}` : ""}
                </div>
                <div style={{ height: 8 }} />
                <div style={{ whiteSpace: "pre-wrap" }}>{c.text.slice(0, 900)}{c.text.length > 900 ? "…" : ""}</div>
              </div>
            ))}
            {(modal.chunks || []).length > 30 ? (
              <div className="muted">Showing first 30 chunks.</div>
            ) : null}
          </div>
        </Modal>
      ) : null}
    </div>
  );
}

