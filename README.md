# AgriForge

**AI-assisted crop disease detection and field intelligence for tomato and potato growers.**

AgriForge combines a fine-tuned EfficientNet-B0 image classifier, a weather-risk
engine, a global statistical weather forecast, and an optional CrewAI/Ollama
report layer behind a FastAPI + React stack. It is built to be runnable without
paid services: missing weather, LLM, or forecast artifacts degrade gracefully
instead of breaking the request.

[![CI](https://github.com/Praveen-code28/AgriForge/actions/workflows/ci.yml/badge.svg)](https://github.com/Praveen-code28/AgriForge/actions/workflows/ci.yml)

---

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Quick start with Docker](#quick-start-with-docker)
- [Local development](#local-development)
- [Configuration](#configuration)
- [Database and migrations](#database-and-migrations)
- [Machine learning](#machine-learning)
- [API reference](#api-reference)
- [Testing and quality](#testing-and-quality)
- [Security notes](#security-notes)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Project layout](#project-layout)
- [Documentation](#documentation)
- [License](#license)

---

## What it does

- **Disease detection** — 13-class EfficientNet-B0 classifier covering 10 tomato
  and 3 potato classes, returning top-3 predictions, per-class remedies, and a
  top-1/top-2 confidence margin.
- **Treatment guidance** — curated, country-aware treatment knowledge base with
  symptoms, actions, and safe-use reminders.
- **Weather intelligence** — current conditions and short forecast via
  Open-Meteo (no key required) with optional OpenWeatherMap enrichment; computes
  disease spread risk, spray windows, recovery probability, and a crop-health
  score.
- **Global ML weather forecast** — scikit-learn models that predict
  temperature and precipitation at +1/+3/+7 days from latitude/longitude,
  trained on real Open-Meteo historical data. Additive and location-aware.
- **Combined analysis** — one request returns disease + treatment + weather +
  a combined advisory, and persists a report.
- **AI report (optional)** — CrewAI pipeline with an Ollama/OpenAI-compatible
  model, plus a deterministic fallback when no LLM is configured.
- **Accounts and farms** — JWT auth, per-user farm records, upload history, and
  strict per-user data isolation.
- **Web app** — React 19 + Vite SPA with landing, auth, dashboard,
  farms, analyze, and history views.

## Architecture

```mermaid
flowchart LR
    U[Farmer / Browser] -->|HTTPS| N[Nginx<br/>static SPA + reverse proxy]
    N -->|/api, /uploads| A[FastAPI<br/>uvicorn]
    A --> DB[(PostgreSQL 16)]
    A --> FS[(Uploads volume)]
    A --> DL[EfficientNet-B0<br/>checkpoint]
    A --> W[Open-Meteo<br/>+ optional OpenWeather]
    A --> F[Global ML forecast<br/>scikit-learn artifacts]
    A -. optional .-> L[CrewAI<br/>Ollama / OpenAI-compatible]
    subgraph Docker Compose
        N
        A
        DB
        FS
    end
```

Request flow for `POST /api/v1/analysis/complete`:

1. Validate and store the uploaded image (size, content type, magic bytes).
2. Run CNN inference off the async event loop (thread pool).
3. Resolve location, fetch weather, and run rule-based risk analysis.
4. Optionally attach the global ML forecast.
5. Persist prediction, weather analysis, and report in one transaction.
6. Return disease, treatment, weather, and combined results.

## Tech stack

| Layer | Technology |
|-------|------------|
| API | FastAPI, Uvicorn, Pydantic v2 |
| Auth | JWT (`python-jose`), bcrypt |
| Database | PostgreSQL 16, SQLAlchemy 2, Alembic |
| Vision | PyTorch, timm, EfficientNet-B0, Albumentations |
| Forecast | scikit-learn, pandas, joblib |
| AI reports | CrewAI, Ollama / OpenAI-compatible endpoints |
| Frontend | React 19, Vite, Axios, React Router, Custom CSS |
| Runtime | Docker Compose, Nginx, Node 22 build stage |
| CI | GitHub Actions (pytest + coverage, lint, build, compose config) |

## Quick start with Docker

Prerequisites: Docker Desktop (or Docker Engine + Compose v2).

```bash
git clone https://github.com/Praveen-code28/AgriForge.git
cd AgriForge

# Optional but recommended: create a local env file.
cp .env.example .env
# Set SECRET_KEY, POSTGRES_PASSWORD, and optionally OPENWEATHER_API_KEY.

docker compose up -d --build
```

Open:

- App: <http://localhost:8080>
- API docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/api/v1/health>

The backend entrypoint runs `alembic upgrade head` before starting Uvicorn, and
all three services expose health checks. Model artifacts are **not baked into
the image**; Compose bind-mounts `./checkpoints` and `./models` read-only. If
they are absent, the API still starts with graceful fallbacks.

```bash
# Logs
docker compose logs -f backend

# Stop without deleting data
docker compose down

# Optional local LLM (then set LLM_BASE_URL=http://ollama:11434/v1)
docker compose --profile ollama up -d
```

> The Compose file forces `ALLOW_SQLITE_FALLBACK=false` and an explicit
> `postgresql+psycopg2://` URL so a database outage fails loudly instead of
> silently writing to SQLite.

## Local development

Prerequisites: Python 3.11+, Node 20/22+, PostgreSQL 14+ (or accept the
development SQLite fallback).

### Backend

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
pip install -r requirements-dev.txt

cp .env.example .env        # edit DATABASE_URL, SECRET_KEY, etc.
alembic upgrade head        # PostgreSQL only; SQLite is created automatically
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

With `ALLOW_SQLITE_FALLBACK=true`, the API falls back to `agriforge.db` when
PostgreSQL is unreachable. That is convenient locally and intentionally
disabled in Docker.

### Frontend

```bash
cd frontend
npm ci
npm run dev
```

Vite serves <http://localhost:5173> and proxies `/api` and `/uploads` to
`http://127.0.0.1:8000`. Override the target with `VITE_DEV_API_TARGET` or point
the SPA at another origin with `VITE_API_URL` at build time.

## Configuration

All settings are environment variables (see [`.env.example`](.env.example)).
Secrets belong in `.env`, which is gitignored.

| Variable | Default | Purpose |
|----------|---------|---------|
| `DATABASE_URL` | `postgresql+psycopg2://postgres:postgres@localhost:5432/agriforge` | SQLAlchemy URL. Bare `postgres://` and `postgresql://` are normalized to the psycopg2 driver. |
| `ALLOW_SQLITE_FALLBACK` | `true` | Fall back to SQLite when PostgreSQL is down. Use `false` in production/Docker. |
| `SECRET_KEY` | insecure placeholder | JWT signing key. Set a long random value in production. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Access-token lifetime. |
| `ALLOWED_ORIGINS` | localhost dev origins | Comma-separated CORS allowlist. |
| `UPLOAD_DIR` | `uploads` | Image storage directory. |
| `MAX_UPLOAD_SIZE_MB` | `10` | Maximum upload size. |
| `MODEL_PATH` | `checkpoints/agriforge_crop_health_v1.pth` | Disease checkpoint path. |
| `KNOWLEDGE_BASE_PATH` | `ml/weather/knowledge` | Treatment/weather knowledge base. |
| `OPENWEATHER_API_KEY` | empty | Optional weather enrichment. |
| `ML_FORECAST_ENABLED` | `true` | Enable the global ML forecast layer. |
| `ML_FORECAST_MODEL_PATH` | `models/weather` | Forecast artifact directory. |
| `ML_FORECAST_SUPPORTED_RADIUS_KM` | `500` | Geographic domain limit for forecasts. |
| `LLM_PROVIDER` / `LLM_MODEL` | `ollama` / `qwen2.5:7b` | CrewAI model selection. |
| `LLM_API_KEY` | empty | Empty means deterministic report fallback. |
| `LLM_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama or OpenAI-compatible endpoint. |
| `RATE_LIMIT_ENABLED` | `true` | Per-process auth rate limiting. |
| `AUTH_RATE_LIMIT_ATTEMPTS` | `20` | Auth attempts per window. |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `300` | Rate-limit window. |

Startup validation logs missing optional services without printing secret
values. A missing `SECRET_KEY` or database URL is surfaced as a configuration
warning/error.

## Database and migrations

Alembic owns the PostgreSQL schema. The single initial migration creates users,
farms, predictions, weather analyses, and analysis reports.

```bash
alembic upgrade head
alembic revision --autogenerate -m "describe change"
alembic downgrade -1
```

`init_db()` only calls `create_all()` for SQLite (local convenience). For
PostgreSQL it verifies connectivity and leaves schema management to Alembic, so
migrations remain the single source of truth in production.

## Machine learning

### Disease classifier

- **Model:** EfficientNet-B0 (`timm`) with a 13-class head.
- **Classes:** 10 tomato + 3 potato, including healthy classes.
- **Input:** leaf image, resized/augmented at inference time.
- **Output:** top-3 predictions with confidences and remedies, plus a
  top1−top2 margin (`confidence_interval`).
- **Checkpoint:** `checkpoints/agriforge_crop_health_v1.pth`, intentionally not
  committed. The checkpoint stores its own class list, so inference does not
  need the dataset directory.

Training and evaluation live in `backend/disease_detection/`. The shipped
checkpoint was validated on 195 held-out-split images with 195/195 top-1
agreement; treat this as a sanity check, not a substitute for an independent
field dataset (the split may contain augmented duplicates).

### Global weather forecast

```bash
python -m ml.prediction.train --out models/weather
```

A `(target, horizon)` model is kept only when its MAE beats both persistence and
climatology baselines on a temporal test and held-out locations. Artifacts are
gitignored; when absent or out of domain, the API returns
`ml_forecast.available = false` and continues with rule-based weather.

### AI report layer

`POST /api/v1/analysis/ai-report` runs the CrewAI pipeline when an LLM is
configured. Without `LLM_API_KEY` (or when the provider is unreachable), it
returns a deterministic synthesis and marks `ai_report_source` accordingly, so
the UI never blocks on an external model.

## API reference

Base path: `/api/v1`. Interactive docs at `/docs`.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | — | Liveness/readiness; `503` when the database is unavailable. |
| POST | `/auth/register` | — | Create an account. |
| POST | `/auth/login` | — | OAuth2 password form; returns a bearer token. |
| GET | `/users/me` | Bearer | Current user. |
| POST | `/farms` | Bearer | Create a farm. |
| GET | `/farms` | Bearer | List the user's farms. |
| GET | `/farms/{id}` | Bearer | Get one farm (404 for other users). |
| POST | `/predictions/disease` | Bearer | Image → top-3 disease predictions. |
| GET | `/predictions/history` | Bearer | Paginated prediction history. |
| GET | `/predictions/{id}` | Bearer | Single prediction. |
| GET | `/predictions/{id}/report` | Bearer | Persisted combined report. |
| POST | `/analysis/weather` | Bearer | Weather risk for a crop/disease/location. |
| POST | `/analysis/complete` | Bearer | **Primary** disease + treatment + weather + report. |
| POST | `/analysis/ai-report` | Bearer | Combined analysis plus CrewAI/deterministic narrative. |
| POST | `/analysis/yield` | Bearer | Rule-based yield estimate from soil inputs. |
| POST | `/prediction/forecast` | Bearer | Global ML temperature/precipitation forecast. |
| GET | `/metadata/supported-crops` | — | Supported crops and out-of-domain advisory. |

Uploaded images are served from `/uploads/<filename>`.

## Testing and quality

```bash
# Full backend suite with coverage (needs requirements-dev.txt)
pytest tests -q --cov=backend.app --cov=ml --cov-report=term-missing

# Frontend
cd frontend
npm run lint
npm run build
```

- Backend: **102 tests passing**, **65%** statement coverage. Tests mock model
  inference and external HTTP, so no checkpoint or API key is required.
- Frontend: `oxlint` passes with **0 warnings and 0 errors**, and the
  production build succeeds.
- CI runs pytest + coverage, frontend lint/build, and `docker compose config`.
- A black-box pass against a running API covered auth, ownership isolation,
  uploads, real inference, analysis, reports, yield, and forecast flows.

See [`docs/QUALITY_REPORT.md`](docs/QUALITY_REPORT.md) for the QA scope, bug
fixes, evidence, and known gaps.

## Deployment architecture

| Component | Recommended hosting | Vercel compatible? |
|-----------|---------------------|--------------------|
| `frontend/` (React 19 + Vite SPA) | **Vercel** (`frontend/vercel.json`) | **Yes** |
| `backend/` (FastAPI, PyTorch, CrewAI, uploads) | Container host (Docker Compose, Render, Railway, Fly.io) | **No** (ML weights, image size, persistent uploads) |
| Database (PostgreSQL 16) | Managed PostgreSQL (RDS, Neon, Supabase, Railway) | **No** (persistent DB) |
| `ollama` (optional local LLM) | GPU/container host or external OpenAI-compatible API | **No** |

When deploying `frontend/` to Vercel:

1. Set the project **Root Directory** to `frontend`.
2. Set `VITE_API_URL` to the deployed FastAPI backend origin (e.g., `https://api.example.com`).
3. Include the Vercel domain in the backend's `ALLOWED_ORIGINS` environment variable.

## Security notes

- Passwords are bcrypt-hashed; passwords longer than bcrypt's 72-byte limit are
  rejected at validation time rather than failing with a 500.
- Tokens include `iat` and a token type; expired/invalid tokens return `401`.
- Every farm/prediction/report query is scoped to the authenticated user;
  cross-user IDs return `404`.
- Upload filenames are generated server-side and sanitized; content type and
  image validity are checked before inference.
- Responses include CSP, `X-Frame-Options`, `X-Content-Type-Options`,
  `Referrer-Policy`, and no-store behavior for auth responses.
- Containers run as a non-root user; the database is not published to the host
  by Compose.
- `.env`, databases, uploads, datasets, and model weights are gitignored.

Report vulnerabilities privately rather than opening a public issue with
exploit details.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Backend exits on startup in Docker | PostgreSQL not ready or wrong credentials | `docker compose logs db backend`; ensure `POSTGRES_*` match |
| `ModuleNotFoundError: psycopg` | Bare `postgresql://` URL with psycopg2 installed | Use `postgresql+psycopg2://` or rely on the built-in normalization |
| Health returns `503` | Database unreachable | Check `DATABASE_URL`, container health, and `ALLOW_SQLITE_FALLBACK` |
| Uploaded image 404 through the proxy | Nginx regex location shadowing `/uploads/` | Keep `location ^~ /uploads/` in `frontend/nginx.conf` |
| Predictions are mock/fallback | Checkpoint missing | Place the `.pth` in `checkpoints/` or mount it into the container |
| Weather section skipped | No coordinates/API key and Open-Meteo unreachable | Provide `lat`/`lon` or `OPENWEATHER_API_KEY`; check outbound network |
| AI report is deterministic | No `LLM_API_KEY` or Ollama not running | Start Ollama and set `LLM_BASE_URL`/`LLM_MODEL` |
| Forecast `available: false` | No artifacts or location outside 500 km domain | Train artifacts or accept rule-based fallback |
| `torch` install is huge | CUDA wheels pulled from PyPI | Build with `TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu` |

## Limitations

- The classifier supports **tomato and potato only**. Other crops may be
  misclassified; the out-of-domain check is a lightweight confidence/margin
  heuristic, not a separate model.
- The 195/195 validation is a split sanity check, not an independent field
  accuracy claim.
- Weather risk is **rule-based**; the ML layer is a statistical forecast, not a
  physics simulation.
- Geocoding uses the free Open-Meteo geocoder. Rural addresses may resolve to a
  nearby town; coordinates are never invented.
- The LLM report is advisory. It is not a diagnosis and does not replace a local
  agricultural extension officer.
- Rate limiting is in-memory and per process; use a shared store behind multiple
  replicas.
- The model checkpoint and forecast artifacts are not in git and must be
  supplied separately.

## Project layout

```text
backend/
  app/                 FastAPI app (api, core, db, ml, models, repositories, services)
  disease_detection/   CNN training, evaluation, inference
ml/
  weather/             Weather rules, knowledge base, location resolution
  prediction/          Global ML forecast training and inference
frontend/              React + Vite + Tailwind SPA and Nginx config
alembic/               Database migrations
docker/                Container entrypoint scripts
tests/                 Pytest suite
docs/                  Architecture, reports, and QA documentation
checkpoints/           Disease weights (gitignored)
models/                Forecast artifacts (gitignored)
```

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — system design and data flow
- [`docs/QUALITY_REPORT.md`](docs/QUALITY_REPORT.md) — QA scope, fixes, evidence
- [`docs/reports/`](docs/reports/) — historical audits and analyses

## License

See [LICENSE](LICENSE).
