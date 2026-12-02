import { ReactNode, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Animated, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, TextInputProps, View, ViewStyle, AccessibilityInfo } from "react-native";
import { Feather } from "@expo/vector-icons";
import { ApiError } from "./api";
import { c, font, MIN_TOUCH, r, s } from "./theme";

export type IconName = keyof typeof Feather.glyphMap;
export const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
export const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
export const addr = (x: { street?: string | null; city?: string | null; zip?: string | null; state?: string | null }) => [x.street, x.city, x.state, x.zip].filter(Boolean).join(", ");

/** ₹1,23,456.50 (Indian digit grouping), without relying on Intl support. */
export function inr(n: number | null | undefined): string {
  const v = Math.round((n ?? 0) * 100) / 100, neg = v < 0, [i, d] = Math.abs(v).toFixed(2).split(".");
  const last3 = i.slice(-3), rest = i.slice(0, -3);
  return `${neg ? "-" : ""}₹${rest ? rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," : ""}${last3}.${d}`;
}

export function useDebounced<T>(v: T, ms = 300) {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

export const T = {
  h1: (p: { children: ReactNode }) => <Text accessibilityRole="header" style={st.h1}>{p.children}</Text>,
  h2: (p: { children: ReactNode }) => <Text accessibilityRole="header" style={st.h2}>{p.children}</Text>,
  sub: (p: { children: ReactNode; style?: object }) => <Text style={[st.sub, p.style]}>{p.children}</Text>,
  b: (p: { children: ReactNode; style?: object; lines?: number }) => <Text numberOfLines={p.lines} style={[st.b, p.style]}>{p.children}</Text>,
};

export function Icon({ n, color = c.ink, size = 20 }: { n: IconName; color?: string; size?: number }) {
  return <Feather name={n} size={size} color={color} accessible={false} importantForAccessibility="no" />;
}

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[st.card, style]}>{children}</View>;
}

type BtnKind = "primary" | "ghost" | "danger";
export function Button({ label, onPress, kind = "primary", icon, busy, disabled, small, hint }:
  { label: string; onPress: () => void; kind?: BtnKind; icon?: IconName; busy?: boolean; disabled?: boolean; small?: boolean; hint?: string }) {
  const off = disabled || busy;
  const fg = kind === "primary" ? c.onPrimary : kind === "danger" ? c.danger : c.ink;
  return (
    <Pressable onPress={onPress} disabled={off} accessibilityRole="button" accessibilityLabel={label} accessibilityHint={hint}
      accessibilityState={{ disabled: !!off, busy: !!busy }} android_ripple={{ color: kind === "primary" ? "#ffffff33" : c.muted }}
      style={({ pressed }) => [st.btn, small && { paddingHorizontal: s[3] }, kind === "primary" && { backgroundColor: pressed ? c.primaryPressed : c.primary },
        kind === "ghost" && { backgroundColor: pressed ? c.muted : c.surface, borderColor: c.border },
        kind === "danger" && { backgroundColor: c.surface, borderColor: c.danger }, off && { opacity: 0.5 }]}>
      {busy ? <ActivityIndicator color={fg} /> : icon ? <Icon n={icon} color={fg} /> : null}
      <Text style={[st.btnText, { color: fg }]}>{label}</Text>
    </Pressable>
  );
}

export function IconButton({ icon, label, onPress }: { icon: IconName; label: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} hitSlop={4} android_ripple={{ color: c.muted, radius: 24 }}
      style={st.iconBtn}><Icon n={icon} /></Pressable>
  );
}

export function Field({ label, hint, error, style, ...p }: TextInputProps & { label: string; hint?: string; error?: string }) {
  return (
    <View style={[{ gap: s[1] }, style]}>
      <Text style={st.label}>{label}{hint ? <Text style={st.hint}>  {hint}</Text> : null}</Text>
      <TextInput accessibilityLabel={label} placeholderTextColor="#8a7f72" {...p}
        style={[st.input, p.multiline && { minHeight: 96, textAlignVertical: "top", paddingTop: s[3] }, !!error && { borderColor: c.danger }]} />
      {error ? <ErrorText>{error}</ErrorText> : null}
    </View>
  );
}

export function ErrorText({ children }: { children?: ReactNode }) {
  if (!children) return null;
  return <View style={st.errRow} accessibilityRole="alert" accessibilityLiveRegion="polite"><Icon n="alert-circle" color={c.danger} size={18} /><Text style={st.err}>{children}</Text></View>;
}

export function Notice({ children, tone = "warn" }: { children: ReactNode; tone?: "warn" | "ok" | "bad" }) {
  const bg = tone === "ok" ? c.okSoft : tone === "bad" ? c.dangerSoft : c.warnSoft, fg = tone === "ok" ? "#14502A" : tone === "bad" ? "#7A1912" : "#5E3900";
  return <View accessibilityLiveRegion="polite" style={[st.notice, { backgroundColor: bg }]}><Text style={{ color: fg, fontSize: font.sub }}>{children}</Text></View>;
}

export function Pill({ label, tone }: { label: string; tone?: "ok" | "warn" | "bad" }) {
  const bg = tone === "ok" ? c.okSoft : tone === "warn" ? c.warnSoft : tone === "bad" ? c.dangerSoft : c.muted;
  const fg = tone === "ok" ? c.ok : tone === "warn" ? c.warn : tone === "bad" ? c.danger : c.ink2;
  return <View style={[st.pill, { backgroundColor: bg }]}><Text style={{ color: fg, fontSize: font.small, fontWeight: "600" }}>{label}</Text></View>;
}

/** Shimmer placeholder that holds the row's space (no layout jump) and stops for reduced motion. */
export function Skeleton({ h = 56 }: { h?: number }) {
  const a = useRef(new Animated.Value(0.5)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | undefined, dead = false;
    AccessibilityInfo.isReduceMotionEnabled().then((rm) => {
      if (dead || rm) return;
      loop = Animated.loop(Animated.sequence([Animated.timing(a, { toValue: 1, duration: 700, useNativeDriver: true }), Animated.timing(a, { toValue: 0.5, duration: 700, useNativeDriver: true })]));
      loop.start();
    });
    return () => { dead = true; loop?.stop(); };
  }, [a]);
  return <Animated.View accessible={false} style={{ height: h, borderRadius: r.md, backgroundColor: c.muted, opacity: a }} />;
}

export function Row({ children, style, gap = s[3] }: { children: ReactNode; style?: ViewStyle; gap?: number }) {
  return <View style={[{ flexDirection: "row", alignItems: "center", gap }, style]}>{children}</View>;
}

/** Bottom sheet: Android back closes it, keyboard pushes it up, tapping the dim area dismisses. */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <Modal transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent navigationBarTranslucent>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : "height"} style={{ flex: 1 }}>
        <Pressable style={st.scrim} onPress={onClose} accessibilityLabel="Close" accessibilityRole="button" />
        <View style={st.sheet}>
          <Row style={{ justifyContent: "space-between", paddingHorizontal: s[4], paddingTop: s[2] }}>
            <T.h2>{title}</T.h2><IconButton icon="x" label="Close" onPress={onClose} />
          </Row>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: s[4], gap: s[4], paddingBottom: s[6] }}>{children}</ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

/** One tappable list row (min 56dp tall). */
export function ListItem({ children, onPress, label }: { children: ReactNode; onPress: () => void; label: string }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} android_ripple={{ color: c.muted }}
      style={({ pressed }) => [st.item, pressed && { backgroundColor: c.muted }]}>{children}</Pressable>
  );
}

/** Simple option picker in a sheet (used for country / state / GST rate), 48dp rows. */
export function Picker({ label, value, options, onChange, placeholder = "Select" }:
  { label: string; value: string; options: { value: string; label: string }[]; onChange: (v: string) => void; placeholder?: string }) {
  const [open, setOpen] = useState(false);
  const cur = options.find((o) => o.value === value);
  return (
    <View style={{ gap: s[1] }}>
      <Text style={st.label}>{label}</Text>
      <Pressable onPress={() => setOpen(true)} accessibilityRole="button" accessibilityLabel={`${label}: ${cur?.label ?? placeholder}`}
        style={[st.input, { flexDirection: "row", alignItems: "center", justifyContent: "space-between" }]}>
        <Text style={{ fontSize: font.body, color: cur ? c.ink : "#8a7f72" }}>{cur?.label ?? placeholder}</Text>
        <Icon n="chevron-down" color={c.ink2} />
      </Pressable>
      {open && (
        <Sheet title={label} onClose={() => setOpen(false)}>
          {options.map((o) => (
            <ListItem key={o.value} label={o.label} onPress={() => { onChange(o.value); setOpen(false); }}>
              <T.b style={{ flex: 1 }}>{o.label}</T.b>{o.value === value && <Icon n="check" color={c.primary} />}
            </ListItem>
          ))}
        </Sheet>
      )}
    </View>
  );
}

const st = StyleSheet.create({
  h1: { fontSize: font.h1, fontWeight: "700", color: c.ink, lineHeight: 30 },
  h2: { fontSize: font.h2, fontWeight: "700", color: c.ink },
  sub: { fontSize: font.sub, color: c.ink2 },
  b: { fontSize: font.body, fontWeight: "600", color: c.ink },
  card: { backgroundColor: c.surface, borderWidth: 1, borderColor: c.border, borderRadius: r.lg, padding: s[4], gap: s[3] },
  btn: { minHeight: MIN_TOUCH, paddingHorizontal: s[4], borderRadius: r.md, borderWidth: 1.5, borderColor: "transparent", flexDirection: "row", alignItems: "center", justifyContent: "center", gap: s[2], overflow: "hidden" },
  btnText: { fontSize: font.body, fontWeight: "600" },
  iconBtn: { width: MIN_TOUCH, height: MIN_TOUCH, alignItems: "center", justifyContent: "center", borderRadius: MIN_TOUCH / 2 },
  label: { fontSize: font.sub, fontWeight: "600", color: c.ink },
  hint: { fontSize: 14, fontWeight: "400", color: c.ink2 },
  input: { minHeight: MIN_TOUCH, paddingHorizontal: s[3], backgroundColor: c.surface, borderWidth: 1.5, borderColor: c.border, borderRadius: r.sm, fontSize: font.body, color: c.ink },
  errRow: { flexDirection: "row", gap: s[2], alignItems: "flex-start" },
  err: { color: c.danger, fontSize: font.sub, flex: 1 },
  notice: { borderRadius: r.sm, padding: s[3] },
  pill: { alignSelf: "flex-start", paddingHorizontal: 10, paddingVertical: 2, borderRadius: r.pill },
  scrim: { flex: 1, backgroundColor: c.scrim },
  sheet: { backgroundColor: c.bg, borderTopLeftRadius: r.sheet, borderTopRightRadius: r.sheet, maxHeight: "92%" },
  item: { minHeight: 56, flexDirection: "row", alignItems: "center", gap: s[3], backgroundColor: c.surface, borderWidth: 1, borderColor: c.border, borderRadius: r.md, padding: s[3] },
});
