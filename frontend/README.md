# TraceReady frontend

React + TypeScript + Vite interface for the governed Phase 4 API.

```powershell
npm install
npm run dev
npm run test
npm run build
```

The browser calls only the local TraceReady API through relative `/requests` and `/kpis` routes. Vite proxies these to `http://127.0.0.1:8000` during development. No external fonts, analytics, or runtime services are used.
