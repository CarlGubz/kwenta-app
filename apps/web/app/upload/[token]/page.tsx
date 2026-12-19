"use client";

import { use, useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Owner-facing upload page. No login: the link itself is the secret. */
export default function OwnerUpload({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const [info, setInfo] = useState<{ business_name: string; firm_name: string } | null>(null);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .publicGet<{ business_name: string; firm_name: string }>(`/public/upload/${token}`)
      .then(setInfo)
      .catch(() => setError("This upload link isn't valid. Please ask your accountant for a new one."));
  }, [token]);

  async function send(files: FileList | null) {
    if (!files?.length) return;
    setBusy(true);
    setError("");
    try {
      for (const f of Array.from(files)) await api.upload(`/public/upload/${token}`, f, false);
      setSent((n) => n + files.length);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center-page">
      <div className="card stack">
        <h1 style={{ fontSize: 24 }}>Send your records</h1>
        {info ? (
          <>
            <p className="muted" style={{ margin: 0 }}>
              For <strong>{info.business_name}</strong>. {info.firm_name} will review them.
            </p>
            <label htmlFor="files" className="btn primary" style={{ justifyContent: "center", minHeight: 56, fontSize: 16, margin: 0 }}>
              {busy ? "Sending…" : "Take or choose photos"}
            </label>
            <input
              id="files"
              type="file"
              accept="image/*,application/pdf"
              capture="environment"
              multiple
              style={{ display: "none" }}
              onChange={(e) => send(e.target.files)}
            />
            <p className="small muted" style={{ margin: 0 }}>
              Receipts, supplier invoices, or a page of your sales notebook. One photo per document works best.
            </p>
            {sent > 0 && <div className="card small">Salamat! {sent} received.</div>}
          </>
        ) : (
          !error && <p className="muted">Loading…</p>
        )}
        {error && <div className="error">{error}</div>}
      </div>
    </div>
  );
}
