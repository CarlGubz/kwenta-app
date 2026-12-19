export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const TOKEN_KEY = "kuwenta_token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}, auth = true): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (auth && token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (res.status === 401 && auth) {
    setToken(null);
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg =
        typeof body.detail === "string"
          ? body.detail
          : Array.isArray(body.detail)
            ? body.detail.map((d: { loc?: string[]; msg?: string }) => `${d.loc?.at(-1) ?? ""}: ${d.msg ?? ""}`).join("; ")
            : JSON.stringify(body.detail);
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("application/json") ? res.json() : res.blob()) as Promise<T>;
}

export const api = {
  get: <T>(p: string) => request<T>(p),
  post: <T>(p: string, body?: unknown) =>
    request<T>(p, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(p: string, body: unknown) => request<T>(p, { method: "PATCH", body: JSON.stringify(body) }),
  upload: <T>(p: string, file: File, auth = true) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<T>(p, { method: "POST", body: fd }, auth);
  },
  blob: (p: string) => request<Blob>(p),
  publicGet: <T>(p: string) => request<T>(p, {}, false),
};

// ---------- types (mirror apps/api/kuwenta/schemas.py)

export type Account = { id: string; code: string; name: string; type: string };

export type Client = {
  id: string;
  name: string;
  industry: string;
  tin: string | null;
  link_code: string;
  upload_token: string;
  messenger_linked: boolean;
  pending_review: number;
  created_at: string;
};

export type Line = { item: string; qty: string | null; unit_price: string | null; amount: string };

export type Entry = {
  id: string;
  client_id: string;
  client_name: string;
  document_id: string | null;
  kind: "expense" | "sale";
  date: string | null;
  counterparty: string;
  description: string;
  amount: string;
  vat_amount: string | null;
  account_id: string | null;
  account_name: string | null;
  payment_method: string | null;
  confidence: number;
  status: string;
  reject_reason: string | null;
  field_confidence: Record<string, number>;
  flags: string[];
  lines: Line[];
  created_at: string;
};

export type DocumentDetail = {
  id: string;
  mime: string;
  filename: string;
  status: string;
  doc_type: string | null;
  error: string | null;
  extraction: { pipeline: Record<string, string>; ocr_text: string; flags: string[] } | null;
};

export type Summary = {
  period_start: string;
  period_end: string;
  sales: string;
  expenses: string;
  estimated_profit: string;
  approved_entries: number;
  pending_review: number;
  top_expenses: { account: string; amount: string }[];
};

export type Me = { id: string; email: string; full_name: string; role: string; firm_name: string };

export const peso = (v: string | number | null | undefined) =>
  v === null || v === undefined || v === ""
    ? "—"
    : "₱" + Number(v).toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const FLAG_LABELS: Record<string, string> = {
  missing_total: "No total found",
  items_do_not_sum_to_total: "Items don't add up to the total",
  non_positive_total: "Total is zero or negative",
  vat_looks_wrong: "VAT looks wrong",
  missing_date: "No date found",
  future_date: "Date is in the future",
  date_over_a_year_old: "Date is over a year old",
  missing_vendor: "No vendor found",
  low_ocr_quality: "Photo is hard to read",
  possible_duplicate: "Possible duplicate",
};
