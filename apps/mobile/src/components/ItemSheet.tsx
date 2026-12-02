import { useEffect, useState } from "react";
import { Image, View } from "react-native";
import { api, Hsn, Lookup, Suggestion } from "../api";
import { Button, ErrorText, Field, ListItem, Notice, Picker, Pill, Row, Sheet, T, inr, msg, useDebounced } from "../ui";
import { Scanner } from "./Scanner";
import { c, r, s } from "../theme";

export type Line = { product_id: number; name: string; quantity: number; price_unit: number; serial_numbers: string[] };

export function ItemSheet({ onClose, onAdd }: { onClose: () => void; onAdd: (l: Line) => void }) {
  const [code, setCode] = useState(""), dc = useDebounced(code), [sug, setSug] = useState<Suggestion[]>([]);
  const [p, setP] = useState<Lookup | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [price, setPrice] = useState(""), [hsn, setHsn] = useState(""), [gst, setGst] = useState(""), [qty, setQty] = useState("1");
  const [serials, setSerials] = useState<string[]>([]), [typed, setTyped] = useState(""), [scan, setScan] = useState(false);
  const [pid, setPid] = useState<number | null>(null), [hint, setHint] = useState<number | null>(null);
  const [hsnSug, setHsnSug] = useState<Hsn[]>([]), [hsnOpen, setHsnOpen] = useState(false), dh = useDebounced(hsn, 250);

  useEffect(() => {
    if (!hsnOpen || dh.trim().length < 2) { setHsnSug([]); return; }
    let live = true;
    api.hsn(dh.trim()).then((x) => live && setHsnSug(x)).catch(() => live && setHsnSug([]));
    return () => { live = false; };
  }, [dh, hsnOpen]);
  useEffect(() => {
    if (p || dc.trim().length < 3) { setSug([]); return; }
    let live = true;
    api.suggest(dc.trim()).then((x) => live && setSug(x)).catch(() => live && setSug([]));
    return () => { live = false; };
  }, [dc, p]);

  const find = async (cd: string) => {
    setBusy(true); setErr(""); setSug([]);
    try {
      const x = await api.product(cd.trim().toUpperCase());
      setP(x); setPid(x.odoo_id); setPrice(x.price ? String(x.price) : ""); setHsn(x.hsn ?? "");
      setGst(x.gst != null ? String(x.gst) : x.gst_hint != null ? String(x.gst_hint) : ""); setHint(x.gst_hint);
    } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const need = (k: string) => !!p?.needs_input.includes(k);
  const q = parseInt(qty || "0", 10), unitNum = parseFloat(price || "0");
  const detailsOk = !p || ((!need("price") || unitNum > 0) && (!need("hsn") || /^\d{4,8}$/.test(hsn)) && (!need("gst") || gst !== ""));
  const tooMany = serials.length > q;

  const addSerial = (v: string) => { const t = v.trim(); if (t && !serials.includes(t)) setSerials((x) => [...x, t]); };

  const add = async () => {
    if (!p) return;
    setBusy(true); setErr("");
    try {
      let id = pid, unit = unitNum;
      if (p.status === "needs_input") {
        const saved = id == null
          ? await api.createProduct({ code: p.code, name: p.name ?? p.code, price: unitNum, hsn, gst: +gst })
          : await api.patchProduct(id, { ...(need("price") && { price: unitNum }), ...(need("hsn") && { hsn }), ...(need("gst") && { gst: +gst }) });
        id = saved.id; unit = saved.price;
      }
      onAdd({ product_id: id!, name: p.name ?? p.code, quantity: q, price_unit: unitNum || unit, serial_numbers: serials });
    } catch (e) { setErr(msg(e)); setBusy(false); }
  };

  return (
    <Sheet title="Add item" onClose={onClose}>
      {!p ? <>
        <Field label="Item code" value={code} onChangeText={(t) => setCode(t.toUpperCase())} placeholder="e.g. GLS18C3YWCHD" autoCapitalize="characters" autoCorrect={false} autoFocus
          hint="The QR only holds a serial number, so type the item code" returnKeyType="search" onSubmitEditing={() => code.trim().length >= 3 && find(code)} />
        {sug.map((x) => (
          <ListItem key={x.code} label={`${x.code}, ${x.label}`} onPress={() => { setCode(x.code); find(x.code); }}>
            <View style={{ flex: 1 }}><T.b>{x.code}</T.b><T.sub>{x.label}</T.sub></View>
          </ListItem>
        ))}
        <ErrorText>{err}</ErrorText>
        <Button label="Find product" busy={busy} disabled={code.trim().length < 3} onPress={() => find(code)} />
      </> : <>
        <Row style={{ alignItems: "flex-start" }}>
          {p.image ? <Image source={{ uri: p.image }} style={{ width: 64, height: 64, borderRadius: r.sm, backgroundColor: c.muted }} resizeMode="contain" accessibilityIgnoresInvertColors /> : null}
          <View style={{ flex: 1, gap: s[1] }}>
            <T.b>{p.name ?? p.code}</T.b><T.sub>{p.code}</T.sub>
            <Pill tone={p.status === "ready" ? "ok" : "warn"} label={p.status === "ready" ? `HSN ${p.hsn} · GST ${p.gst}%` : "Details needed"} />
          </View>
        </Row>
        {p.warnings.map((w) => <Notice key={w}>{w}</Notice>)}
        {p.status === "needs_input" && (
          <View style={{ gap: s[3], backgroundColor: c.surface, borderWidth: 1, borderColor: c.border, borderRadius: r.lg, padding: s[4] }}>
            <T.sub>{p.odoo_id ? "This product is in Odoo but missing details. They'll be saved for next time." : "New product. Enter its details once. They'll be saved to Odoo."}</T.sub>
            {need("hsn") && <>
              <Field label="HSN code" hint="4 to 8 digits, or type a word" value={hsn} onChangeText={(t) => { setHsn(t); setHsnOpen(true); }} keyboardType="default" autoCorrect={false} placeholder="e.g. 8536 or “switch”" />
              {hsnSug.map((x) => (
                <ListItem key={x.code} label={`${x.code}, ${x.label}`} onPress={() => { setHsn(x.code); setHsnOpen(false); setHsnSug([]); }}>
                  <View style={{ flex: 1 }}><T.b>{x.code}</T.b><T.sub>{x.label}</T.sub></View>
                  <Pill tone={x.source === "odoo" ? "ok" : undefined} label={x.source === "odoo" ? `Used ${x.uses}×` : "Common"} />
                </ListItem>
              ))}
            </>}
            {need("gst") && <>
              <Picker label="GST" value={gst} onChange={setGst} placeholder="Select rate" options={[0, 5, 18, 40].map((x) => ({ value: String(x), label: `${x}%` }))} />
              {hint != null && +gst === hint && <T.sub>Suggested from Havells tax ({hint}%). Change it if it looks wrong.</T.sub>}
            </>}
          </View>
        )}
        <Row style={{ alignItems: "flex-start" }}>
          <Field style={{ flex: 1 }} label={`Price incl. GST (₹)${need("price") ? " *" : ""}`} value={price} onChangeText={(t) => setPrice(t.replace(/[^\d.]/g, ""))} keyboardType="decimal-pad"
            hint={unitNum > 0 && gst !== "" ? `GST ${inr(unitNum - unitNum / (1 + +gst / 100))}` : "per unit"} />
          <Field style={{ width: 96 }} label="Qty" value={qty} onChangeText={(t) => setQty(t.replace(/\D/g, ""))} keyboardType="number-pad" />
        </Row>
        {scan ? <Scanner onClose={() => setScan(false)} onCode={(v) => { addSerial(v); setScan(false); }} /> : <>
          <T.b>Serial numbers <T.sub>optional</T.sub></T.b>
          {serials.map((x) => (
            <Row key={x} style={{ justifyContent: "space-between", minHeight: 48 }}>
              <T.b style={{ flex: 1 }} lines={1}>{x}</T.b>
              <Button small kind="ghost" label="Remove" icon="x" onPress={() => setSerials((a) => a.filter((y) => y !== x))} hint={`Remove serial ${x}`} />
            </Row>
          ))}
          <Row style={{ alignItems: "flex-end" }}>
            <Field style={{ flex: 1 }} label="Type a serial" value={typed} onChangeText={setTyped} autoCapitalize="characters" autoCorrect={false} returnKeyType="done" onSubmitEditing={() => { addSerial(typed); setTyped(""); }} />
            <Button small kind="ghost" label="Add" disabled={!typed.trim()} onPress={() => { addSerial(typed); setTyped(""); }} />
          </Row>
          <Button kind="ghost" icon="maximize" label="Scan serial QR" onPress={() => setScan(true)} />
          {tooMany && <ErrorText>More serial numbers than quantity. Raise the quantity or remove a serial.</ErrorText>}
        </>}
        <ErrorText>{err}</ErrorText>
        <Button label="Add to bill" busy={busy} disabled={!detailsOk || !(unitNum > 0) || !(q > 0) || tooMany} onPress={add} />
        <Button kind="ghost" label="Choose a different item" onPress={() => { setP(null); setErr(""); setSerials([]); }} />
      </>}
    </Sheet>
  );
}
