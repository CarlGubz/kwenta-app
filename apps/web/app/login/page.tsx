"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ firm_name: "", full_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = mode === "login" ? { email: form.email, password: form.password } : form;
      const { token } = await api.post<{ token: string }>(`/auth/${mode}`, body);
      setToken(token);
      router.replace("/review");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center-page">
      <form className="card stack" onSubmit={submit}>
        <h1 style={{ fontSize: 26 }}>Kuwenta</h1>
        <p className="muted" style={{ margin: 0 }}>
          {mode === "login" ? "Sign in to your firm's review queue." : "Create your firm's workspace."}
        </p>
        {mode === "register" && (
          <>
            <div>
              <label htmlFor="firm">Firm or practice name</label>
              <input id="firm" required value={form.firm_name} onChange={set("firm_name")} />
            </div>
            <div>
              <label htmlFor="name">Your name</label>
              <input id="name" required value={form.full_name} onChange={set("full_name")} />
            </div>
          </>
        )}
        <div>
          <label htmlFor="email">Email</label>
          <input id="email" type="email" required autoComplete="email" value={form.email} onChange={set("email")} />
        </div>
        <div>
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            required
            minLength={mode === "register" ? 10 : undefined}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={form.password}
            onChange={set("password")}
          />
        </div>
        {error && <div className="error">{error}</div>}
        <button className="btn primary" disabled={busy}>
          {mode === "login" ? "Sign in" : "Create workspace"}
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
        >
          {mode === "login" ? "New firm? Create a workspace" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
