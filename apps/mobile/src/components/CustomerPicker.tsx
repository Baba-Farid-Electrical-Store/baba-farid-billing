import { useEffect, useRef, useState } from "react";
import { View } from "react-native";
import { api, Country, Customer, GeoState } from "../api";
import { Button, ErrorText, Field, ListItem, Notice, Picker, Row, T, addr, msg, useDebounced } from "../ui";
import { s } from "../theme";

const GSTIN_RE = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

export function CustomerPicker({ onPick }: { onPick: (c: Customer) => void }) {
  const [q, setQ] = useState(""), dq = useDebounced(q), [res, setRes] = useState<Customer[] | null>(null), [err, setErr] = useState("");
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    if (dq.trim().length < 2) { setRes(null); return; }
    let live = true; setErr("");
    api.customers(dq.trim()).then((r) => live && setRes(r)).catch((e) => live && setErr(msg(e)));
    return () => { live = false; };
  }, [dq]);
  return (
    <View style={{ gap: s[3] }}>
      <Field label="Search by name or phone" value={q} onChangeText={(t) => { setQ(t); setCreating(false); }} placeholder="Type 2 or more letters" autoCorrect={false} returnKeyType="search" />
      <ErrorText>{err}</ErrorText>
      {res?.map((cu) => (
        <ListItem key={cu.id} label={`${cu.name}${cu.phone ? ", " + cu.phone : ""}`} onPress={() => onPick(cu)}>
          <View style={{ flex: 1 }}>
            <T.b>{cu.name}</T.b>
            {cu.phone ? <T.sub>{cu.phone}</T.sub> : null}
            {addr(cu) ? <T.sub>{addr(cu)}</T.sub> : null}
          </View>
        </ListItem>
      ))}
      {res && res.length === 0 && <T.sub>No customer found.</T.sub>}
      {dq.trim().length >= 2 && !creating && <Button kind="ghost" icon="plus" label={`Add “${q.trim()}” as new customer`} onPress={() => setCreating(true)} />}
      {creating && <NewCustomerForm initialName={q.trim()} onSaved={onPick} />}
    </View>
  );
}

type Form = { name: string; gstin: string; phone: string; street: string; city: string; zip: string; state: string; country: string };

/** GSTIN first: a valid number fetches name, address, PIN and state. Fields the user has edited are never overwritten. */
function NewCustomerForm({ initialName, onSaved }: { initialName: string; onSaved: (c: Customer) => void }) {
  const [f, setF] = useState<Form>({ name: initialName, gstin: "", phone: "", street: "", city: "", zip: "", state: "", country: "IN" });
  const touched = useRef(new Set<string>(["name"]));
  const [countries, setCountries] = useState<Country[]>([{ code: "IN", name: "India" }]), [states, setStates] = useState<GeoState[]>([]);
  const [gstBusy, setGstBusy] = useState(false), [gstMsg, setGstMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const set = (k: keyof Form, v: string, user = true) => { if (user) touched.current.add(k); setF((p) => ({ ...p, [k]: v })); };
  const gstin = f.gstin.trim().toUpperCase();
  const gstBad = gstin.length === 15 && !GSTIN_RE.test(gstin);
  const zipBad = f.zip !== "" && !/^\d{6}$/.test(f.zip);

  useEffect(() => { api.countries().then(setCountries).catch(() => {}); }, []);
  useEffect(() => { let live = true; setStates([]); api.states(f.country).then((x) => live && setStates(x)).catch(() => {}); return () => { live = false; }; }, [f.country]);

  useEffect(() => {
    if (gstin.length !== 15 || gstBad) return;
    let live = true;
    (async () => {
      setGstBusy(true); setGstMsg(null);
      try {
        const g = await api.gst(gstin);
        if (!live) return;
        setF((p) => {
          const n = { ...p, gstin: g.gstin };
          const fill = (k: "name" | "street" | "city" | "zip" | "state" | "country", v: string | null) => { if (v && !touched.current.has(k)) n[k] = v; };
          fill("name", g.trade_name || g.legal_name); fill("street", g.street); fill("city", g.city); fill("zip", g.zip); fill("country", g.country); fill("state", g.state);
          return n;
        });
        const got = g.source === "provider" ? "Details fetched from GST. Check them and edit anything that's wrong." : "State filled from the GSTIN.";
        setGstMsg({ ok: g.source === "provider" && g.warnings.length === 0, text: [got, ...g.warnings].join(" ") });
      } catch (e) { if (live) setGstMsg({ ok: false, text: msg(e) }); } finally { if (live) setGstBusy(false); }
    })();
    return () => { live = false; };
  }, [gstin, gstBad]);

  const save = async () => {
    setBusy(true); setErr("");
    try { onSaved(await api.newCustomer({ ...f, name: f.name.trim(), gstin: gstin || undefined, phone: f.phone.trim(), street: f.street.trim(), city: f.city.trim() })); }
    catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const stateOpts = [...(f.state && !states.some((x) => x.name === f.state) ? [{ code: null, name: f.state }] : []), ...states].map((x) => ({ value: x.name, label: x.name }));

  return (
    <View style={{ gap: s[3] }}>
      <Field label="GSTIN" hint="optional · fills name, address, state" value={f.gstin} onChangeText={(t) => { set("gstin", t.toUpperCase().replace(/\s/g, "").slice(0, 15), false); setGstMsg(null); }}
        autoCapitalize="characters" autoCorrect={false} maxLength={15} placeholder="e.g. 03ABCDE1234F1Z5" error={gstBad ? "That doesn't look like a valid GSTIN" : undefined} />
      {gstBusy && <T.sub>Fetching GST details…</T.sub>}
      {gstMsg && <Notice tone={gstMsg.ok ? "ok" : "warn"}>{gstMsg.text}</Notice>}
      <Field label="Customer name" value={f.name} onChangeText={(t) => set("name", t)} autoCorrect={false} />
      <Field label="Phone" hint="optional" value={f.phone} onChangeText={(t) => set("phone", t)} keyboardType="phone-pad" />
      <Field label="Address" hint="optional" value={f.street} onChangeText={(t) => set("street", t)} maxLength={120} placeholder="Shop / house no., street, area" />
      <Row style={{ alignItems: "flex-start" }}>
        <Field style={{ flex: 1 }} label="City" value={f.city} onChangeText={(t) => set("city", t)} maxLength={60} />
        <Field style={{ width: 128 }} label="PIN code" value={f.zip} onChangeText={(t) => set("zip", t.replace(/\D/g, ""))} keyboardType="number-pad" maxLength={6} error={zipBad ? "6 digits" : undefined} />
      </Row>
      <Picker label="Country" value={f.country} options={countries.map((x) => ({ value: x.code, label: x.name }))} onChange={(v) => { set("country", v); set("state", "", false); }} />
      {stateOpts.length > 0 && <Picker label="State" value={f.state} options={stateOpts} onChange={(v) => set("state", v)} placeholder="Select state" />}
      <ErrorText>{err}</ErrorText>
      <Button label="Save customer" busy={busy} disabled={zipBad || gstBad || f.name.trim().length < 2} onPress={save} />
    </View>
  );
}
