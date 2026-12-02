# Baba Farid Billing (mobile-first PWA)

React + Vite + TypeScript client for the Baba Farid Invoicing API. No UI library; design tokens live in `src/index.css`.

## Run (Windows PowerShell)
```powershell
npm ci
npm run dev        # http://localhost:5173, /api is proxied to http://localhost:8000
```
Start the backend first (`uvicorn app.main:app_factory --factory --port 8000`). Open `http://<PC-IP>:5173` on your phone for testing. The camera (serial scan) and "Add to Home Screen" need **HTTPS** — use the same Tailscale / Cloudflare Tunnel hostname as the backend.

## Production
```powershell
copy .env.example .env     # set VITE_API_URL to your HTTPS API origin
npm run build              # outputs dist/
```
Serve `dist/` over HTTPS (e.g. Caddy), and add that origin to the backend's `CORS_ORIGINS` (or serve both behind one host and keep `VITE_API_URL=/api` with a `/api` reverse-proxy rule that strips the prefix).

## Screens
Sign in · New bill (customer → items → draft or confirm) · Bills list/search · Bill detail (confirm, PDF, owner-only draft delete) · Account.

## Quality checks
```powershell
npm run lint
npm run typecheck
npm test           # Vitest: auth storage, refresh single-flight, error mapping
npm run build
```
Hosting on Vercel: see `docs/deployment.md` (a `vercel.json` with security headers is included).
