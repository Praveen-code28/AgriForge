from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.ml.crop_validation import CropValidationLayer
from backend.app.ml.disease_inference import DiseaseInferenceService
from backend.app.ml.forecast_inference import ForecastInferenceService
from backend.app.ml.weather_inference import WeatherInferenceService
from backend.app.models import User
from backend.app.repositories.farm_repository import FarmRepository
from backend.app.repositories.prediction_repository import PredictionRepository
from backend.app.repositories.user_repository import UserRepository
from backend.app.services.analysis_service import AnalysisService, DiseaseService, WeatherService
from backend.app.services.treatment_service import TreatmentService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_settings_dep() -> Settings:
    return get_settings()


def get_disease_inference(settings: Annotated[Settings, Depends(get_settings_dep)]) -> DiseaseInferenceService:
    model_path = settings.repo_root / settings.MODEL_PATH
    return DiseaseInferenceService.get_instance(model_path)


def get_weather_inference(settings: Annotated[Settings, Depends(get_settings_dep)]) -> WeatherInferenceService:
    kb_path = str(settings.repo_root / settings.KNOWLEDGE_BASE_PATH)
    api_key = settings.OPENWEATHER_API_KEY or None
    return WeatherInferenceService.get_instance(kb_path, api_key)


def get_treatment_service(settings: Annotated[Settings, Depends(get_settings_dep)]) -> TreatmentService:
    return TreatmentService(
        settings.repo_root / settings.KNOWLEDGE_BASE_PATH,
        default_country=settings.DEFAULT_COUNTRY,
    )


def get_disease_service(
    inference: Annotated[DiseaseInferenceService, Depends(get_disease_inference)],
) -> DiseaseService:
    return DiseaseService(inference, CropValidationLayer())


def get_weather_service(
    inference: Annotated[WeatherInferenceService, Depends(get_weather_inference)],
) -> WeatherService:
    return WeatherService(inference)


def get_forecast_inference(settings: Annotated[Settings, Depends(get_settings_dep)]) -> ForecastInferenceService:
    models_root = settings.repo_root / settings.ML_FORECAST_MODEL_PATH
    return ForecastInferenceService.get_instance(
        models_root=models_root,
        supported_radius_km=settings.ML_FORECAST_SUPPORTED_RADIUS_KM,
        enabled=settings.ML_FORECAST_ENABLED,
    )


def get_analysis_service(
    disease_service: Annotated[DiseaseService, Depends(get_disease_service)],
    treatment_service: Annotated[TreatmentService, Depends(get_treatment_service)],
    weather_service: Annotated[WeatherService, Depends(get_weather_service)],
    forecast_service: Annotated[ForecastInferenceService, Depends(get_forecast_inference)] = None,  # type: ignore[assignment]
) -> AnalysisService:
    return AnalysisService(disease_service, treatment_service, weather_service, forecast_service)


def get_user_repo() -> UserRepository:
    return UserRepository()


def get_farm_repo() -> FarmRepository:
    return FarmRepository()


def ensure_farm_owned(db: Session, user_id: int, farm_id: int | None) -> None:
    """Validate that ``farm_id`` exists and belongs to ``user_id``.

    Prevents cross-user data association and avoids a raw 500 when the farm id
    does not exist (FK integrity error). No-op when ``farm_id`` is None.
    """
    if farm_id is None:
        return
    farm = FarmRepository().get_for_user(db, user_id, farm_id)
    if farm is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Farm not found or not owned by the current user.",
        )


def get_prediction_repo() -> PredictionRepository:
    return PredictionRepository()


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
        token_type = payload.get("type")
        if token_type is not None and token_type != "access":
            raise credentials_exception
        sub = payload.get("sub")
        if sub is None:
            raise credentials_exception
        user_id = int(sub)
    except (JWTError, ValueError):
        raise credentials_exception from None

    user = user_repo.get_by_id(db, user_id)
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def get_ai_analysis_service(
    analysis_service: Annotated[AnalysisService, Depends(get_analysis_service)],
    db: Annotated[Session, Depends(get_db)],
    prediction_repo: Annotated[PredictionRepository, Depends(get_prediction_repo)],
) -> "AIAnalysisService":
    from backend.app.services.ai_analysis_service import AIAnalysisService
    return AIAnalysisService(analysis_service, db, prediction_repo)
