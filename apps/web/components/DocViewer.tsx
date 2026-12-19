"use client";

import { useEffect, useState } from "react";
import { api, type DocumentDetail } from "@/lib/api";

/** Shows the original document next to the drafted entry. Fetches with the auth header. */
export default function DocViewer({ documentId }: { documentId: string | null }) {
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;
    setDoc(null);
    setUrl(null);
    setText(null);
    setError("");
    if (!documentId) return;
    (async () => {
      try {
        const d = await api.get<DocumentDetail>(`/documents/${documentId}`);
        if (cancelled) return;
        setDoc(d);
        const blob = await api.blob(`/documents/${documentId}/file`);
        if (cancelled) return;
        if (d.mime.startsWith("text/")) setText(await blob.text());
        else {
          objectUrl = URL.createObjectURL(blob);
          setUrl(objectUrl);
        }
      } catch (e) {
        if (!cancelled) setError((e as Error).message);
      }
    })();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId]);

  if (!documentId) return <div className="doc-view empty">No source document</div>;
  if (error) return <div className="doc-view"><div className="error">{error}</div></div>;
  if (!doc) return <div className="doc-view empty">Loading document…</div>;

  return (
    <div className="doc-view">
      <div className="row small muted" style={{ marginBottom: 8 }}>
        <span>{doc.filename || "document"}</span>
        {doc.doc_type && <span className="badge">{doc.doc_type.replace("_", " ")}</span>}
      </div>
      {text !== null && <pre>{text}</pre>}
      {url && doc.mime.startsWith("image/") && <img src={url} alt="Original document" />}
      {url && doc.mime === "application/pdf" && <iframe src={url} title="Original PDF" />}
      {doc.extraction && (
        <p className="small muted" style={{ marginBottom: 0 }}>
          Read by {doc.extraction.pipeline.ocr} · structured by {doc.extraction.pipeline.structuring}
        </p>
      )}
    </div>
  );
}
