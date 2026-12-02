import { useRef, useState } from "react";
import { Linking, StyleSheet, View } from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import { Button, Card, ErrorText, T } from "../ui";
import { c, r, s } from "../theme";

/** Full-width camera with a framing guide. Calls onCode once, then stops listening. */
export function Scanner({ onCode, onClose }: { onCode: (code: string) => void; onClose: () => void }) {
  const [perm, ask] = useCameraPermissions();
  const done = useRef(false);
  const [err, setErr] = useState("");

  if (!perm) return null;
  if (!perm.granted) {
    return (
      <Card>
        <T.b>Camera access needed</T.b>
        <T.sub>Allow the camera to scan the serial number code. You can also type the serial instead.</T.sub>
        {!perm.canAskAgain
          ? <Button label="Open app settings" kind="ghost" icon="settings" onPress={() => Linking.openSettings()} />
          : <Button label="Allow camera" icon="camera" onPress={() => ask()} />}
        <Button label="Cancel" kind="ghost" onPress={onClose} />
      </Card>
    );
  }
  return (
    <View style={{ gap: s[3] }}>
      <View style={st.wrap} accessible accessibilityLabel="Camera preview. Point at the serial number code.">
        <CameraView style={StyleSheet.absoluteFill} facing="back"
          barcodeScannerSettings={{ barcodeTypes: ["qr", "code128", "ean13", "datamatrix", "code39"] }}
          onBarcodeScanned={(e) => { if (done.current || !e.data) return; done.current = true; onCode(e.data.trim()); }}
          onMountError={() => setErr("Camera couldn't start. Type the serial number instead.")} />
        <View pointerEvents="none" style={st.frame} />
      </View>
      <ErrorText>{err}</ErrorText>
      <Button label="Cancel scan" kind="ghost" onPress={onClose} />
    </View>
  );
}

const st = StyleSheet.create({
  wrap: { aspectRatio: 1, borderRadius: r.lg, overflow: "hidden", backgroundColor: "#000", alignItems: "center", justifyContent: "center" },
  frame: { width: "62%", aspectRatio: 1, borderWidth: 3, borderColor: "#fff", borderRadius: r.lg, opacity: 0.9 },
});
void c;
