import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { api, ApiError, getUser, onAuth, type Country, type Customer, type GeoState, type Hsn, type Invoice, type LineIn, type Lookup, type Suggestion } from "./api";

const inr = (n: number | null | undefined) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(n ?? 0);
const addr = (c: { street?: string | null; city?: string | null; zip?: string | null; state?: string | null }) => [c.street, c.city, c.state, c.zip].filter(Boolean).join(", ");
const today = () => new Date().toLocaleDateString("en-CA");
const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
function makeIdempotencyKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") crypto.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

const P: Record<string, string> = {
  plus: "M12 5v14M5 12h14", list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01", out: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  x: "M18 6 6 18M6 6l12 12", scan: "M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 12h10",
  alert: "M12 8v4M12 16h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z", user: "M20 21a8 8 0 0 0-16 0M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  back: "m15 18-6-6 6-6", file: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6",
};
const Icon = ({ n }: { n: string }) => <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={P[n]} /></svg>;
const Err = ({ children }: { children?: ReactNode }) => (children ? <p className="err" role="alert"><Icon n="alert" />{children}</p> : null);

function useHash() {
  const [h, setH] = useState(location.hash || "#/new");
  useEffect(() => { const f = () => setH(location.hash || "#/new"); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  return h;
}
function useDebounced<T>(v: T, ms = 300) {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

export default function App() {
  const user = useSyncExternalStore(onAuth, getUser);
  const hash = useHash();
  if (!user) return <Login />;
  const route = hash.split("/");
  return (
    <div className="app">
      <a className="skip" href="#main">Skip to content</a>
      <header className="top">
        <img src="/logo.png" alt="" />
        <div className="grow"><b>Baba Farid Electrical Store</b><small>Billing · {user.username}</small></div>
      </header>
      <main id="main">
        {route[1] === "bills" && route[2] ? <BillDetail id={Number(route[2])} owner={user.role === "owner"} />
          : route[1] === "bills" ? <Bills /> : route[1] === "me" ? <Account name={user.username} role={user.role} /> : <NewBill />}
      </main>
      <div className="tabs"><nav aria-label="Main">
        {([["new", "New bill", "plus"], ["bills", "Bills", "list"], ["me", "Account", "user"]] as const).map(([k, l, i]) => (
          <a key={k} href={`#/${k}`} aria-current={(route[1] || "new") === k ? "page" : undefined}><Icon n={i} />{l}</a>
        ))}
      </nav></div>
    </div>
  );
}

function Login() {
  const [u, setU] = useState(""), [p, setP] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const go = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { await api.login(u.trim(), p); } catch (x) { setErr(msg(x)); } finally { setBusy(false); }
  };
  return (
    <div className="login"><form className="card" onSubmit={go}>
      <img src="/logo.png" alt="Baba Farid Electrical Store logo" />
      <h1>Baba Farid Electrical Store</h1><p className="sub">Sign in to start billing</p>
      <label className="f">Username<input value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" autoCapitalize="none" required aria-invalid={!!err} /></label>
      <label className="f">Password<input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required aria-invalid={!!err} /></label>
      <Err>{err}</Err>
      <button className="btn primary block" disabled={busy || !u || !p}>{busy ? "Signing in…" : "Sign in"}</button>
    </form></div>
  );
}

function Account({ name, role }: { name: string; role: string }) {
  return (
    <>
      <h1>Account</h1>
      <div className="card"><div className="row between"><b>{name}</b><span className="pill">{role}</span></div>
        <button className="btn danger block" onClick={() => api.logout()}><Icon n="out" />Sign out</button></div>
    </>
  );
}

/* ---------------------------------------------------------------- new bill */
type Line = LineIn & { name: string };

function NewBill() {
  const [cust, setCust] = useState<Customer | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [adding, setAdding] = useState(false), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [done, setDone] = useState<Invoice | null>(null);
  const [date, setDate] = useState(""), [ref, setRef] = useState(""), [note, setNote] = useState("");
  const key = useRef(makeIdempotencyKey()); // same key on retry = never a duplicate bill
  const total = lines.reduce((s, l) => s + l.price_unit * l.quantity, 0);

  const submit = async (confirm: boolean) => {
    if (!cust) return;
    setBusy(true); setErr("");
    try {
      setDone(await api.createInvoice({ partner_id: cust.id, confirm, lines: lines.map(({ name: _n, ...l }) => l), invoice_date: date || undefined, ref: ref.trim() || undefined, note: note.trim() || undefined }, key.current));
    } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const reset = () => { setCust(null); setLines([]); setDone(null); setDate(""); setRef(""); setNote(""); key.current = makeIdempotencyKey(); };

  if (done) return (
    <>
      <h1>{done.state === "posted" ? "Bill confirmed" : "Draft saved"}</h1>
      <div className="card">
        <p className="notice ok">{done.state === "posted" ? <>Bill number <b>{done.name}</b></> : "Saved as a draft. Confirm it from Bills when ready."}</p>
        {done.warnings?.map((w) => <p key={w} className="notice">{w}</p>)}
        <div className="row between"><span>{done.partner.name}</span><b className="num">{inr(done.amount_total)}</b></div>
        <a className="btn ghost block" href={`#/bills/${done.id}`}>View bill</a>
        <button className="btn primary block" onClick={reset}>Start next bill</button>
      </div>
    </>
  );

  return (
    <>
      <h1>New bill</h1>
      <section className="card" aria-labelledby="c-h">
        <h2 id="c-h">1 · Customer</h2>
        {cust ? (
          <div className="row between"><div className="grow wrap"><b>{cust.name}</b>{cust.phone && <div className="sub">{cust.phone}</div>}{addr(cust) && <div className="sub">{addr(cust)}</div>}</div>
            <button className="btn ghost sm" onClick={() => setCust(null)}>Change</button></div>
        ) : <CustomerPicker onPick={setCust} />}
      </section>
      <section className="card" aria-labelledby="i-h">
        <h2 id="i-h">2 · Items</h2>
        {lines.length === 0 && <p className="sub">No items yet.</p>}
        <ul className="list">{lines.map((l, i) => (
          <li key={i} className="item">
            <div className="grow wrap"><b>{l.name}</b><div className="sub num">{l.quantity} × {inr(l.price_unit)} incl. GST{l.serial_numbers.length > 0 && ` · ${l.serial_numbers.length} serial`}</div></div>
            <b className="num">{inr(l.quantity * l.price_unit)}</b>
            <button className="btn ghost sm" aria-label={`Remove ${l.name}`} onClick={() => setLines(lines.filter((_, j) => j !== i))}><Icon n="x" /></button>
          </li>))}</ul>
        <button className="btn ghost block" onClick={() => setAdding(true)}><Icon n="plus" />Add item</button>
      </section>
      <details className="card"><summary><b>3 · Bill details</b> <span className="sub">optional</span></summary>
        <label className="f">Bill date<input type="date" max={today()} value={date} onChange={(e) => setDate(e.target.value)} /><span className="hint">Leave empty for today</span></label>
        <label className="f">Reference <span className="hint">customer PO / order no.</span><input value={ref} maxLength={64} onChange={(e) => setRef(e.target.value)} /></label>
        <label className="f">Note <span className="hint">{note.length}/500</span><textarea value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} /></label>
      </details>
      <Err>{err}</Err>
      {lines.length > 0 && cust && (
        <div className="bar"><div>
          <div className="row between"><span className="sub">Total (GST included)</span><b className="num">{inr(total)}</b></div>
          <div className="row"><button className="btn ghost grow" disabled={busy} onClick={() => submit(false)}>Save draft</button>
            <button className="btn primary grow" disabled={busy} onClick={() => submit(true)}>{busy ? "Saving…" : "Confirm bill"}</button></div>
        </div></div>
      )}
      {adding && <ItemSheet onClose={() => setAdding(false)} onAdd={(l) => { setLines([...lines, l]); setAdding(false); }} />}
    </>
  );
}

const GSTIN_RE = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

function CustomerPicker({ onPick }: { onPick: (c: Customer) => void }) {
  const [q, setQ] = useState(""), dq = useDebounced(q), [res, setRes] = useState<Customer[] | null>(null), [err, setErr] = useState("");
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    if (dq.trim().length < 2) { setRes(null); return; }
    let live = true; setErr("");
    api.customers(dq.trim()).then((r) => live && setRes(r)).catch((e) => live && setErr(msg(e)));
    return () => { live = false; };
  }, [dq]);
  return (
    <>
      <label className="f">Search by name<input value={q} onChange={(e) => { setQ(e.target.value); setCreating(false); }} placeholder="Type 2 or more letters" autoComplete="off" /></label>
      <Err>{err}</Err>
      {res && <ul className="list">{res.map((c) => (
        <li key={c.id}><button className="item" onClick={() => onPick(c)}><span className="grow wrap"><b>{c.name}</b>{c.phone && <span className="sub"> · {c.phone}</span>}{addr(c) && <div className="sub">{addr(c)}</div>}</span></button></li>))}</ul>}
      {res && res.length === 0 && <p className="sub">No customer found.</p>}
      {dq.trim().length >= 2 && !creating && <button className="btn ghost" onClick={() => setCreating(true)}><Icon n="plus" />Add “{q.trim()}” as new customer</button>}
      {creating && <NewCustomerForm initialName={q.trim()} onSaved={onPick} />}
    </>
  );
}

/** GSTIN first: a valid number fetches name, address, PIN and state. Anything the user has edited is never overwritten. */
function NewCustomerForm({ initialName, onSaved }: { initialName: string; onSaved: (c: Customer) => void }) {
  const [f, setF] = useState({ name: initialName, gstin: "", phone: "", street: "", city: "", zip: "", state: "", country: "IN" });
  const touched = useRef(new Set<string>(["name"])); // name starts as what the user already typed
  const [countries, setCountries] = useState<Country[]>([{ code: "IN", name: "India" }]), [states, setStates] = useState<GeoState[]>([]);
  const [gstBusy, setGstBusy] = useState(false), [gstMsg, setGstMsg] = useState<{ ok: boolean; text: string } | null>(null), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f, v: string, user = true) => { if (user) touched.current.add(k); setF((p) => ({ ...p, [k]: v })); };
  const zipBad = f.zip !== "" && !/^\d{6}$/.test(f.zip);
  const gstin = f.gstin.trim().toUpperCase();
  const gstBad = gstin.length === 15 && !GSTIN_RE.test(gstin);

  useEffect(() => { api.countries().then(setCountries).catch(() => {}); }, []);
  useEffect(() => { let live = true; setStates([]); api.states(f.country).then((r) => live && setStates(r)).catch(() => {}); return () => { live = false; }; }, [f.country]);

  const fetchGst = async () => {
    setGstBusy(true); setGstMsg(null);
    try {
      const g = await api.gst(gstin);
      setF((p) => {
        const n = { ...p, gstin: g.gstin };
        const fill = (k: "name" | "street" | "city" | "zip" | "state" | "country", v: string | null) => { if (v && !touched.current.has(k)) n[k] = v; };
        fill("name", g.trade_name || g.legal_name); fill("street", g.street); fill("city", g.city); fill("zip", g.zip);
        fill("country", g.country); fill("state", g.state);
        return n;
      });
      const got = g.source === "provider" ? "Details fetched from GST. Check them, and edit anything that's wrong." : "State filled from the GSTIN.";
      setGstMsg({ ok: g.source === "provider" && g.warnings.length === 0, text: [got, ...g.warnings].join(" ") });
    } catch (e) { setGstMsg({ ok: false, text: msg(e) }); } finally { setGstBusy(false); }
  };
  useEffect(() => { if (gstin.length === 15 && !gstBad) void fetchGst(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [gstin]);

  const save = async () => {
    setBusy(true); setErr("");
    try { onSaved(await api.newCustomer({ ...f, name: f.name.trim(), gstin: gstin || undefined, phone: f.phone.trim(), street: f.street.trim(), city: f.city.trim() })); }
    catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const stateOpts = f.state && !states.some((s) => s.name === f.state) ? [{ code: null, name: f.state }, ...states] : states;

  return (
    <>
      <label className="f">GSTIN <span className="hint">optional · fills name, address and state</span>
        <input value={f.gstin} onChange={(e) => { set("gstin", e.target.value.toUpperCase().replace(/\s/g, "").slice(0, 15), false); setGstMsg(null); }} maxLength={15} autoCapitalize="characters" autoComplete="off" spellCheck={false}
          placeholder="e.g. 03ABCDE1234F1Z5" aria-invalid={gstBad} aria-describedby="gst-h" /></label>
      {gstBad && <p className="err" role="alert"><Icon n="alert" />That doesn't look like a valid GSTIN</p>}
      {gstBusy && <p className="sub" role="status">Fetching GST details…</p>}
      {gstMsg && <p id="gst-h" className={`notice ${gstMsg.ok ? "ok" : ""}`} role="status">{gstMsg.text}</p>}
      <label className="f">Customer name<input value={f.name} onChange={(e) => set("name", e.target.value)} autoComplete="off" /></label>
      <label className="f">Phone <span className="hint">optional</span><input type="tel" inputMode="tel" value={f.phone} onChange={(e) => set("phone", e.target.value)} autoComplete="off" /></label>
      <label className="f">Address <span className="hint">optional</span><input value={f.street} maxLength={120} onChange={(e) => set("street", e.target.value)} autoComplete="off" placeholder="Shop / house no., street, area" /></label>
      <div className="row"><label className="f grow">City<input value={f.city} maxLength={60} onChange={(e) => set("city", e.target.value)} autoComplete="off" /></label>
        <label className="f" style={{ width: 120 }}>PIN code<input inputMode="numeric" maxLength={6} value={f.zip} onChange={(e) => set("zip", e.target.value.replace(/\D/g, ""))} aria-invalid={zipBad} aria-describedby="zip-e" /></label></div>
      {zipBad && <p id="zip-e" className="err" role="alert"><Icon n="alert" />PIN code must be 6 digits</p>}
      <label className="f">Country<select value={f.country} onChange={(e) => { set("country", e.target.value); set("state", "", false); }}>
        {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}</select></label>
      {stateOpts.length > 0 && <label className="f">State<select value={f.state} onChange={(e) => set("state", e.target.value)}>
        <option value="">Select state</option>{stateOpts.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}</select></label>}
      <Err>{err}</Err>
      <button className="btn primary" disabled={busy || zipBad || gstBad || f.name.trim().length < 2} onClick={save}>{busy ? "Saving…" : "Save customer"}</button>
    </>
  );
}

function Scanner({ onCode, onClose }: { onCode: (c: string) => void; onClose: () => void }) {
  const v = useRef<HTMLVideoElement>(null), [err, setErr] = useState("");
  useEffect(() => {
    let stream: MediaStream | undefined, stop = false;
    (async () => {
      try {
        // BarcodeDetector is not in the TypeScript DOM lib yet, so reach for it through a narrow cast.
        const BD = (window as unknown as { BarcodeDetector?: new (o: { formats: string[] }) => { detect(v: HTMLVideoElement): Promise<{ rawValue: string }[]> } }).BarcodeDetector;
        if (!BD) throw new Error("Scanning isn't supported in this browser. Type the serial number instead.");
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        v.current!.srcObject = stream; await v.current!.play();
        const det = new BD({ formats: ["qr_code", "code_128", "ean_13", "data_matrix"] });
        const tick = async () => {
          if (stop) return;
          const r = await det.detect(v.current!).catch(() => []);
          if (r[0]?.rawValue) { onCode(r[0].rawValue); return; }
          setTimeout(tick, 250);
        };
        tick();
      } catch (e) { setErr(e instanceof Error && e.message.includes("support") ? e.message : "Camera unavailable. Allow camera access (HTTPS is required) or type the serial."); }
    })();
    return () => { stop = true; stream?.getTracks().forEach((t) => t.stop()); };
  }, []);
  return <div className="card"><video ref={v} muted playsInline aria-label="Camera preview" /><Err>{err}</Err><button className="btn ghost" onClick={onClose}>Cancel scan</button></div>;
}

function ItemSheet({ onClose, onAdd }: { onClose: () => void; onAdd: (l: Line) => void }) {
  const [code, setCode] = useState(""), dc = useDebounced(code), [sug, setSug] = useState<Suggestion[]>([]);
  const [p, setP] = useState<Lookup | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [price, setPrice] = useState(""), [hsn, setHsn] = useState(""), [gst, setGst] = useState(""), [qty, setQty] = useState("1"), [serials, setSerials] = useState(""), [scan, setScan] = useState(false);
  const [pid, setPid] = useState<number | null>(null), [hint, setHint] = useState<number | null>(null);
  const [hsnSug, setHsnSug] = useState<Hsn[]>([]), [hsnOpen, setHsnOpen] = useState(false), dh = useDebounced(hsn, 250);
  useEffect(() => {
    if (!hsnOpen || dh.trim().length < 2) { setHsnSug([]); return; }
    let live = true;
    api.hsn(dh.trim()).then((r) => live && setHsnSug(r)).catch(() => live && setHsnSug([]));
    return () => { live = false; };
  }, [dh, hsnOpen]);

  useEffect(() => {
    if (p || dc.trim().length < 3) { setSug([]); return; }
    let live = true;
    api.suggest(dc.trim()).then((r) => live && setSug(r)).catch(() => live && setSug([]));
    return () => { live = false; };
  }, [dc, p]);

  const find = async (c: string) => {
    setBusy(true); setErr(""); setSug([]);
    try {
      const r = await api.product(c.trim().toUpperCase());
      setP(r); setPid(r.odoo_id); setPrice(r.price ? String(r.price) : ""); setHsn(r.hsn ?? ""); setGst(r.gst != null ? String(r.gst) : r.gst_hint != null ? String(r.gst_hint) : ""); setHint(r.gst_hint);
    } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const need = (f: string) => p?.needs_input.includes(f);
  const detailsOk = !p || (!need("price") || +price > 0) && (!need("hsn") || /^\d{4,8}$/.test(hsn)) && (!need("gst") || gst !== "");

  const add = async () => {
    if (!p) return;
    setBusy(true); setErr("");
    try {
      let id = pid, unit = +price;
      if (p.status === "needs_input") {
        const saved = id == null
          ? await api.createProduct({ code: p.code, name: p.name ?? p.code, price: +price, hsn, gst: +gst })
          : await api.patchProduct(id, { ...(need("price") && { price: +price }), ...(need("hsn") && { hsn }), ...(need("gst") && { gst: +gst }) });
        id = saved.id; unit = saved.price;
      }
      const sl = serials.split("\n").map((s) => s.trim()).filter(Boolean);
      onAdd({ product_id: id!, name: p.name ?? p.code, quantity: +qty, price_unit: +price || unit, serial_numbers: sl });
    } catch (e) { setErr(msg(e)); setBusy(false); }
  };

  return (
    <div className="sheet-bg" onClick={onClose}><div className="sheet" role="dialog" aria-modal="true" aria-label="Add item" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="row between"><h2>Add item</h2><button className="btn ghost sm" aria-label="Close" onClick={onClose}><Icon n="x" /></button></div>
      {!p ? <>
        <label className="f">Item code<input autoFocus value={code} onChange={(e) => setCode(e.target.value)} placeholder="e.g. GLS18C3YWCHD" autoCapitalize="characters" autoComplete="off" spellCheck={false}
          onKeyDown={(e) => e.key === "Enter" && code.trim().length >= 3 && find(code)} />
          <span className="hint">The QR code only holds a serial number, so type the item code.</span></label>
        {sug.length > 0 && <ul className="list">{sug.map((s) => <li key={s.code}><button className="item" onClick={() => { setCode(s.code); find(s.code); }}><span className="grow wrap"><b>{s.code}</b><div className="sub">{s.label}</div></span></button></li>)}</ul>}
        <Err>{err}</Err>
        <button className="btn primary" disabled={busy || code.trim().length < 3} onClick={() => find(code)}>{busy ? "Looking up…" : "Find product"}</button>
      </> : <>
        <div className="row">{p.image && <img className="thumb" src={p.image} alt="" loading="lazy" />}
          <div className="grow wrap"><b>{p.name ?? p.code}</b><div className="sub">{p.code}</div>
            <span className={`pill ${p.status === "ready" ? "ok" : "warn"}`}>{p.status === "ready" ? `HSN ${p.hsn} · GST ${p.gst}%` : "Details needed"}</span></div></div>
        {p.warnings.map((w) => <p key={w} className="notice">{w}</p>)}
        {p.status === "needs_input" && <div className="card">
          <p className="sub">{p.odoo_id ? "This product is in Odoo but missing details. They’ll be saved for next time." : "New product. Enter its details once — they’ll be saved to Odoo."}</p>
          {need("hsn") && <>
            <label className="f">HSN code<input value={hsn} onChange={(e) => { setHsn(e.target.value); setHsnOpen(true); }} onFocus={() => setHsnOpen(true)} autoComplete="off" spellCheck={false}
              placeholder="e.g. 8536 or “switch”" role="combobox" aria-expanded={hsnSug.length > 0} aria-controls="hsn-list" aria-invalid={hsn !== "" && !hsnOpen && !/^\d{4,8}$/.test(hsn)} />
              <span className="hint">4 to 8 digits. Type digits or a word to see suggestions.</span></label>
            {hsnSug.length > 0 && <ul id="hsn-list" className="list">{hsnSug.map((s) => (
              <li key={s.code}><button type="button" className="item" onClick={() => { setHsn(s.code); setHsnOpen(false); setHsnSug([]); }}>
                <span className="grow wrap"><b className="num">{s.code}</b><div className="sub">{s.label}</div></span>
                <span className={`pill ${s.source === "odoo" ? "ok" : ""}`}>{s.source === "odoo" ? `Used ${s.uses}×` : "Common"}</span></button></li>))}</ul>}</>}
          {need("gst") && <label className="f">GST<select value={gst} onChange={(e) => setGst(e.target.value)}><option value="">Select rate</option>{[0, 5, 18, 40].map((r) => <option key={r} value={r}>{r}%</option>)}</select>{hint != null && +gst === hint && <span className="hint">Suggested from Havells tax ({hint}%). Change it if it looks wrong.</span>}</label>}
        </div>}
        <div className="row">
          <label className="f grow">Price incl. GST (₹){need("price") ? " *" : ""}<input inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value.replace(/[^\d.]/g, ""))} aria-describedby="price-h" /><span id="price-h" className="hint">Per unit, with GST included{+price > 0 && gst !== "" ? ` · GST ${(+price - +price / (1 + +gst / 100)).toFixed(2)}` : ""}</span></label>
          <label className="f" style={{ width: 96 }}>Qty<input inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value.replace(/\D/g, ""))} /></label>
        </div>
        {scan ? <Scanner onClose={() => setScan(false)} onCode={(c) => { setSerials((s) => (s ? s + "\n" : "") + c); setScan(false); }} /> : <>
          <label className="f">Serial numbers <span className="hint">optional, one per line</span><textarea value={serials} onChange={(e) => setSerials(e.target.value)} autoCapitalize="characters" spellCheck={false} /></label>
          <button className="btn ghost" onClick={() => setScan(true)}><Icon n="scan" />Scan serial QR</button></>}
        <Err>{err}</Err>
        <button className="btn primary" disabled={busy || !detailsOk || !(+price > 0) || !(+qty > 0)} onClick={add}>{busy ? "Saving…" : "Add to bill"}</button>
        <button className="btn ghost" onClick={() => { setP(null); setErr(""); }}>Choose a different item</button>
      </>}
    </div></div>
  );
}

/* ---------------------------------------------------------------- bills */
const stateTone = (s: string | null) => (s === "posted" ? "ok" : s === "draft" ? "warn" : "bad");
const stateLabel = (s: string | null) => (s === "posted" ? "Confirmed" : s === "draft" ? "Draft" : s ?? "—");

function Bills() {
  const [q, setQ] = useState(""), dq = useDebounced(q), [rows, setRows] = useState<Invoice[] | null>(null), [err, setErr] = useState("");
  useEffect(() => {
    let live = true; setErr("");
    api.invoices(dq.trim()).then((r) => live && setRows(r)).catch((e) => live && setErr(msg(e)));
    return () => { live = false; };
  }, [dq]);
  return (
    <>
      <h1>Bills</h1>
      <label className="f"><span className="sr">Search bills</span><input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by bill number or customer" /></label>
      <Err>{err}</Err>
      {!rows && !err && <><div className="skel" /><div className="skel" /><div className="skel" /></>}
      {rows?.length === 0 && <p className="empty">No bills found.</p>}
      <ul className="list">{rows?.map((b) => (
        <li key={b.id}><a className="item" href={`#/bills/${b.id}`}>
          <span className="grow wrap"><b>{b.name ?? "Draft"}</b><div className="sub">{b.partner.name} · {b.invoice_date ?? "no date"}</div></span>
          <span style={{ textAlign: "right" }}><b className="num">{inr(b.amount_total)}</b><div><span className={`pill ${stateTone(b.state)}`}>{stateLabel(b.state)}</span></div></span>
        </a></li>))}</ul>
    </>
  );
}

function BillDetail({ id, owner }: { id: number; owner: boolean }) {
  const [b, setB] = useState<Invoice | null>(null), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  useEffect(() => { setB(null); api.invoice(id).then(setB).catch((e) => setErr(msg(e))); }, [id]);
  const run = async (f: () => Promise<void>) => { setBusy(true); setErr(""); try { await f(); } catch (e) { setErr(msg(e)); } finally { setBusy(false); } };
  const pdf = () => run(async () => {
    const url = URL.createObjectURL(await api.pdf(id));
    const a = document.createElement("a"); a.href = url; a.download = `${(b?.name ?? "bill").replace(/\//g, "-")}.pdf`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  });
  return (
    <>
      <a className="row sub" href="#/bills" style={{ minHeight: 44 }}><Icon n="back" />All bills</a>
      <Err>{err}</Err>
      {!b && !err && <div className="skel" />}
      {b && <>
        <div className="row between"><h1>{b.name ?? "Draft bill"}</h1><span className={`pill ${stateTone(b.state)}`}>{stateLabel(b.state)}</span></div>
        <div className="card">
          <div className="row between"><b>{b.partner.name}</b><span className="sub">{b.invoice_date ?? ""}</span></div>
          {b.customer_address && <p className="sub wrap">{b.customer_address}</p>}
          {b.customer_gstin && <p className="sub">GSTIN <span className="num">{b.customer_gstin}</span></p>}
          {b.ref && <p className="sub wrap">Reference: {b.ref}</p>}
          <ul className="list">{b.lines?.map((l, i) => (
            <li key={i} className="row between" style={{ alignItems: "flex-start" }}>
              <div className="grow wrap" style={{ whiteSpace: "pre-line" }}>{l.name}<div className="sub num">{l.quantity} × {inr(l.price_unit)}</div></div><b className="num">{inr(l.price_total)}</b></li>))}</ul>
          <hr style={{ border: 0, borderTop: "1px solid var(--border)", width: "100%" }} />
          <div className="row between sub"><span>Before tax</span><span className="num">{inr(b.amount_untaxed)}</span></div>
          <div className="row between sub"><span>GST</span><span className="num">{inr(b.amount_tax)}</span></div>
          <div className="row between"><b>Total</b><b className="num">{inr(b.amount_total)}</b></div>
          {b.payment_state && <div className="row between sub"><span>Payment</span><span>{b.payment_state.replace(/_/g, " ")}</span></div>}
        </div>
        {b.note && <div className="card"><h2>Note</h2><p className="wrap" style={{ whiteSpace: "pre-line" }}>{b.note}</p></div>}
        {b.state === "draft" && <>
          <button className="btn primary block" disabled={busy} onClick={() => run(async () => setB(await api.confirm(id)))}>Confirm bill</button>
          {owner && <button className="btn danger block" disabled={busy} onClick={() => confirm("Delete this draft? This can't be undone.") && run(async () => { await api.remove(id); location.hash = "#/bills"; })}>Delete draft</button>}
        </>}
        {b.state === "posted" && <button className="btn ghost block" disabled={busy} onClick={pdf}><Icon n="file" />{busy ? "Preparing…" : "Download PDF"}</button>}
      </>}
    </>
  );
}
