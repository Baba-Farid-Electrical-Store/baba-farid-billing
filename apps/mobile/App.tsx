import { useEffect, useState, useSyncExternalStore } from "react";
import { ActivityIndicator, View } from "react-native";
import { DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createBottomTabNavigator } from "@react-navigation/bottom-tabs";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider, useSafeAreaInsets } from "react-native-safe-area-context";
import { StatusBar } from "expo-status-bar";
import * as SplashScreen from "expo-splash-screen";
import { Feather } from "@expo/vector-icons";
import { getUser, onAuth, restore } from "./src/api";
import { Login } from "./src/screens/Login";
import { NewBill } from "./src/screens/NewBill";
import { BillDetail, Bills } from "./src/screens/Bills";
import { Account } from "./src/screens/Account";
import { c } from "./src/theme";

SplashScreen.preventAutoHideAsync().catch(() => {});

const theme = { ...DefaultTheme, colors: { ...DefaultTheme.colors, background: c.bg, card: c.surface, text: c.ink, primary: c.primary, border: c.border } };
type BillsStack = { List: undefined; Detail: { id: number } };
const Tab = createBottomTabNavigator();
const Stack = createNativeStackNavigator<BillsStack>();

function BillsTab({ owner }: { owner: boolean }) {
  return (
    <Stack.Navigator screenOptions={{ headerShown: false, contentStyle: { backgroundColor: c.bg } }}>
      <Stack.Screen name="List">{({ navigation }) => <Bills open={(id) => navigation.navigate("Detail", { id })} />}</Stack.Screen>
      <Stack.Screen name="Detail" options={{ headerShown: true, title: "Bill", headerTintColor: c.ink, headerStyle: { backgroundColor: c.surface } }}>
        {({ route, navigation }) => <BillDetail id={route.params.id} owner={owner} onGone={() => navigation.goBack()} />}
      </Stack.Screen>
    </Stack.Navigator>
  );
}

function Main() {
  const user = useSyncExternalStore(onAuth, getUser)!;
  const top = useSafeAreaInsets().top;
  return (
    <View style={{ flex: 1, paddingTop: top, backgroundColor: c.bg }}>
      <Tab.Navigator screenOptions={{
        headerShown: false, tabBarActiveTintColor: c.primary, tabBarInactiveTintColor: c.ink2,
        tabBarLabelStyle: { fontSize: 12, fontWeight: "600" }, tabBarStyle: { height: 64, paddingTop: 6, paddingBottom: 8, borderTopColor: c.border }, sceneStyle: { backgroundColor: c.bg },
      }}>
        <Tab.Screen name="New bill" options={{ tabBarIcon: ({ color }) => <Feather name="plus-circle" size={24} color={color} /> }}>
          {({ navigation }) => <NewBill openBill={(id) => navigation.navigate("Bills", { screen: "Detail", params: { id } })} />}
        </Tab.Screen>
        <Tab.Screen name="Bills" options={{ tabBarIcon: ({ color }) => <Feather name="list" size={24} color={color} /> }}>{() => <BillsTab owner={user.role === "owner"} />}</Tab.Screen>
        <Tab.Screen name="Account" options={{ tabBarIcon: ({ color }) => <Feather name="user" size={24} color={color} /> }}>{() => <Account user={user} />}</Tab.Screen>
      </Tab.Navigator>
    </View>
  );
}

function Root() {
  const user = useSyncExternalStore(onAuth, getUser);
  const [ready, setReady] = useState(false);
  useEffect(() => { restore().finally(() => { setReady(true); SplashScreen.hideAsync().catch(() => {}); }); }, []);
  if (!ready) return <View style={{ flex: 1, backgroundColor: c.bg, justifyContent: "center" }}><ActivityIndicator color={c.primary} /></View>;
  return user ? <NavigationContainer theme={theme}><Main /></NavigationContainer> : <Login />;
}

export default function App() {
  return <SafeAreaProvider><StatusBar style="dark" /><Root /></SafeAreaProvider>;
}
