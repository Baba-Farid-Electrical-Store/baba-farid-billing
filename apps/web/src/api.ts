const BASE: string = import.meta.env.VITE_API_URL ?? "/api";

export type User = { id: number; username: string; role: "owner" | "staff" };
type Tokens = { access_token: string; refresh_token: string; user: User };
export type Customer = { id: number; name: string; phone: string | null; vat: string | null; street: string | null; city: string | null; zip: string | null; state?: string | null; country?: string | null };
export type NewCust = { name: string; phone?: string; gstin?: string; street?: string; city?: string; zip?: string; state?: string; country?: string };
export type Country = { code: string; name: string };
export type GeoState = { code: string | null; name: string };
export type GstInfo = {
  gstin: string; state_code: string; state: string; country: string; source: "provider" | "gstin";
  legal_name: string | null; trade_name: string | null; street: string | null; city: string | null; zip: string | null; status: string | null; warnings: string[];
};
export type Extras = { invoice_date?: string; ref?: string; note?: string };
export type Suggestion = { code: string; label: string };
export type Lookup = {
  status: "ready" | "needs_input"; code: string; name: string | null; image: string | null; odoo_id: number | null;
  price: number | null; hsn: string | null; gst: number | null; gst_hint: number | null; needs_input: string[]; warnings: string[];
};
export type Hsn = { code: string; label: string; source: "odoo" | "common"; uses: number | null };
export type OdooProduct = { id: number; code: string | null; name: string; price: number; hsn: string | null; gst: number | null };
export type LineIn = { product_id: number; quantity: number; price_unit: number; serial_numbers: string[] };
export type InvoiceLine = { name: string; quantity: number; price_unit: number; price_total: number };
export type Invoice = {
  id: number; name: string | null; state: string | null; partner: { id: number | null; name: string | null };
  invoice_date: string | null; amount_total: number; payment_state: string | null;
  amount_untaxed?: number; amount_tax?: number; ref?: string | null; note?: string | null; customer_gstin?: string | null; customer_address?: string | null; lines?: InvoiceLine[]; warnings?: string[];
};

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

let tokens: Tokens | null = JSON.parse(localStorage.getItem("bf_auth") || "null");
const listeners = new Set<() => void>();
export const getUser = () => tokens?.user ?? null;
export const onAuth = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
function save(t: Tokens | null) {
  tokens = t;
  try {
    if (t) localStorage.setItem("bf_auth", JSON.stringify(t)); else localStorage.removeItem("bf_auth");
  } catch { /* private mode */ }
  listeners.forEach((f) => f());
}

// One refresh at a time: refresh tokens rotate, so a parallel second call would look like token reuse.
let refreshing: Promise<boolean> | null = null;
function refresh(): Promise<boolean> {
  if (!tokens) return Promise.resolve(false);
  refreshing ??= (async () => {
    try {
      const r = await fetch(BASE + "/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: tokens!.refresh_token }) });
      if (!r.ok) { save(null); return false; }
      save(await r.json()); return true;
    } catch { return false; } finally { refreshing = null; }
  })();
  return refreshing;
}

async function req(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (tokens) headers.set("Authorization", "Bearer " + tokens.access_token);
  let r: Response;
  try { r = await fetch(BASE + path, { ...init, headers }); }
  catch { throw new ApiError(0, "network", "Can't reach the server. Check your connection and try again."); }
  if (r.status === 401 && retry && tokens && !path.startsWith("/auth/login") && (await refresh())) return req(path, init, false);
  if (!r.ok) {
    let e: { error?: { code?: string; message?: string } } = {};
    try { e = await r.json(); } catch { /* not json */ }
    throw new ApiError(r.status, e.error?.code ?? "error", e.error?.message ?? "Something went wrong");
  }
  return r;
}
const json = async <T,>(path: string, init?: RequestInit) => (await req(path, init)).json() as Promise<T>;
const post = <T,>(path: string, body: unknown, headers?: Record<string, string>) =>
  json<T>(path, { method: "POST", body: JSON.stringify(body), headers });

export const api = {
  async login(username: string, password: string) { save(await post<Tokens>("/auth/login", { username, password })); },
  async logout() {
    const t = tokens; save(null);
    if (t) fetch(BASE + "/auth/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: t.refresh_token }) }).catch(() => {});
  },
  customers: (q: string) => json<Customer[]>(`/customers?q=${encodeURIComponent(q)}`),
  newCustomer: (c: NewCust) => post<Customer>("/customers", { name: c.name, phone: c.phone || null, gstin: c.gstin || null, street: c.street || null, city: c.city || null, zip: c.zip || null, state: c.state || null, country: c.country || "IN" }),
  countries: () => json<Country[]>("/customers/countries"),
  states: (country: string) => json<GeoState[]>(`/customers/states?country=${encodeURIComponent(country)}`),
  gst: (gstin: string) => json<GstInfo>(`/customers/gst/${encodeURIComponent(gstin)}`),
  suggest: (q: string) => json<Suggestion[]>(`/products/suggest?q=${encodeURIComponent(q)}`),
  hsn: (q: string) => json<Hsn[]>(`/products/hsn?q=${encodeURIComponent(q)}`),
  product: (code: string) => json<Lookup>(`/products/${encodeURIComponent(code)}`),
  createProduct: (b: { code: string; name: string; price: number; hsn: string; gst: number }) => post<OdooProduct>("/products", b),
  patchProduct: (id: number, b: { price?: number; hsn?: string; gst?: number }) => json<OdooProduct>(`/products/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  createInvoice: (b: { partner_id: number; lines: LineIn[]; confirm: boolean } & Extras, key: string) => post<Invoice>("/invoices", b, { "Idempotency-Key": key }),
  invoices: (q: string, offset = 0) => json<Invoice[]>(`/invoices?limit=20&offset=${offset}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  invoice: (id: number) => json<Invoice>(`/invoices/${id}`),
  confirm: (id: number) => post<Invoice>(`/invoices/${id}/confirm`, {}),
  async remove(id: number) { await req(`/invoices/${id}`, { method: "DELETE" }); },
  async pdf(id: number) { return (await req(`/invoices/${id}/pdf`)).blob(); },
};
