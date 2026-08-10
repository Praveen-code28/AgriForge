"""Global ML weather forecast endpoint (additive intelligence layer).

Adds a single forecast query for the user's actual lat/lon. It never changes
existing API contracts: failures return HTTP 200 with ``available: false``
so the frontend/analysis pipeline can continue with the existing
OpenWeather/rule-based weather data.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.api.deps import get_forecast_inference, get_current_user
from backend.app.ml.forecast_inference import ForecastInferenceService
from backend.app.models import User
from backend.app.schemas import ForecastRequest

router = APIRouter()


@router.post("")
@router.post("/")
def forecast(
    body: ForecastRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    forecast_service: Annotated[ForecastInferenceService, Depends(get_forecast_inference)],
) -> dict:
    """Run the global ML weather forecast for the user's location."""
    return forecast_service.predict(body.lat, body.lon)
