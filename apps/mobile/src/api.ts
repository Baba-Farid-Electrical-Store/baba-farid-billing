import * as SecureStore from "expo-secure-store";
import * as Crypto from "expo-crypto";
import { File, Paths } from "expo-file-system";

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

const KEY_AUTH = "bf_auth", KEY_SERVER = "bf_server";
const DEFAULT_SERVER = (process.env.EXPO_PUBLIC_API_URL ?? "").replace(/\/+$/, "");
let base = DEFAULT_SERVER;
let tokens: Tokens | null = null;
const listeners = new Set<() => void>();
export const getUser = () => tokens?.user ?? null;
export const getServer = () => base;
export const onAuth = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };

async function save(t: Tokens | null) {
  tokens = t;
  try { t ? await SecureStore.setItemAsync(KEY_AUTH, JSON.stringify(t)) : await SecureStore.deleteItemAsync(KEY_AUTH); } catch { /* keystore unavailable: stay signed in for this run only */ }
  listeners.forEach((f) => f());
}

/** Load the saved session and server address once at startup. */
export async function restore(): Promise<void> {
  try {
    const srv = await SecureStore.getItemAsync(KEY_SERVER);
    if (srv) base = srv;
    const raw = await SecureStore.getItemAsync(KEY_AUTH);
    tokens = raw ? (JSON.parse(raw) as Tokens) : null;
  } catch { tokens = null; }
  listeners.forEach((f) => f());
}

export function normalizeServer(v: string): string {
  let u = v.trim().replace(/\/+$/, "");
  if (u && !/^https?:\/\//i.test(u)) u = "https://" + u;
  return u;
}
export async function setServer(v: string) {
  base = normalizeServer(v);
  try { await SecureStore.setItemAsync(KEY_SERVER, base); } catch { /* ignore */ }
}

// One refresh at a time: refresh tokens rotate, so a parallel second call would look like token reuse.
let refreshing: Promise<boolean> | null = null;
function refresh(): Promise<boolean> {
  if (!tokens) return Promise.resolve(false);
  refreshing ??= (async () => {
    try {
      const r = await fetch(base + "/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: tokens!.refresh_token }) });
      if (r.status === 401 || r.status === 403) { await save(null); return false; } // really revoked
      if (!r.ok) return false; // server hiccup: keep the session
      await save(await r.json()); return true;
    } catch { return false; } finally { refreshing = null; }
  })();
  return refreshing;
}

async function req(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  if (!base) throw new ApiError(0, "no_server", "Set the server address first (Sign in screen, Server).");
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (tokens) headers.set("Authorization", "Bearer " + tokens.access_token);
  let r: Response;
  try { r = await fetch(base + path, { ...init, headers }); }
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

export const uuid = () => Crypto.randomUUID();

export const api = {
  async login(username: string, password: string) { await save(await post<Tokens>("/auth/login", { username, password })); },
  async logout() {
    const t = tokens; await save(null);
    if (t && base) fetch(base + "/auth/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: t.refresh_token }) }).catch(() => {});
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
  /** Downloads the bill PDF to the app cache and returns its file URI (ready to share / open). */
  async pdf(id: number, name: string): Promise<string> {
    await req("/auth/me"); // makes sure the access token is fresh before the raw download
    const dest = new File(Paths.cache, name.replace(/[^\w.-]+/g, "-") + ".pdf");
    if (dest.exists) dest.delete();
    const f = await File.downloadFileAsync(`${base}/invoices/${id}/pdf`, dest, { headers: { Authorization: "Bearer " + tokens!.access_token } });
    return f.uri;
  },
};
