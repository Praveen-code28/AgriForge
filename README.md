# AgriForge

AI-powered precision agriculture platform for smallholder farmers.

## Features

- **Disease detection** — EfficientNet-B0 model (13 classes: tomato + potato)
- **Treatment recommendations** — JSON knowledge base per crop/disease
- **Weather intelligence** — Rule-based analysis via OpenWeatherMap
- **ML weather forecast** — Global multi-location model predicting temperature/precipitation at +1/+3/+7 days (additive layer)
- **Combined analysis** — Single endpoint merges DL prediction, treatment, and weather
- **JWT authentication** — User accounts with farm management
- **PostgreSQL persistence** — Predictions, weather analyses, and reports

## Prerequisites

- Python 3.10+
- PostgreSQL 14+
- OpenWeatherMap API key ([openweathermap.org](https://openweathermap.org/api))
- Trained model checkpoint at `checkpoints/agriforge_crop_health_v1.pth` (gitignored)

## Setup

```bash
# Clone and enter repo
cd AgriForge

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/macOS

# Install dependencies
pip install -r requirements.txt

# Configure environment
copy .env.example .env          # Windows
# cp .env.example .env          # Linux/macOS
# Edit .env with your DATABASE_URL, SECRET_KEY, OPENWEATHER_API_KEY

# Create database
createdb agriforge            # or via pgAdmin

# Run migrations
alembic upgrade head

# Start API server
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs: http://localhost:8000/docs

## Environment Variables

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | JWT signing secret |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime (default 60) |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins |
| `MODEL_PATH` | Path to `.pth` checkpoint (relative to repo root) |
| `UPLOAD_DIR` | Directory for uploaded images |
| `OPENWEATHER_API_KEY` | OpenWeatherMap API key |
| `MAX_UPLOAD_SIZE_MB` | Max image upload size |
| `ML_FORECAST_ENABLED` | Enable global ML weather forecast layer |
| `ML_FORECAST_MODEL_PATH` | Model dir (relative to repo root) |
| `ML_FORECAST_SUPPORTED_RADIUS_KM` | Max distance to nearest training location for forecasts |
| `ML_FORECAST_HISTORY_DAYS` | Recent observed days fetched at inference |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/health` | Health check |
| POST | `/api/v1/auth/register` | Register user |
| POST | `/api/v1/auth/login` | Login (OAuth2 form) |
| GET | `/api/v1/users/me` | Current user |
| POST/GET | `/api/v1/farms` | Create/list farms |
| GET | `/api/v1/farms/{id}` | Get farm |
| POST | `/api/v1/predictions/disease` | Disease prediction only |
| POST | `/api/v1/analysis/weather` | Weather analysis only |
| POST | `/api/v1/analysis/complete` | **Primary** combined analysis |
| GET | `/api/v1/predictions/history` | Paginated history |
| GET | `/api/v1/predictions/{id}` | Single prediction |
| GET | `/api/v1/metadata/supported-crops` | Supported crops + OOD note |
| POST | `/api/v1/prediction/forecast` | Global ML weather forecast (temp/precip at +1/+3/+7d) |

### ML Weather Forecast (optional)

An additive layer that predicts concrete future weather using a single global
model trained on real historical data from 27 geographically diverse locations
(Open-Meteo reanalysis). It is **location-aware**: latitude/longitude are model
features, and the user's actual coordinates drive the prediction. Locations
outside the trained geographic domain return `available: false` and the app
gracefully falls back to the OpenWeather/rule-based weather.

```bash
# Train (real data, no API key required):
python -m ml.prediction.train --out models/weather

# Evaluate (kept models only beat persistence AND climatology baselines on
# both a temporal test and held-out never-seen locations):
python -m ml.prediction.train --out models/weather   # reports keep/drop per model
```

A (target, horizon) model is saved only if its MAE beats the best baseline on
both evaluation axes. Model files and metadata live in `models/weather/`
(gitignored). The forecast is surfaced as `weather.ml_forecast` in the
`/api/v1/analysis/complete` response and is always additive to existing data.

## Testing

```bash
pytest tests/ -v
```

Tests use mocked DL inference and weather — no checkpoint or live OpenWeather calls required.

## Known Limitations

- Model trained on **tomato and potato only**; other crops may misclassify (OOD detection stub only)
- Weather module is **rule-based**, not a trained ML model
- ML weather forecast is a **statistical** layer (not a physics model); very short-horizon values may not beat the persistence baseline and are then not shipped
- Model checkpoint is **not in git**; must be obtained separately
- Location geocoding uses placeholder district/state names
- `CropValidationLayer` is a stub for future OOD detection

## Project Structure

```
backend/
  app/           # FastAPI application
  disease_detection/  # DL training & inference (EfficientNet-B0)
ml/
  weather/       # Rule-based weather intelligence + knowledge JSON
  prediction/    # Global ML weather forecast (train + predict + baselines)
checkpoints/     # Model weights (gitignored)
models/          # Trained forecast artifacts (gitignored)
tests/           # Pytest suite
alembic/         # Database migrations
```

## CrewAI Next Steps

The weather summary JSON is structured for downstream CrewAI agents:

1. Wire `/api/v1/analysis/complete` response into a CrewAI orchestrator
2. Use `combined` field as agent input context
3. Add agent roles: agronomist advisor, spray scheduler, farmer communicator
4. Pass `treatment` + `weather.spray_recommendation` to scheduling agent

## License

See [LICENSE](LICENSE).
