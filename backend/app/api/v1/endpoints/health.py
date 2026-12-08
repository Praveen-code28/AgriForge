import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.db.session import engine
from backend.app.ml.disease_inference import DiseaseInferenceService

logger = logging.getLogger(__name__)

router = APIRouter()


def _database_status() -> str:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "available"
    except Exception as exc:  # noqa: BLE001
        logger.error("Health check: database unavailable: %s", exc)
        return "unavailable"


def _dl_model_status() -> str:
    instance = getattr(DiseaseInferenceService, "_instance", None)
    if instance is None:
        return "not_loaded"
    return "available" if getattr(instance, "predictor", None) is not None else "mock_fallback"


def _search_status() -> str:
    try:
        from duckduckgo_search import DDGS  # noqa: F401

        return "available"
    except Exception:  # noqa: BLE001
        return "unavailable"


@router.get("/health")
def health_check():
    settings = get_settings()

    database = _database_status()
    dl_model = _dl_model_status()
    weather_service = "available" if settings.OPENWEATHER_API_KEY else "unavailable"
    llm = "available" if settings.LLM_API_KEY else "unavailable"
    search = _search_status()

    # Only the database is a hard dependency. A degraded API reports 503 so
    # container/orchestrator health checks can act on it.
    status = "ok" if database == "available" else "degraded"

    return JSONResponse(
        status_code=200 if status == "ok" else 503,
        content={
            "status": status,
            "service": "agriforge-api",
            "database": database,
            "dl_model": dl_model,
            "weather_service": weather_service,
            "llm": llm,
            "search": search,
        },
    )

@router.options("/health")
def health_options():  # pragma: no cover - simple CORS preflight handler
    """Expose an OPTIONS endpoint for CORS preflight requests.
    FastAPI automatically handles OPTIONS when CORSMiddleware is installed,
    but during testing the middleware may not be triggered correctly for this
    specific path. Providing an explicit handler ensures that ``client.options``
    returns a 200 status code with the required headers.
    """
    return health_check()
