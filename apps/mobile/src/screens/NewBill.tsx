import { useRef, useState } from "react";
import { ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { api, Customer, Invoice, uuid } from "../api";
import { Button, Card, ErrorText, Field, IconButton, Notice, Row, T, addr, inr, msg, today } from "../ui";
import { CustomerPicker } from "../components/CustomerPicker";
import { ItemSheet, Line } from "../components/ItemSheet";
import { c, s } from "../theme";

export function NewBill({ openBill }: { openBill: (id: number) => void }) {
  const [cust, setCust] = useState<Customer | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [adding, setAdding] = useState(false), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [done, setDone] = useState<Invoice | null>(null);
  const [date, setDate] = useState(""), [ref, setRef] = useState(""), [note, setNote] = useState(""), [more, setMore] = useState(false);
  const key = useRef(uuid()); // same key on retry = never a duplicate bill
  const total = lines.reduce((t, l) => t + l.price_unit * l.quantity, 0);
  const inset = useSafeAreaInsets();
  const dateBad = date !== "" && (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date > today());

  const submit = async (confirm: boolean) => {
    if (!cust) return;
    setBusy(true); setErr("");
    try {
      setDone(await api.createInvoice({ partner_id: cust.id, confirm, lines: lines.map(({ name: _n, ...l }) => l), invoice_date: date || undefined, ref: ref.trim() || undefined, note: note.trim() || undefined }, key.current));
    } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const reset = () => { setCust(null); setLines([]); setDone(null); setDate(""); setRef(""); setNote(""); setErr(""); key.current = uuid(); };

  if (done) return (
    <ScrollView contentContainerStyle={{ padding: s[4], gap: s[4] }}>
      <T.h1>{done.state === "posted" ? "Bill confirmed" : "Draft saved"}</T.h1>
      <Card>
        <Notice tone="ok">{done.state === "posted" ? `Bill number ${done.name}` : "Saved as a draft. Confirm it from Bills when ready."}</Notice>
        {done.warnings?.map((w) => <Notice key={w}>{w}</Notice>)}
        <Row style={{ justifyContent: "space-between" }}><T.b style={{ flex: 1 }}>{done.partner.name}</T.b><T.b>{inr(done.amount_total)}</T.b></Row>
        <Button kind="ghost" label="View bill" onPress={() => openBill(done.id)} />
        <Button label="Start next bill" onPress={reset} />
      </Card>
    </ScrollView>
  );

  const ready = lines.length > 0 && !!cust;
  return (
    <View style={{ flex: 1 }}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: s[4], gap: s[4], paddingBottom: ready ? 190 + inset.bottom : s[6] }}>
        <T.h1>New bill</T.h1>
        <Card>
          <T.h2>1 · Customer</T.h2>
          {cust ? (
            <Row style={{ alignItems: "flex-start" }}>
              <View style={{ flex: 1 }}>
                <T.b>{cust.name}</T.b>
                {cust.phone ? <T.sub>{cust.phone}</T.sub> : null}
                {addr(cust) ? <T.sub>{addr(cust)}</T.sub> : null}
                {cust.vat ? <T.sub>GSTIN {cust.vat}</T.sub> : null}
              </View>
              <Button small kind="ghost" label="Change" onPress={() => setCust(null)} />
            </Row>
          ) : <CustomerPicker onPick={setCust} />}
        </Card>
        <Card>
          <T.h2>2 · Items</T.h2>
          {lines.length === 0 && <T.sub>No items yet.</T.sub>}
          {lines.map((l, i) => (
            <Row key={i} style={{ alignItems: "flex-start" }}>
              <View style={{ flex: 1 }}>
                <T.b>{l.name}</T.b>
                <T.sub>{l.quantity} × {inr(l.price_unit)} incl. GST{l.serial_numbers.length > 0 ? ` · ${l.serial_numbers.length} serial` : ""}</T.sub>
              </View>
              <T.b>{inr(l.quantity * l.price_unit)}</T.b>
              <IconButton icon="x" label={`Remove ${l.name}`} onPress={() => setLines(lines.filter((_, j) => j !== i))} />
            </Row>
          ))}
          <Button kind="ghost" icon="plus" label="Add item" onPress={() => setAdding(true)} />
        </Card>
        <Card>
          <Row style={{ justifyContent: "space-between" }}>
            <T.h2>3 · Bill details <T.sub>optional</T.sub></T.h2>
            <Button small kind="ghost" label={more ? "Hide" : "Show"} onPress={() => setMore(!more)} />
          </Row>
          {more && <>
            <Field label="Bill date" hint="YYYY-MM-DD, empty = today" value={date} onChangeText={setDate} keyboardType="numbers-and-punctuation" maxLength={10} placeholder={today()} error={dateBad ? "Use YYYY-MM-DD, not in the future" : undefined} />
            <Field label="Reference" hint="customer PO / order no." value={ref} onChangeText={setRef} maxLength={64} />
            <Field label="Note" hint={`${note.length}/500`} value={note} onChangeText={setNote} maxLength={500} multiline />
          </>}
        </Card>
        <ErrorText>{err}</ErrorText>
      </ScrollView>
      {ready && (
        <View style={{ position: "absolute", left: 0, right: 0, bottom: 0, backgroundColor: c.surface, borderTopWidth: 1, borderTopColor: c.border, padding: s[4], paddingBottom: s[4] + inset.bottom, gap: s[2] }}>
          <Row style={{ justifyContent: "space-between" }}><T.sub>Total (GST included)</T.sub><T.b>{inr(total)}</T.b></Row>
          <Row>
            <View style={{ flex: 1 }}><Button kind="ghost" label="Save draft" disabled={busy || dateBad} onPress={() => submit(false)} /></View>
            <View style={{ flex: 1 }}><Button label="Confirm bill" busy={busy} disabled={dateBad} onPress={() => submit(true)} /></View>
          </Row>
        </View>
      )}
      {adding && <ItemSheet onClose={() => setAdding(false)} onAdd={(l) => { setLines([...lines, l]); setAdding(false); }} />}
    </View>
  );
}
