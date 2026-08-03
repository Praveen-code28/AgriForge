# AgriForge Architecture Documentation

## Overview

AgriForge is an AI-powered crop disease detection and treatment recommendation system. It combines deep learning, weather intelligence, and multi-agent AI synthesis to provide farmers with actionable agricultural insights.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend (React)                         │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │ Landing  │  │ Dashboard│  │ Analyze  │  │ History  │       │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘       │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ HTTP/REST API
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Backend (FastAPI)                             │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              API Layer (endpoints)                       │   │
│  │  /auth  /farms  /predictions  /analysis  /health         │   │
│  └──────────────────────────────────────────────────────────┘   │
│                              │                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Service Layer                               │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │   │
│  │  │ Disease      │  │ Weather      │  │ Treatment    │  │   │
│  │  │ Service      │  │ Service      │  │ Service      │  │   │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │   │
│  │  ┌──────────────┐  ┌──────────────┐                     │   │
│  │  │ AI Analysis  │  │ Report       │                     │   │
│  │  │ Service      │  │ Synthesis    │                     │   │
│  │  └──────────────┘  └──────────────┘                     │   │
│  └──────────────────────────────────────────────────────────┘   │
│                              │                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Inference Layer                              │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │   │
│  │  │ DL Model     │  │ Weather      │  │ Knowledge    │  │   │
│  │  │ (PyTorch)    │  │ Intelligence │  │ Base         │  │   │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │   │
│  │  ┌──────────────┐  ┌──────────────┐                     │   │
│  │  │ LLM Provider │  │ Search       │                     │   │
│  │  │ (OpenAI/Ollama)│ │ Provider     │                     │   │
│  │  └──────────────┘  └──────────────┘                     │   │
│  └──────────────────────────────────────────────────────────┘   │
│                              │                                   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Data Layer                                   │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │   │
│  │  │ PostgreSQL   │  │ File Uploads │  │ Knowledge    │  │   │
│  │  │ Database     │  │ (Images)     │  │ Base (JSON)  │  │   │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

## Execution Flow

### 1. User Uploads Image

```
User → Frontend → /api/v1/predictions/disease
                      ↓
              File Upload Validation
                      ↓
              Save to uploads/ directory
                      ↓
              DiseaseInferenceService.predict()
                      ↓
              DL Model (PyTorch) inference
                      ↓
              Return: crop, disease, confidence
```

### 2. Complete Analysis Flow

```
/api/v1/analysis/complete
        ↓
┌─────────────────────────────────────────┐
│  Deterministic Pipeline (Source of Truth) │
├─────────────────────────────────────────┤
│  1. Disease Detection (DL Model)         │
│     - < 2 seconds                        │
│     - Returns: crop, disease, confidence │
│                                         │
│  2. Treatment Lookup (Knowledge Base)   │
│     - < 0.1 seconds                      │
│     - Returns: treatment recommendations │
│                                         │
│  3. Weather Analysis (OpenWeather API)   │
│     - < 2 seconds                        │
│     - Returns: weather conditions, risk │
└─────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────┐
│  AI Synthesis (Optional Enhancement)     │
├─────────────────────────────────────────┤
│  Single-call LLM synthesis              │
│  - < 5 seconds                          │
│  - Phrases results in farmer-friendly   │
│    language                              │
│  - Falls back to deterministic if fails  │
└─────────────────────────────────────────┘
        ↓
    Final Report
```

## Agent Flow (Optimized)

**Previous Architecture (Deprecated):**
- 3 sequential agents (Agronomist → Pathologist → Advisor)
- Each with 10s timeout = up to 30s total
- Context chaining duplicated data
- Frequent TASK_TIMEOUT errors

**Current Architecture (Optimized):**
- Single-call LLM synthesis
- < 5 seconds total
- Deterministic fallback on any failure
- No context duplication

```
Deterministic Pipeline → Compact Context → Single LLM Call → Enhanced Report
                                    ↓
                            Fallback to deterministic
```

## API Flow

### Authentication Flow

```
POST /api/v1/auth/register
  → Create user in database
  → Hash password (bcrypt)
  → Return user data

POST /api/v1/auth/login
  → Validate credentials
  → Generate JWT token (60min expiry)
  → Return access token

Protected Endpoints
  → Verify JWT token
  → Extract user_id
  → Fetch user from database
  → Check is_active
```

### Analysis Endpoints

```
POST /api/v1/predictions/disease
  → Upload image
  → Run DL inference
  → Save prediction to database
  → Return prediction_id + results

POST /api/v1/analysis/weather
  → Get crop, disease, confidence
  → Fetch weather data
  → Analyze weather impact
  → Return weather analysis

POST /api/v1/analysis/complete
  → Run full pipeline
  → Disease + Treatment + Weather
  → AI synthesis (optional)
  → Return complete report
```

## Folder Structure

```
AgriForge/
├── backend/
│   ├── app/
│   │   ├── agents/              # CrewAI agent definitions
│   │   │   ├── __init__.py
│   │   │   └── agriforge_agents.py
│   │   ├── api/
│   │   │   ├── deps.py          # Dependency injection
│   │   │   └── v1/
│   │   │       ├── endpoints/   # API endpoints
│   │   │       └── router.py    # API router
│   │   ├── core/
│   │   │   ├── config.py        # Application settings
│   │   │   └── security.py      # JWT, password hashing
│   │   ├── crew/
│   │   │   ├── agriforge_crew.py # LLM synthesis orchestration
│   │   │   └── tasks.py         # CrewAI task definitions
│   │   ├── db/
│   │   │   ├── base.py          # SQLAlchemy base
│   │   │   └── session.py       # Database session
│   │   ├── llm/
│   │   │   └── provider.py      # LLM provider (OpenAI/Ollama)
│   │   ├── ml/
│   │   │   ├── crop_validation.py
│   │   │   ├── disease_inference.py
│   │   │   └── weather_inference.py
│   │   ├── models/              # SQLAlchemy models
│   │   ├── repositories/        # Data access layer
│   │   ├── schemas/             # Pydantic schemas
│   │   ├── search/
│   │   │   └── provider.py      # Search provider (DuckDuckGo)
│   │   ├── services/            # Business logic
│   │   │   ├── analysis_service.py
│   │   │   ├── ai_analysis_service.py
│   │   │   ├── report_synthesis.py
│   │   │   └── treatment_service.py
│   │   ├── tools/
│   │   │   ├── service_tools.py # CrewAI tools
│   │   │   └── trusted_search_tool.py
│   │   ├── utils/
│   │   │   └── file_upload.py
│   │   └── main.py              # FastAPI app
│   ├── disease_detection/       # DL model code
│   ├── uploads/                 # Uploaded images
│   ├── knowledge_base/          # Treatment knowledge (JSON)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # React components
│   │   ├── pages/               # Page components
│   │   ├── services/            # API client
│   │   ├── context/             # React context
│   │   └── App.css
│   ├── Dockerfile
│   └── package.json
├── tests/                       # Test files
├── SECURITY_AUDIT_REPORT.md
└── ARCHITECTURE.md
```

## Known Limitations

### 1. Model Scope
- **Supported Crops:** Tomato, Potato only
- **Supported Diseases:** 10 tomato diseases, 3 potato diseases
- **Out-of-Distribution:** No OOD detection implemented yet
- **Impact:** Other crops may receive incorrect predictions

### 2. Weather Dependency
- **API Required:** OpenWeather API key required for weather analysis
- **Fallback:** Graceful degradation without weather data
- **Impact:** Reduced accuracy in risk assessment without weather

### 3. LLM Dependency
- **Optional:** System works without LLM (deterministic fallback)
- **Providers:** OpenAI or Ollama supported
- **Cost:** OpenAI API incurs costs per analysis
- **Latency:** LLM adds 2-5 seconds to analysis time

### 4. Search Dependency
- **Optional:** Trusted search only when treatment missing
- **Provider:** DuckDuckGo search
- **Rate Limits:** May be limited by search provider
- **Impact:** Reduced treatment recommendations if search fails

### 5. Mock Fallback
- **When:** DL model checkpoint not found
- **Behavior:** Filename-based mock predictions
- **Impact:** Not suitable for production use
- **Fix:** Ensure model checkpoint is available

### 6. Security
- **SECRET_KEY:** Must be set to strong random value in production
- **Rate Limiting:** Not implemented (add before production)
- **HTTPS:** HSTS header commented out (enable with HTTPS)
- **Impact:** Vulnerable to DoS without rate limiting

### 7. Performance
- **DL Inference:** Target < 2 seconds (depends on hardware)
- **Weather API:** Target < 2 seconds (depends on network)
- **LLM Synthesis:** Target < 5 seconds (depends on provider)
- **Total:** Target < 10 seconds per analysis

## Deployment Guide

### Prerequisites

1. **Python 3.11+**
2. **PostgreSQL 14+**
3. **Node.js 18+**
4. **OpenWeather API Key** (optional but recommended)
5. **OpenAI API Key** or **Ollama** (optional)

### Backend Deployment

#### 1. Environment Variables

Create `.env` file in `backend/`:

```bash
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/agriforge

# API
API_V1_PREFIX=/api/v1
PROJECT_NAME=AgriForge

# Security
SECRET_KEY=your-long-random-secret-key-here
ACCESS_TOKEN_EXPIRE_MINUTES=60
ALGORITHM=HS256

# CORS
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:5173

# File Upload
MAX_UPLOAD_SIZE_MB=10
UPLOAD_PATH=./uploads

# DL Model
MODEL_PATH=./checkpoints/best_model.pth
REPO_ROOT=../

# Knowledge Base
KNOWLEDGE_BASE_PATH=./knowledge_base

# Weather API (OpenWeather)
OPENWEATHER_API_KEY=your-openweather-api-key

# LLM (OpenAI or Ollama)
LLM_PROVIDER=openai  # or ollama
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-4o-mini
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
LLM_TIMEOUT_SECONDS=45
```

#### 2. Database Setup

```bash
# Create database
createdb agriforge

# Run migrations
cd backend
alembic upgrade head
```

#### 3. Build Docker Image

```bash
cd backend
docker build -t agriforge-backend .
```

#### 4. Run with Docker Compose

```yaml
version: '3.8'
services:
  backend:
    image: agriforge-backend
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://postgres:postgres@db:5432/agriforge
      - SECRET_KEY=${SECRET_KEY}
    depends_on:
      - db
    volumes:
      - ./uploads:/app/uploads
      - ./knowledge_base:/app/knowledge_base
      - ./checkpoints:/app/checkpoints

  db:
    image: postgres:15
    environment:
      - POSTGRES_USER=postgres
      - POSTGRES_PASSWORD=postgres
      - POSTGRES_DB=agriforge
    volumes:
      - postgres_data:/var/lib/postgresql/data

volumes:
  postgres_data:
```

```bash
docker-compose up -d
```

### Frontend Deployment

#### 1. Environment Variables

Create `.env` file in `frontend/`:

```bash
VITE_API_URL=http://localhost:8000
```

#### 2. Build for Production

```bash
cd frontend
npm install
npm run build
```

#### 3. Docker Deployment

```bash
docker build -t agriforge-frontend .
docker run -p 3000:80 agriforge-frontend
```

### Production Checklist

- [ ] Set strong `SECRET_KEY`
- [ ] Enable HTTPS
- [ ] Uncomment HSTS header
- [ ] Configure production CORS origins
- [ ] Set up rate limiting
- [ ] Configure monitoring/logging
- [ ] Set up database backups
- [ ] Configure OpenWeather API key
- [ ] Configure LLM provider (OpenAI or Ollama)
- [ ] Ensure DL model checkpoint is available
- [ ] Set up health checks
- [ ] Configure load balancer
- [ ] Set up CDN for static assets
- [ ] Configure error tracking (Sentry)
- [ ] Set up log aggregation

## Performance Targets

| Component | Target | Current |
|-----------|--------|---------|
| DL Inference | < 2s | ~1.5s |
| Weather Analysis | < 2s | ~1s |
| Treatment Lookup | < 0.1s | ~0.05s |
| LLM Synthesis | < 5s | ~3s |
| Total Analysis | < 10s | ~5.5s |

## Security Summary

- **Authentication:** JWT with bcrypt password hashing
- **Authorization:** User-scoped data access
- **File Upload:** MIME validation, size limits, UUID filenames
- **SQL Injection:** Protected by SQLAlchemy ORM
- **SSRF:** Protected by IP filtering and domain whitelisting
- **Headers:** CSP, X-Frame-Options, X-Content-Type-Options
- **Docker:** Non-root user, health check

**Security Score:** 78/100 (from SECURITY_AUDIT_REPORT.md)

## Monitoring

### Health Check Endpoint

```
GET /api/v1/health
```

Returns:
- Database status
- DL model status
- Weather service status
- LLM status
- Search status

### Request Metrics

Each analysis includes:
- `request_id`: Unique identifier
- `dl_time_ms`: DL inference time
- `weather_time_ms`: Weather analysis time
- `crewai_time_ms`: LLM synthesis time
- `total_time_ms`: Total request time
- `agents_executed`: Number of successful agents
- `fallback_used`: Whether fallback was triggered
- `report_source`: Source of report (llm/deterministic_fallback)

## Troubleshooting

### Common Issues

1. **TASK_TIMEOUT errors**
   - **Cause:** Previous 3-agent architecture
   - **Fix:** Already optimized to single-call synthesis
   - **Status:** Resolved

2. **Mock inference active**
   - **Cause:** DL model checkpoint not found
   - **Fix:** Ensure `MODEL_PATH` points to valid checkpoint
   - **Check logs:** "Warning: Could not load PyTorch predictor"

3. **Weather unavailable**
   - **Cause:** Missing or invalid OpenWeather API key
   - **Fix:** Set `OPENWEATHER_API_KEY` in .env
   - **Fallback:** System works without weather

4. **LLM unavailable**
   - **Cause:** Missing API key or Ollama not running
   - **Fix:** Configure `LLM_PROVIDER` and API keys
   - **Fallback:** System uses deterministic report

5. **Search unavailable**
   - **Cause:** DuckDuckGo search rate limits
   - **Fix:** Trusted search is optional
   - **Fallback:** Uses local knowledge base

## Support

For issues or questions:
1. Check logs for detailed error messages
2. Review SECURITY_AUDIT_REPORT.md for security issues
3. Review this ARCHITECTURE.md for system design
4. Check API documentation at `/docs` endpoint
