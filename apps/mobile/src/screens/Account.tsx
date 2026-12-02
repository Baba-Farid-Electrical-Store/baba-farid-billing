import { Alert, Image, ScrollView, View } from "react-native";
import { api, getServer, User } from "../api";
import { Button, Card, Pill, Row, T } from "../ui";
import { c, s } from "../theme";

export function Account({ user }: { user: User }) {
  return (
    <ScrollView contentContainerStyle={{ padding: s[4], gap: s[4] }}>
      <T.h1>Account</T.h1>
      <Card>
        <Row>
          <Image source={require("../../assets/logo.png")} style={{ width: 48, height: 48, borderRadius: 24, borderWidth: 1, borderColor: c.border }} accessibilityIgnoresInvertColors />
          <View style={{ flex: 1 }}><T.b>{user.username}</T.b><T.sub>{getServer()}</T.sub></View>
          <Pill label={user.role} />
        </Row>
        <Button kind="danger" icon="log-out" label="Sign out" onPress={() => Alert.alert("Sign out?", "You'll need your password to sign in again.", [
          { text: "Cancel", style: "cancel" }, { text: "Sign out", style: "destructive", onPress: () => api.logout() }])} />
      </Card>
    </ScrollView>
  );
}
