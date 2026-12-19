"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import AppShell from "@/components/AppShell";
import DocViewer from "@/components/DocViewer";
import { api, FLAG_LABELS, peso, type Account, type Client, type Entry } from "@/lib/api";

type Draft = {
  kind: string;
  date: string;
  counterparty: string;
  description: string;
  amount: string;
  vat_amount: string;
  account_id: string;
  payment_method: string;
};

const LOW = 0.85;

function toDraft(e: Entry): Draft {
  return {
    kind: e.kind,
    date: e.date ?? "",
    counterparty: e.counterparty,
    description: e.description,
    amount: e.amount,
    vat_amount: e.vat_amount ?? "",
    account_id: e.account_id ?? "",
    payment_method: e.payment_method ?? "",
  };
}

function ReviewInner() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [clientFilter, setClientFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const q = clientFilter ? `?client_id=${encodeURIComponent(clientFilter)}` : "";
      const list = await api.get<Entry[]>(`/review-queue${q}`);
      setEntries(list);
      setSelectedId((cur) => (cur && list.some((e) => e.id === cur) ? cur : list[0]?.id ?? null));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [clientFilter]);

  useEffect(() => {
    api.get<Account[]>("/accounts").then(setAccounts);
    api.get<Client[]>("/clients").then(setClients);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const selected = useMemo(() => entries.find((e) => e.id === selectedId) ?? null, [entries, selectedId]);
  useEffect(() => {
    setDraft(selected ? toDraft(selected) : null);
    setError("");
  }, [selected]);

  const fc = selected?.field_confidence ?? {};
  const low = (f: string) => (fc[f] !== undefined && fc[f] < LOW ? "low" : "");

  function changedFields(): Record<string, unknown> {
    if (!selected || !draft) return {};
    const orig = toDraft(selected);
    const out: Record<string, unknown> = {};
    (Object.keys(draft) as (keyof Draft)[]).forEach((k) => {
      if (draft[k] !== orig[k]) out[k] = draft[k] === "" ? null : draft[k];
    });
    return out;
  }

  async function act(kind: "approve" | "reject") {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      const changes = changedFields();
      if (kind === "approve" && Object.keys(changes).length) await api.patch(`/entries/${selected.id}`, changes);
      if (kind === "approve") await api.post(`/entries/${selected.id}/approve`);
      else {
        const reason = window.prompt("Reason for rejecting (optional):") ?? "";
        await api.post(`/entries/${selected.id}/reject`, { reason });
      }
      const idx = entries.findIndex((e) => e.id === selected.id);
      const next = entries[idx + 1] ?? entries[idx - 1] ?? null;
      setEntries(entries.filter((e) => e.id !== selected.id));
      setSelectedId(next?.id ?? null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const set = (k: keyof Draft) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    draft && setDraft({ ...draft, [k]: e.target.value });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Review queue</h1>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            Least confident first. Nothing reaches a ledger until you approve it.
          </p>
        </div>
        <div className="row">
          <select
            aria-label="Filter by client"
            value={clientFilter}
            onChange={(e) => setClientFilter(e.target.value)}
            style={{ width: 240 }}
          >
            <option value="">All clients</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button className="btn" onClick={load}>
            Refresh
          </button>
        </div>
      </div>

      {loading && entries.length === 0 ? (
        <div className="card empty">Loading…</div>
      ) : entries.length === 0 ? (
        <div className="card empty">
          <h2 style={{ fontSize: 20, color: "var(--ink)" }}>All caught up</h2>
          <p>New documents from your clients will show up here once they're read.</p>
        </div>
      ) : (
        <div className="review">
          <div className="queue" role="list" aria-label="Entries to review">
            {entries.map((e) => (
              <button
                key={e.id}
                role="listitem"
                className={e.id === selectedId ? "active" : ""}
                onClick={() => setSelectedId(e.id)}
              >
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <strong>{e.counterparty || (e.kind === "sale" ? "Sales record" : "Unknown vendor")}</strong>
                  <span>{peso(e.amount)}</span>
                </div>
                <div className="row small muted" style={{ justifyContent: "space-between" }}>
                  <span>{e.client_name}</span>
                  <span className={`badge ${e.confidence < 0.5 ? "danger" : e.confidence < LOW ? "warn" : ""}`}>
                    {Math.round(e.confidence * 100)}%
                  </span>
                </div>
              </button>
            ))}
          </div>

          {selected && draft && (
            <div className="detail">
              <DocViewer documentId={selected.document_id} />
              <div className="form card stack">
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <h2 style={{ fontSize: 18 }}>{selected.client_name}</h2>
                  <span className="small muted">Highlighted fields need a closer look</span>
                </div>
                {selected.flags.length > 0 && (
                  <div className="row">
                    {selected.flags.map((f) => (
                      <span key={f} className={`badge ${f === "possible_duplicate" ? "danger" : "warn"}`}>
                        {FLAG_LABELS[f] ?? f}
                      </span>
                    ))}
                  </div>
                )}
                <div className="two">
                  <div>
                    <label htmlFor="kind">Type</label>
                    <select id="kind" value={draft.kind} onChange={set("kind")}>
                      <option value="expense">Expense</option>
                      <option value="sale">Sale</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="date">Date</label>
                    <input id="date" type="date" className={low("date")} value={draft.date} onChange={set("date")} />
                  </div>
                </div>
                <div>
                  <label htmlFor="cp">{draft.kind === "sale" ? "Customer (optional)" : "Vendor"}</label>
                  <input id="cp" className={low("vendor")} value={draft.counterparty} onChange={set("counterparty")} />
                </div>
                <div>
                  <label htmlFor="desc">Description</label>
                  <input id="desc" value={draft.description} onChange={set("description")} />
                </div>
                <div className="two">
                  <div>
                    <label htmlFor="amt">Amount (₱)</label>
                    <input id="amt" inputMode="decimal" className={low("total")} value={draft.amount} onChange={set("amount")} />
                  </div>
                  <div>
                    <label htmlFor="vat">VAT (₱)</label>
                    <input id="vat" inputMode="decimal" value={draft.vat_amount} onChange={set("vat_amount")} />
                  </div>
                </div>
                <div className="two">
                  <div>
                    <label htmlFor="acct">Account</label>
                    <select id="acct" className={low("account")} value={draft.account_id} onChange={set("account_id")}>
                      <option value="">Choose…</option>
                      {accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.code} {a.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="pay">Payment</label>
                    <select id="pay" value={draft.payment_method} onChange={set("payment_method")}>
                      <option value="">Unknown</option>
                      {["cash", "gcash", "maya", "card", "bank_transfer", "credit"].map((p) => (
                        <option key={p} value={p}>
                          {p.replace("_", " ")}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                {selected.lines.length > 0 && (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Item</th>
                          <th className="num">Qty</th>
                          <th className="num">Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selected.lines.map((l, i) => (
                          <tr key={i}>
                            <td>{l.item}</td>
                            <td className="num">{l.qty ? Number(l.qty) : ""}</td>
                            <td className="num">{peso(l.amount)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {error && <div className="error">{error}</div>}
                <div className="row">
                  <button className="btn primary" disabled={busy} onClick={() => act("approve")}>
                    {Object.keys(changedFields()).length ? "Save & approve" : "Approve"}
                  </button>
                  <button className="btn danger" disabled={busy} onClick={() => act("reject")}>
                    Reject
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}

export default function ReviewPage() {
  return (
    <AppShell>
      <ReviewInner />
    </AppShell>
  );
}
