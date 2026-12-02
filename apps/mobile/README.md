# Baba Farid Billing: Android app

Native Android app (Expo / React Native, TypeScript) for the Baba Farid Invoicing API. Same flow as the web app: sign in, new bill (customer with GSTIN auto-fill, items by Havells item code, serial scan), bills list, bill detail with confirm / delete draft / share PDF.

Native extras over the web app: tokens in the Android Keystore (expo-secure-store), real camera scanner for serial QR/barcodes, PDF shared through the Android share sheet (WhatsApp, print, save), pull-to-refresh, Android back button closes sheets. Design: your logo, sepia/brown palette from the web app, 48dp touch targets, 8dp gaps, vector icons, skeleton loading.

## Run on your phone (development)
```powershell
cd apps/mobile
npm ci
npx expo start
```
Install **Expo Go** from the Play Store, scan the QR code. On the sign-in screen enter your server address (`https://...`; the backend must be reachable from the phone, e.g. your Tailscale or Cloudflare Tunnel hostname).

## Build an installable APK (no Android Studio needed)
```powershell
npm install -g eas-cli
eas login
eas build -p android --profile preview     # gives a download link to an .apk to install on the shop phones
```
`--profile production` builds an .aab for the Play Store. The Android package is `com.manpindersingh.babafaridbilling` (set in `app.json`; change it before the first Play Store upload, because it can't change later).

## Notes
- HTTPS only: release builds block plain `http://` servers on purpose.
- The server address is remembered; set a default at build time with `EXPO_PUBLIC_API_URL` (see `.env.example`).
- Icon and splash are made from your 196px logo, so they are slightly soft on high-density screens. Send a larger logo (1024px) and replace `assets/icon.png`, `adaptive-icon.png`, `splash-icon.png`.
- Needs the updated backend (customer GST / state / country endpoints).
- Not yet run on a real device or emulator from here: the JavaScript bundles and type-checks cleanly, but please test one full bill (including the scanner and PDF share) before rolling out.
