"use client";

import { use, useCallback, useEffect, useRef, useState } from "react";
import AppShell from "@/components/AppShell";
import { api, peso, type Client, type Entry, type Summary } from "@/lib/api";

function ClientInner({ id }: { id: string }) {
  const [client, setClient] = useState<Client | null>(null);
  const [ledger, setLedger] = useState<Entry[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [period, setPeriod] = useState<"week" | "month">("month");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const [c, l, s] = await Promise.all([
        api.get<Client>(`/clients/${id}`),
        api.get<Entry[]>(`/clients/${id}/ledger`),
        api.get<Summary>(`/clients/${id}/summary?period=${period}`),
      ]);
      setClient(c);
      setLedger(l);
      setSummary(s);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id, period]);

  useEffect(() => {
    load();
  }, [load]);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setMsg("");
    setError("");
    try {
      for (const f of Array.from(files)) await api.upload(`/clients/${id}/documents`, f);
      setMsg(`${files.length} document${files.length > 1 ? "s" : ""} uploaded. They'll appear in the review queue once read.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function download(format: "xlsx" | "csv") {
    try {
      const blob = await api.blob(`/clients/${id}/export?format=${format}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${client?.name ?? "client"} ledger.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!client) return <div className="card empty">{error || "Loading…"}</div>;
  const uploadLink = typeof window !== "undefined" ? `${window.location.origin}/upload/${client.upload_token}` : "";

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <h1>{client.name}</h1>
          <p className="muted" style={{ margin: "4px 0 0" }}>{client.industry || "No industry set"}</p>
        </div>
        <div className="row">
          <input
            ref={fileRef}
            type="file"
            multiple
            accept="image/*,application/pdf,text/plain"
            onChange={(e) => upload(e.target.files)}
            style={{ display: "none" }}
            id="upload"
          />
          <label htmlFor="upload" className="btn primary" style={{ margin: 0, fontSize: 15 }}>
            Upload documents
          </label>
          <button className="btn" onClick={() => download("xlsx")}>Export Excel</button>
          <button className="btn" onClick={() => download("csv")}>Export CSV</button>
        </div>
      </div>
      {msg && <div className="card small">{msg}</div>}
      {error && <div className="error">{error}</div>}

      <div className="grid">
        <div className="card stack">
          <h2 style={{ fontSize: 16 }}>How the owner sends documents</h2>
          <div className="small">
            <strong>Messenger:</strong>{" "}
            {client.messenger_linked ? (
              <span className="badge">Linked</span>
            ) : (
              <>send this code to your Page: <span className="code">{client.link_code}</span></>
            )}
          </div>
          <div className="small">
            <strong>Upload link:</strong>{" "}
            <button className="btn" style={{ minHeight: 32, padding: "0 10px" }} onClick={() => navigator.clipboard?.writeText(uploadLink)}>
              Copy link
            </button>
          </div>
        </div>
        {summary && (
          <div className="card stack">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h2 style={{ fontSize: 16 }}>This {period}</h2>
              <select aria-label="Summary period" value={period} onChange={(e) => setPeriod(e.target.value as "week" | "month")} style={{ width: 120 }}>
                <option value="week">Week</option>
                <option value="month">Month</option>
              </select>
            </div>
            <div className="two">
              <div><div className="small muted">Sales</div><strong>{peso(summary.sales)}</strong></div>
              <div><div className="small muted">Expenses</div><strong>{peso(summary.expenses)}</strong></div>
              <div><div className="small muted">Est. profit</div><strong>{peso(summary.estimated_profit)}</strong></div>
              <div><div className="small muted">Pending review</div><strong>{summary.pending_review}</strong></div>
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <h2 style={{ fontSize: 16, marginBottom: 12 }}>Ledger (approved entries)</h2>
        {ledger.length === 0 ? (
          <p className="muted">No approved entries yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Type</th>
                  <th>Counterparty</th>
                  <th>Account</th>
                  <th className="num">Amount</th>
                </tr>
              </thead>
              <tbody>
                {ledger.map((e) => (
                  <tr key={e.id}>
                    <td>{e.date}</td>
                    <td>{e.kind}</td>
                    <td>{e.counterparty || "—"}</td>
                    <td>{e.account_name}</td>
                    <td className="num">{peso(e.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ClientPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AppShell>
      <ClientInner id={id} />
    </AppShell>
  );
}
