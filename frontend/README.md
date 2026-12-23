# AgriForge Frontend

React 19 + Vite single-page application for AgriForge crop disease detection, weather risk analysis, farm management, and report history.

---

## Tech Stack

- **Framework:** React 19, React Router DOM 7
- **Build & Tooling:** Vite 8, Oxlint
- **Styling:** Custom CSS (`src/App.css`, `src/index.css`)
- **HTTP Client:** Axios (`src/services/api.js`) with JWT bearer injection and `401` redirect handling
- **Icons:** `lucide-react`

---

## Scripts

```bash
npm ci          # Install exact dependencies
npm run dev     # Start Vite dev server on http://localhost:5173
npm run lint    # Run Oxlint across src/
npm run build   # Build production bundle into dist/
npm run preview # Preview the production build locally
```

---

## API Proxy & Environment Variables

By default (`VITE_API_URL` unset), the frontend issues same-origin requests to `/api/v1/*` and `/uploads/*`:

- **Local development (`vite.config.js`):** Vite proxies `/api` and `/uploads` to `http://127.0.0.1:8000` (override with `VITE_DEV_API_TARGET`).
- **Docker / Production (`nginx.conf`):** Nginx serves the static SPA and proxies `^~ /api/` and `^~ /uploads/` to `http://backend:8000`.
- **Cross-origin deployment:** Set `VITE_API_URL` at build time (for example, `https://api.example.com`).

---

## Deployment (Vercel)

This Vite SPA deploys directly to **Vercel** using [`vercel.json`](vercel.json) (configured with `buildCommand`, `outputDirectory: "dist"`, SPA rewrites, and security headers).

- Set the Vercel **Root Directory** to `frontend`.
- Set `VITE_API_URL` to your publicly hosted FastAPI backend URL (no trailing slash).
- Add the deployed Vercel origin to `ALLOWED_ORIGINS` on the backend.

> **Backend & Database:** Do **not** deploy `backend/` or PostgreSQL to Vercel serverless functions. Host the FastAPI + PyTorch + CrewAI backend on a container host (Docker Compose, Render, Railway, Fly.io, AWS, or GCP) with managed PostgreSQL 16.

---

## Project Structure

```text
frontend/
├── public/              Static assets (favicon, icons)
├── src/
│   ├── components/      Shared UI (Layout, ProtectedRoute, WeatherCard, TreatmentPlanCard, etc.)
│   ├── context/         AuthProvider, authContextObject, and useAuth hook
│   ├── pages/           Landing, Login, Register, Dashboard, Farms, Analyze, History
│   ├── services/        Axios API client and endpoint wrappers (api.js)
│   ├── utils/           Formatting and UI helper functions
│   ├── App.jsx          Route definitions
│   └── main.jsx         Application entrypoint
├── Dockerfile           Multi-stage Node 22 -> Nginx 1.27 build
├── nginx.conf           SPA fallback and backend reverse-proxy rules
└── vite.config.js       Vite plugins and dev proxy configuration
```
