import { useState } from "react";
import { Image, KeyboardAvoidingView, Platform, ScrollView, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { api, getServer, setServer } from "../api";
import { Button, Card, ErrorText, Field, T, msg } from "../ui";
import { c, r, s } from "../theme";

export function Login() {
  const [u, setU] = useState(""), [p, setP] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [server, setSrv] = useState(getServer()), [showSrv, setShowSrv] = useState(!getServer());
  const go = async () => {
    setBusy(true); setErr("");
    try { await setServer(server); await api.login(u.trim(), p); } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: c.bg }}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: "center", padding: s[4] }} keyboardShouldPersistTaps="handled">
          <Card style={{ padding: s[5], gap: s[4] }}>
            <Image source={require("../../assets/logo.png")} accessibilityLabel="Baba Farid Electrical Store logo"
              style={{ width: 88, height: 88, borderRadius: 44, alignSelf: "center", borderWidth: 1, borderColor: c.border }} />
            <View style={{ alignItems: "center", gap: s[1] }}>
              <T.h1>Baba Farid Electrical Store</T.h1>
              <T.sub>Sign in to start billing</T.sub>
            </View>
            <Field label="Username" value={u} onChangeText={setU} autoCapitalize="none" autoCorrect={false} autoComplete="username" textContentType="username" returnKeyType="next" />
            <Field label="Password" value={p} onChangeText={setP} secureTextEntry autoComplete="current-password" textContentType="password" returnKeyType="go" onSubmitEditing={go} />
            {showSrv && <Field label="Server address" hint="from the shop owner" value={server} onChangeText={setSrv} autoCapitalize="none" autoCorrect={false} keyboardType="url" placeholder="https://billing.example.com" />}
            <ErrorText>{err}</ErrorText>
            <Button label={busy ? "Signing in…" : "Sign in"} busy={busy} disabled={!u || !p || !server.trim()} onPress={go} />
            {!showSrv && <Button kind="ghost" small label="Change server" onPress={() => setShowSrv(true)} />}
          </Card>
          <View style={{ height: r.sm }} />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
