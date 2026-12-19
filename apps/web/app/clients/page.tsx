"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { api, type Client } from "@/lib/api";

function ClientsInner() {
  const [clients, setClients] = useState<Client[] | null>(null);
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("");
  const [error, setError] = useState("");

  const load = () => api.get<Client[]>("/clients").then(setClients).catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api.post("/clients", { name, industry });
      setName("");
      setIndustry("");
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <div className="page-head">
        <h1>Clients</h1>
      </div>
      <form className="card row" onSubmit={add} style={{ marginBottom: 20, alignItems: "flex-end" }}>
        <div style={{ flex: "2 1 220px" }}>
          <label htmlFor="cname">Business name</label>
          <input id="cname" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div style={{ flex: "1 1 160px" }}>
          <label htmlFor="cind">Industry</label>
          <input id="cind" placeholder="e.g. Retail" value={industry} onChange={(e) => setIndustry(e.target.value)} />
        </div>
        <button className="btn primary">Add client</button>
      </form>
      {error && <div className="error">{error}</div>}
      {clients === null ? (
        <div className="card empty">Loading…</div>
      ) : clients.length === 0 ? (
        <div className="card empty">Add your first client business above.</div>
      ) : (
        <div className="grid">
          {clients.map((c) => (
            <Link key={c.id} href={`/clients/${c.id}`} className="card stack" style={{ textDecoration: "none", color: "inherit" }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: 17 }}>{c.name}</strong>
                {c.pending_review > 0 && <span className="badge warn">{c.pending_review} to review</span>}
              </div>
              <span className="small muted">{c.industry || "—"}</span>
              <span className="small">
                Messenger: {c.messenger_linked ? <span className="badge">Linked</span> : <span className="code">{c.link_code}</span>}
              </span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}

export default function ClientsPage() {
  return (
    <AppShell>
      <ClientsInner />
    </AppShell>
  );
}
