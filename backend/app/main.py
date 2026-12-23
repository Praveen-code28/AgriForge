from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

import logging

from backend.app.api.v1.router import api_router
from backend.app.core.config import get_settings, validate_config
from backend.app.core.exceptions import ImageProcessingError
from backend.app.db.session import init_db
from backend.app.ml.disease_inference import DiseaseInferenceService
from backend.app.ml.weather_inference import WeatherInferenceService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""
    
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        
        # Content Security Policy
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        
        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"
        
        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"
        
        # Referrer policy
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        
        # Permissions policy
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(self)"
        
        # HSTS in production
        if get_settings().ENVIRONMENT.lower() == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    validate_config(settings)
    init_db()
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    model_path = settings.repo_root / settings.MODEL_PATH
    if not model_path.exists():
        logger.warning(
            "DL checkpoint not found at %s; using mock inference fallback.", model_path
        )
    # Always initialise the singleton; it degrades to a mock when the checkpoint
    # or torch is unavailable, so the service still starts for the demo.
    DiseaseInferenceService.get_instance(model_path)
    WeatherInferenceService.get_instance(
        str(settings.repo_root / settings.KNOWLEDGE_BASE_PATH),
        settings.OPENWEATHER_API_KEY or None,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)
    
    # Security headers
    app.add_middleware(SecurityHeadersMiddleware)
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )
    
    # GZip compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    app.mount("/uploads", StaticFiles(directory=settings.upload_path), name="uploads")

    # Client-caused image problems -> 400 with a friendly, path-free message.
    @app.exception_handler(ImageProcessingError)
    async def _image_processing_handler(request: Request, exc: ImageProcessingError):
        return JSONResponse(status_code=400, content={"detail": exc.message})

    # Generic catch-all: log the full traceback server-side but never leak
    # internal paths or exception text to the client.
    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception(
            "Unhandled exception on %s %s: %s",
            request.method,
            request.url.path,
            exc,
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    return app


app = create_app()
