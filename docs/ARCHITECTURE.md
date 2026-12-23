# AgriForge Architecture

> Technical reference for system components, request flows, data persistence, and operational boundaries.

---

## 1. System Overview

AgriForge is a full-stack crop health intelligence platform for **tomato** and **potato** growers. It pairs a deterministic core pipeline (CNN disease classification + curated treatment knowledge + rule-based weather risk + statistical ML forecast) with an optional CrewAI/LLM advisory layer.

Design principle: **deterministic first, graceful degradation everywhere**. If optional external services (OpenWeatherMap, DuckDuckGo search, Ollama/OpenAI-compatible LLM) or optional ML artifacts (`.pth` checkpoint, `models/weather/` forecast models) are unavailable, the API still completes requests cleanly without crashing.

```mermaid
flowchart LR
    User["Farmer / Browser"] -->|HTTP/HTTPS| Nginx["Nginx\nSPA + Reverse Proxy"]
    Nginx -->|"/api/*"| API["FastAPI (Uvicorn)"]
    Nginx -->|"/uploads/*"| API
    API --> DB[("PostgreSQL 16\n(SQLite dev fallback)")]
    API --> Uploads[("Uploads Storage")]
    API --> CNN["EfficientNet-B0\n(PyTorch / timm)"]
    API --> KB["Treatment & Weather\nKnowledge Base (JSON)"]
    API --> Weather["Open-Meteo\n(+ optional OpenWeather)"]
    API --> Forecast["Global ML Forecast\n(scikit-learn)"]
    API -. "optional" .-> Crew["CrewAI + LLM\n(Ollama / OpenAI-compatible)"]
```

---

## 2. Layer Responsibilities

| Layer | Location | Responsibility |
|---|---|---|
| **Presentation** | [`frontend/`](../frontend/README.md) | React 19 + Vite SPA, JWT session handling, Nginx proxy (Docker) / Vercel (`vercel.json`) |
| **API & Auth** | `backend/app/api/v1/` | FastAPI routers, OAuth2 password login + JWT, Pydantic v2 validation, rate limiting |
| **Services** | `backend/app/services/` | `DiseaseService`, `WeatherService`, `TreatmentService`, `AnalysisService`, `AIAnalysisService`, `report_synthesis` |
| **ML Inference** | `backend/app/ml/` | Thread-safe singletons for EfficientNet-B0 (`disease_inference.py`), weather rules (`weather_inference.py`), ML forecast (`forecast_inference.py`), and uncertainty checks (`crop_validation.py`) |
| **AI Orchestration** | `backend/app/agents/`, `backend/app/crew/`, `backend/app/llm/` | Optional CrewAI 3-agent synthesis with deterministic fallback |
| **Data Access** | `backend/app/models/`, `backend/app/repositories/`, `alembic/` | SQLAlchemy 2 ORM, user-scoped repositories, Alembic schema migrations |
| **Domain ML** | `backend/disease_detection/`, `ml/weather/`, `ml/prediction/` | Training/evaluation scripts, weather risk rules, treatment JSONs, statistical forecast training |

---

## 3. Core Request Flows

### 3.1 Authentication & Authorization

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI (/api/v1/auth)
    participant R as In-Memory Rate Limiter
    participant DB as PostgreSQL

    C->>A: POST /auth/register (email, password, full_name)
    A->>R: Check IP window (AUTH_RATE_LIMIT_ATTEMPTS)
    A->>DB: Verify unique email + bcrypt hash (<=72 bytes)
    A-->>C: 201 Created (UserRead)

    C->>A: POST /auth/login (OAuth2 form)
    A->>R: Check IP window
    A->>DB: Verify bcrypt password
    A-->>C: 200 OK (JWT with sub, type="access", iat, exp)
```

All protected endpoints scope queries by `current_user.id`. Cross-user access to farms, predictions, or reports returns `404` to prevent resource enumeration.

### 3.2 Complete & AI Analysis Pipeline

Endpoints: `POST /api/v1/analysis/complete` (deterministic) and `POST /api/v1/analysis/ai-report` (deterministic + optional CrewAI/LLM synthesis).

1. **Ownership & Upload Validation**
   - `ensure_farm_owned` verifies `farm_id` belongs to `current_user.id` before writing any file.
   - `save_upload` streams up to `MAX_UPLOAD_SIZE_MB` (default 10 MB), checks MIME type (`image/jpeg`, `image/png`, `image/webp`) and magic bytes, and writes to a server-generated UUID filename.
2. **Disease Inference (Thread Pool)**
   - Runs `EfficientNet-B0` (`checkpoints/agriforge_crop_health_v1.pth`) off the async event loop.
   - Returns top-3 predictions, per-class remedies, `confidence_interval` (top-1 minus top-2 margin), and `CropValidationLayer` uncertainty metadata.
   - Falls back to mock inference when the checkpoint or PyTorch is absent.
3. **Treatment Lookup**
   - Queries `ml/weather/knowledge/{crop}/{disease}.json` via `TreatmentService` (`DEFAULT_COUNTRY`, default `India`).
4. **Weather & ML Forecast**
   - Resolves coordinates (or geocodes address via Open-Meteo), fetches current weather and forecast from Open-Meteo (with optional OpenWeatherMap enrichment), and computes rule-based disease spread risk, spray windows, and recovery probability.
   - Optionally attaches `ml_forecast` (+1/+3/+7 day temperature and precipitation) from `models/weather/` if the location is within `ML_FORECAST_SUPPORTED_RADIUS_KM` (500 km).
5. **AI Report Synthesis (Optional)**
   - `AIAnalysisService` runs `AgriForgeCrew` when an LLM is configured.
   - If `LLM_API_KEY` is empty or the provider fails/times out, `report_synthesis.build_deterministic_report()` generates a complete structured report (`ai_report_source="deterministic_fallback"`).
6. **Transactional Persistence**
   - `Prediction`, `WeatherAnalysis`, and `AnalysisReport` rows are committed in a single transaction; on error, the DB transaction rolls back and the uploaded file is deleted.

---

## 4. Database & Migrations

- **Production / Docker:** PostgreSQL 16 managed exclusively by Alembic (`alembic upgrade head` runs in `docker/backend-entrypoint.sh`). `ALLOW_SQLITE_FALLBACK=false` ensures a database outage fails fast with `503` on `/api/v1/health`.
- **Local Development:** With `ALLOW_SQLITE_FALLBACK=true` (default), unreachable PostgreSQL falls back to local `agriforge.db` and `init_db()` creates tables automatically.
- **URL Normalization:** `Settings` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg2://` so SQLAlchemy 2 uses `psycopg2-binary`.

---

## 5. Security Controls

- **Password Hashing:** `bcrypt` with explicit 72-byte input validation.
- **JWT:** Signed HS256 tokens with `sub`, `type`, `iat`, and `exp`.
- **Upload Safety:** Streaming size cap, MIME allowlist, magic-byte verification, UUID filenames, and orphan cleanup on error.
- **SSRF Protection:** `TrustedAgricultureSearchTool` enforces `http`/`https`, an authoritative domain allowlist (`fao.org`, `ippc.int`, `icar.gov.in`, `.gov.in`, `.nic.in`, `.edu`, `.gov`), DNS resolution checks against private/loopback/link-local IPs on every redirect hop, and a 512 KB content cap.
- **HTTP Headers:** `SecurityHeadersMiddleware` sets `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `X-XSS-Protection`, and `Referrer-Policy`.
- **Rate Limiting:** Bounded per-IP in-memory fixed-window limiter on `/auth/register` and `/auth/login`.
- **Containers:** Non-root `appuser` in `backend/Dockerfile`; PostgreSQL is not exposed on host ports in `docker-compose.yml`.

---

## 6. Configuration Reference

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg2://postgres:postgres@localhost:5432/agriforge` | Primary database connection string |
| `ALLOW_SQLITE_FALLBACK` | `true` (`false` in Docker) | Allow SQLite fallback when PostgreSQL is unreachable |
| `SECRET_KEY` | `change-me-in-production` | JWT signing secret |
| `ALLOWED_ORIGINS` | localhost dev origins | Comma-separated CORS allowlist |
| `UPLOAD_DIR` | `uploads` | Uploaded image storage directory |
| `MAX_UPLOAD_SIZE_MB` | `10` | Maximum image upload size |
| `MODEL_PATH` | `checkpoints/agriforge_crop_health_v1.pth` | EfficientNet-B0 checkpoint path |
| `KNOWLEDGE_BASE_PATH` | `ml/weather/knowledge` | Treatment & weather JSON knowledge base |
| `OPENWEATHER_API_KEY` | `""` | Optional OpenWeatherMap enrichment key |
| `ML_FORECAST_ENABLED` | `true` | Enable additive scikit-learn weather forecast |
| `ML_FORECAST_MODEL_PATH` | `models/weather` | Forecast artifact directory |
| `LLM_PROVIDER` / `LLM_MODEL` | `ollama` / `qwen2.5:7b` | CrewAI LLM provider and model ID |
| `LLM_API_KEY` | `""` | Empty triggers deterministic report fallback |
| `LLM_BASE_URL` | `http://127.0.0.1:11434` | Ollama or OpenAI-compatible base URL |
| `RATE_LIMIT_ENABLED` | `true` | Enable auth rate limiting |

---

## 7. Known Architectural Limitations

- **Closed-set classifier:** Supports 10 tomato and 3 potato classes only; `CropValidationLayer` provides confidence/margin uncertainty warnings rather than a dedicated OOD detector.
- **Per-process rate limiting:** Suitable for single-instance deployments; multi-replica deployments should terminate rate limiting at the reverse proxy or use Redis.
- **HTTP-only Compose:** TLS termination and HSTS (`Strict-Transport-Security`) are left to the deployment reverse proxy/ingress.
