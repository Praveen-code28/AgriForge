# AgriForge — Quality Assurance Report

**Date:** 2026-12-08
**Scope:** Full-repository QA pass — audit, bug fixes, white-box and black-box
testing, Docker Compose runtime, security review, documentation.
**Repository:** <https://github.com/Praveen-code28/AgriForge>
**Branch:** `main`

---

## 1. Executive summary

The repository was reviewed end to end and exercised through unit/integration
tests, a live API black-box suite, a browser walkthrough, and a real Docker
Compose deployment. Eight defects and several hardening gaps were fixed. The
backend suite passes with 98 tests and 65% statement coverage; the frontend
lints and builds; and the Compose stack reaches a healthy state with PostgreSQL,
Alembic migrations, real CNN inference, real weather data, and the ML forecast
layer.

No fabricated results were introduced. External services without credentials
(OpenWeatherMap, Ollama) are documented as optional fallbacks rather than
claimed as tested integrations.

### Status at a glance

| Area | Status | Evidence |
|------|--------|----------|
| Backend automated tests | **PASS** | 94 passed, 65% coverage |
| Frontend lint | **PASS (1 warning)** | `oxlint`, pre-existing fast-refresh warning |
| Frontend production build | **PASS** | Vite build, 332.89 kB JS / 20.65 kB CSS |
| Live API black-box suite | **PASS** | 34/34 checks |
| Browser UX walkthrough | **PASS** | Desktop + mobile, 0 console errors |
| Docker Compose runtime | **PASS** | 3/3 services healthy, migrations applied |
| Docker end-to-end analysis | **PASS** | Real image, real weather, persisted report |
| Uploads proxy | **PASS (fixed)** | Was 404; now 200 after Nginx fix |
| Security review | **PASS with notes** | No tracked secrets; local `.env` excluded |
| Independent field accuracy | **NOT TESTED** | No independent field dataset available |
| Live LLM provider | **NOT TESTED** | Ollama not running during QA |
| Load / soak testing | **NOT TESTED** | Out of scope for this pass |

---

## 2. Environment

| Component | Version / detail |
|-----------|------------------|
| OS | Windows (Docker Desktop backend) |
| Python | 3.11 virtual environment |
| Node | 22.x |
| PostgreSQL | 16-alpine (container) |
| Docker Compose | Compose v2 |
| Backend image | 805 MB (CPU-only torch/torchvision, no datasets) |
| Frontend image | 21 MB |
| Inference | Shipped checkpoint `checkpoints/agriforge_crop_health_v1.pth` (48 MB) |

---

## 3. Defects found and fixed

### 3.1 Functional bugs

| # | Defect | Impact | Fix |
|---|--------|--------|-----|
| 1 | `analysis_service.py` had broken indentation/syntax at the confidence step | Combined analysis could not import/run | Repaired control flow; `confidence_interval` is now the top1−top2 margin |
| 2 | Docker/Alembic failed with `ModuleNotFoundError: No module named 'psycopg'` | Backend could not start against PostgreSQL | Normalize `postgres://` and `postgresql://` to `postgresql+psycopg2://` in `Settings`; Compose URL made explicit |
| 3 | Uploaded images returned **404** through Nginx | Broken thumbnails/history images in the Compose deployment | Nginx regex asset location shadowed the prefix; changed to `location ^~ /api/` and `location ^~ /uploads/` |
| 4 | CNN inference called `build_model(pretrained=True)` | Cold start attempted a Hugging Face download and could fail offline | `build_model(pretrained=False)`; the checkpoint overwrites all weights |
| 5 | History UI expected nonexistent response fields (`combined.summary`, `treatment.recommendation`, `weather.summary`) | Blank/incorrect report cards | Rewired to the actual API contract and verified live |
| 6 | Analyze page required a raw numeric farm ID | Confusing UX and easy invalid input | Optional farm dropdown populated from `listFarms()` |
| 7 | `index.html` still titled `frontend` | Unprofessional browser tab | Title + meta description updated |
| 8 | `_create_engine()` checked only `postgresql://`/`postgres://`, but `Settings` normalizes to `postgresql+psycopg2://` | Docker silently used SQLite and ignored `ALLOW_SQLITE_FALLBACK=false`; Postgres appeared healthy but received no API writes | Classify the URL with SQLAlchemy `make_url().get_backend_name()`; explicit-driver Postgres now enters the Postgres branch and fails fast when fallback is disabled |

### 3.2 Hardening changes

- Added `ALLOW_SQLITE_FALLBACK` (default `true` locally, forced `false` in
  Compose). `init_db()` only runs `create_all()` for SQLite; PostgreSQL schema is
  owned by Alembic.
- Health endpoint now returns **503** when the database is unavailable.
- bcrypt inputs are validated against the 72-byte limit; malformed hashes fail
  verification cleanly instead of raising.
- JWTs include `iat` and a token type; invalid/expired tokens return 401.
- Pydantic schemas bound pagination, coordinates, upload sizes, and password
  length.
- Upload handling validates size, declared content type, and actual image bytes;
  filenames are generated server-side.
- CPU-bound inference and blocking HTTP calls run in a thread pool.
- In-memory metrics store is bounded; `created_at` formatting is None-safe.
- Weather HTTP calls use explicit 10-second timeouts and UTC-aware datetimes.
- Replaced dummy geocoding with the free Open-Meteo geocoder; coordinates no
  longer fabricate district/state names.
- Frontend defaults to same-origin API (`VITE_API_URL || ''`), with Vite and
  Nginx proxies for `/api` and `/uploads`.
- Removed misleading behavior: hardcoded-soil auto-yield call/card, simulated
  timer progress, and the "Demo Mode" label (renamed "Execution Metrics").

### 3.3 Docker and dependency changes

- CPU-only `torch` **and** `torchvision` from the PyTorch CPU index. Installing
  only torch let `timm` pull CUDA torchvision, inflating the image to 12.2 GB;
  the current backend image is 805 MB.
- Backend runs as a non-root user; entrypoint applies `alembic upgrade head`
  with bounded retries before starting Uvicorn.
- PostgreSQL 16 with health check and named `pgdata` volume; uploads use a named
  volume; model weights are bind-mounted read-only and never baked in.
- Frontend is a multi-stage Node 22 → Nginx 1.27 build.
- `opencv-python-headless` replaces GUI OpenCV (Albumentations already requires
  the headless variant).
- CI uses a minimal `requirements-ci.txt` (no torch/timm/OpenCV) because tests
  mock inference.

### 3.4 Repository hygiene

- Relocated stale audit reports to `docs/reports/` and `ARCHITECTURE.md` to
  `docs/`.
- Removed a tracked 16 MB `structure.txt` dump and eight zero-byte planning
  documents.
- Extended `.gitignore` for coverage artifacts, repo dumps, databases, uploads,
  and model weights.

---

## 4. Test evidence

### 4.1 Backend test suite

```text
pytest tests -q --cov=backend.app --cov=ml --cov-report=term-missing
98 passed, 2 warnings in 63.27s
TOTAL 3254 statements, 1139 missed, 65% coverage
```

Highlights:

- `tests/test_reliability.py` — 33 regression tests covering confidence margins,
  bcrypt limits, geocoding non-fabrication, HTTP timeouts, DB initialization,
  upload/pagination/ownership validation, skipped-weather handling, database URL
  normalization for `postgres://`, `postgresql://`, explicit psycopg2, and SQLite
  URLs, and engine selection that refuses a silent SQLite fallback for
  explicit-driver PostgreSQL URLs.
- Existing suites cover API contracts, auth/security, treatment plans, weather
  analysis, ML forecast, and the AI analysis service.

Coverage is intentionally reported as-is. The lowest-covered areas are the LLM
provider paths, CNN training utilities, and parts of the weather rule engine
that require live external data.

### 4.2 Live API black-box suite

A separate harness ran **34/34** checks against a local Uvicorn instance with the
real checkpoint and a SQLite test database:

- Registration, duplicate email, weak-password rejection, login success/failure,
  and rate limiting.
- Farm create/list/get, ownership isolation (cross-user access returns 404).
- Real image upload and inference; top-3 shape, confidence, and remedies.
- History pagination and bounds; single prediction retrieval.
- Non-image and oversized upload rejection; path-traversal filename
  sanitization.
- Weather analysis success and validation errors.
- Complete analysis, persisted report retrieval, and deterministic AI fallback
  (`ai_report_source="deterministic_fallback"`).
- Yield endpoint validation and response shape.
- ML forecast `available: true` for an in-domain location.
- Cross-user data isolation.

### 4.3 Browser walkthrough (Playwright)

Verified against Vite dev server:

- Landing page, register, login, logout.
- Dashboard load and navigation.
- Farm creation.
- Analyze: upload an image and render disease/treatment/weather results.
- History list, detail view, and report rendering after the contract fix.
- Mobile viewport 390×844: navigation toggle works.
- Final console error count: **0** (after fixing the history contract and
  removing the raw farm-ID input).

### 4.4 Model sanity check

- 195 images (15 per class, validation split), shipped checkpoint: **195/195
  top-1 correct**.
- Caveat: the split may contain augmented duplicates, so this is a pipeline
  sanity check, not an independent accuracy estimate.

### 4.5 Docker Compose

```text
agriforge-backend-1    Up (healthy)    8000/tcp
agriforge-db-1         Up (healthy)    5432/tcp
agriforge-frontend-1   Up (healthy)    80/tcp
```

Verified:

- `alembic upgrade head` applied `001_initial` on PostgreSQL.
- Runtime engine check inside the container: `backend=postgresql`, `host=db`,
  `database=agriforge`, `is_sqlite=false`; no SQLite file exists in `/app`.
- A user registered through the API was read back with `psql` from the `users`
  table, and a prediction was counted in Postgres — confirming writes reach
  PostgreSQL rather than a fallback database.
- `GET /api/v1/health` → `200` with `database`, `dl_model`, `weather_service`,
  `llm`, and `search` fields.
- Frontend root → `200`, correct title.
- `GET /api/v1/health` through the Nginx proxy → `200`.
- `GET /uploads/<file>.jpg` through the proxy → `200` after the `^~` fix
  (previously `404`; direct backend access was already `200`).
- Black-box smoke inside Compose: register → login → farm → real prediction
  (potato early blight, confidence 0.99996) → history → prediction detail.
- Full `/analysis/complete` inside Compose: real Open-Meteo data (temperature,
  humidity, wind, 2-day forecast), ML forecast `available: true`, persisted
  analysis report retrievable at `/predictions/{id}/report`.
- `docker compose down` leaves the `pgdata` and `uploads` volumes intact.

---

## 5. Security review

### 5.1 Findings addressed

- SQL injection: SQLAlchemy parameterized queries throughout; no raw SQL string
  interpolation in request paths.
- IDOR: all farm/prediction/report reads are scoped by `user_id`; tests confirm
  cross-user access returns 404.
- Path traversal: uploads use generated filenames; client-supplied names are not
  used for storage.
- Password handling: bcrypt with explicit 72-byte validation.
- Token handling: signed JWTs with expiry, `iat`, and type checks.
- Upload abuse: size cap, content-type allowlist, and image decoding validation.
- Response headers: CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options:
  nosniff`, `X-XSS-Protection`, and `Referrer-Policy`.
- Containers run as non-root; the database is not exposed on host ports.

### 5.2 Notes and residual risk

- A local `.env` contains a real-looking `OPENWEATHER_API_KEY` and a valid
  `SECRET_KEY`. It is **not tracked** and is excluded by `.gitignore`; no secret
  was found in tracked files or commit history during this pass. Because the key
  existed in plaintext on the development machine, rotating it is recommended
  before any public deployment.
- Rate limiting is in-memory and per process. Multi-replica deployments should
  use a shared store (e.g., Redis) or rely on an upstream gateway.
- HSTS is intentionally commented out until TLS termination is configured.
- `python-jose` and the broader dependency tree were not upgraded during this
  pass; run `pip-audit`/Dependabot as ongoing maintenance.

---

## 6. Known limitations and gaps

1. **Model scope** — tomato and potato only; out-of-domain detection is a
   confidence/margin heuristic, not a dedicated model.
2. **Validation caveat** — 195/195 is a split sanity check; no independent field
   dataset was available.
3. **Weather** — rule-based risk plus a statistical forecast; not a physics
   model. Rural geocoding may resolve to a nearby town.
4. **LLM** — the live Ollama/OpenAI-compatible path was not exercised; the
   deterministic fallback was verified.
5. **Coverage** — 65% backend statement coverage; training scripts and some
   provider/error branches remain uncovered.
6. **Frontend testing** — no automated component/E2E suite in CI; browser checks
   were performed manually with Playwright.
7. **Scale** — no load, soak, or multi-replica testing; rate limiting is
   per-process.
8. **Deployment** — Compose is HTTP-only; TLS/HSTS and backup automation are
   left to the target environment.
9. **Artifacts** — checkpoint and forecast models are not in git; a fresh clone
   runs with mock/fallback inference until they are supplied.

---

## 7. Status ledger

| Item | Status |
|------|--------|
| Syntax/import health of backend | **PASS** |
| Auth, ownership, validation tests | **PASS** |
| Real checkpoint inference | **PASS** |
| Weather + ML forecast (live Open-Meteo) | **PASS** |
| AI report deterministic fallback | **PASS** |
| Live LLM (Ollama/OpenAI-compatible) | **NOT TESTED** |
| Frontend lint/build | **PASS** |
| Browser desktop/mobile flows | **PASS** |
| Docker build and healthy startup | **PASS** |
| Alembic migration on PostgreSQL | **PASS** |
| Nginx `/api` and `/uploads` proxy | **PASS** |
| Independent field accuracy | **NOT TESTED** |
| Load/soak/multi-replica | **NOT TESTED** |
| Secret scan of tracked files | **PASS** (local `.env` excluded; rotation advised) |
| CI workflow definitions | **PASS** (config validated; not executed on GitHub during this pass) |

**Blocked:** none.

---

## 8. Reproduction commands

```bash
# Backend tests + coverage
pytest tests -q --cov=backend.app --cov=ml --cov-report=term-missing

# Frontend
cd frontend && npm run lint && npm run build

# Docker stack
docker compose up -d --build
curl http://localhost:8000/api/v1/health
curl http://localhost:8080/api/v1/health
docker compose logs backend
docker compose down          # keeps volumes

# Local frontend dev proxy
cd frontend && npm run dev
```
