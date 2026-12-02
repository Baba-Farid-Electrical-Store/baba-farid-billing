import { useCallback, useEffect, useState } from "react";
import { Alert, FlatList, RefreshControl, View } from "react-native";
import * as Sharing from "expo-sharing";
import { useFocusEffect } from "@react-navigation/native";
import { api, Invoice } from "../api";
import { Button, Card, ErrorText, Field, ListItem, Notice, Pill, Row, Skeleton, T, inr, msg, useDebounced } from "../ui";
import { c, s } from "../theme";
import { ScrollView } from "react-native";

const tone = (st: string | null) => (st === "posted" ? "ok" : st === "draft" ? "warn" : "bad") as "ok" | "warn" | "bad";
const label = (st: string | null) => (st === "posted" ? "Confirmed" : st === "draft" ? "Draft" : st ?? "—");

export function Bills({ open }: { open: (id: number) => void }) {
  const [q, setQ] = useState(""), dq = useDebounced(q), [rows, setRows] = useState<Invoice[] | null>(null), [err, setErr] = useState(""), [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    setErr("");
    try { setRows(await api.invoices(dq.trim())); } catch (e) { setErr(msg(e)); }
  }, [dq]);
  useEffect(() => { setRows(null); load(); }, [load]);
  useFocusEffect(useCallback(() => { load(); }, [load])); // a bill confirmed elsewhere shows up when you return
  return (
    <FlatList data={rows ?? []} keyExtractor={(b) => String(b.id)} keyboardShouldPersistTaps="handled"
      contentContainerStyle={{ padding: s[4], gap: s[2] }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} colors={[c.primary]} />}
      ListHeaderComponent={<View style={{ gap: s[3], marginBottom: s[2] }}>
        <T.h1>Bills</T.h1>
        <Field label="Search bills" value={q} onChangeText={setQ} placeholder="Bill number or customer" autoCorrect={false} returnKeyType="search" />
        <ErrorText>{err}</ErrorText>
        {!rows && !err && <View style={{ gap: s[2] }}><Skeleton /><Skeleton /><Skeleton /></View>}
        {rows?.length === 0 && <T.sub style={{ textAlign: "center", padding: s[5] }}>No bills found.</T.sub>}
      </View>}
      renderItem={({ item: b }) => (
        <ListItem label={`${b.name ?? "Draft"}, ${b.partner.name}, ${inr(b.amount_total)}, ${label(b.state)}`} onPress={() => open(b.id)}>
          <View style={{ flex: 1 }}><T.b lines={1}>{b.name ?? "Draft"}</T.b><T.sub>{b.partner.name} · {b.invoice_date ?? "no date"}</T.sub></View>
          <View style={{ alignItems: "flex-end", gap: 2 }}><T.b>{inr(b.amount_total)}</T.b><Pill tone={tone(b.state)} label={label(b.state)} /></View>
        </ListItem>
      )} />
  );
}

export function BillDetail({ id, owner, onGone }: { id: number; owner: boolean; onGone: () => void }) {
  const [b, setB] = useState<Invoice | null>(null), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  useEffect(() => { setB(null); api.invoice(id).then(setB).catch((e) => setErr(msg(e))); }, [id]);
  const run = async (f: () => Promise<void>) => { setBusy(true); setErr(""); try { await f(); } catch (e) { setErr(msg(e)); } finally { setBusy(false); } };
  const pdf = () => run(async () => {
    const uri = await api.pdf(id, b?.name ?? `bill-${id}`);
    if (!(await Sharing.isAvailableAsync())) throw new Error("Sharing isn't available on this device.");
    await Sharing.shareAsync(uri, { mimeType: "application/pdf", dialogTitle: `Bill ${b?.name ?? ""}`, UTI: "com.adobe.pdf" });
  });
  const del = () => Alert.alert("Delete this draft?", "This can't be undone.", [
    { text: "Cancel", style: "cancel" },
    { text: "Delete", style: "destructive", onPress: () => run(async () => { await api.remove(id); onGone(); }) },
  ]);
  return (
    <ScrollView contentContainerStyle={{ padding: s[4], gap: s[4] }}>
      <ErrorText>{err}</ErrorText>
      {!b && !err && <Skeleton h={160} />}
      {b && <>
        <Row style={{ justifyContent: "space-between" }}><View style={{ flex: 1 }}><T.h1>{b.name ?? "Draft bill"}</T.h1></View><Pill tone={tone(b.state)} label={label(b.state)} /></Row>
        <Card>
          <Row style={{ justifyContent: "space-between" }}><T.b style={{ flex: 1 }}>{b.partner.name}</T.b><T.sub>{b.invoice_date ?? ""}</T.sub></Row>
          {b.customer_address ? <T.sub>{b.customer_address}</T.sub> : null}
          {b.customer_gstin ? <T.sub>GSTIN {b.customer_gstin}</T.sub> : null}
          {b.ref ? <T.sub>Reference: {b.ref}</T.sub> : null}
          {b.lines?.map((l, i) => (
            <Row key={i} style={{ alignItems: "flex-start", justifyContent: "space-between" }}>
              <View style={{ flex: 1 }}><T.b style={{ fontWeight: "400" }}>{l.name}</T.b><T.sub>{l.quantity} × {inr(l.price_unit)}</T.sub></View>
              <T.b>{inr(l.price_total)}</T.b>
            </Row>
          ))}
          <View style={{ height: 1, backgroundColor: c.border }} />
          <Row style={{ justifyContent: "space-between" }}><T.sub>Before tax</T.sub><T.sub>{inr(b.amount_untaxed)}</T.sub></Row>
          <Row style={{ justifyContent: "space-between" }}><T.sub>GST</T.sub><T.sub>{inr(b.amount_tax)}</T.sub></Row>
          <Row style={{ justifyContent: "space-between" }}><T.b>Total</T.b><T.b>{inr(b.amount_total)}</T.b></Row>
          {b.payment_state ? <Row style={{ justifyContent: "space-between" }}><T.sub>Payment</T.sub><T.sub>{b.payment_state.replace(/_/g, " ")}</T.sub></Row> : null}
        </Card>
        {b.note ? <Card><T.h2>Note</T.h2><T.b style={{ fontWeight: "400" }}>{b.note}</T.b></Card> : null}
        {b.state === "draft" && <>
          <Button label="Confirm bill" busy={busy} onPress={() => run(async () => setB(await api.confirm(id)))} />
          {owner && <Button kind="danger" label="Delete draft" disabled={busy} onPress={del} />}
        </>}
        {b.state === "posted" && <Button kind="ghost" icon="share" label={busy ? "Preparing…" : "Share PDF"} disabled={busy} onPress={pdf} />}
        {b.state === "posted" && <Notice tone="ok">Bills are final once confirmed. Share the PDF to WhatsApp, print or save.</Notice>}
      </>}
    </ScrollView>
  );
}
