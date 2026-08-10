"""Global ML weather forecast inference service for AgriForge.

This is an ADDITIONAL intelligence layer on top of the existing
OpenWeather + rule-based pipeline. It wraps ``ml.prediction.predictor`` and
turns the raw forecast dict into the stable, additive ``ml_forecast``
payload attached to the weather analysis.

The service NEVER raises on failure: every problem is converted into
``{"available": False, "reason": ...}`` so the existing pipeline continues
with the OpenWeather/rule-based weather result as the fallback.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ml.prediction.predictor import WeatherForecastPredictor

logger = logging.getLogger(__name__)


class ForecastInferenceService:
    """Wrap the global multi-location ML weather forecast predictor."""

    _instance: "ForecastInferenceService | None" = None

    def __init__(
        self,
        models_root: str | Path,
        supported_radius_km: float = 500.0,
        enabled: bool = True,
    ):
        self.enabled = enabled
        self.predictor = (
            WeatherForecastPredictor(
                models_root=Path(models_root),
                supported_radius_km=supported_radius_km,
            )
            if enabled
            else None
        )

    @classmethod
    def get_instance(
        cls,
        models_root: str | Path,
        supported_radius_km: float = 500.0,
        enabled: bool = True,
    ) -> "ForecastInferenceService":
        if cls._instance is None:
            cls._instance = cls(
                models_root=models_root,
                supported_radius_km=supported_radius_km,
                enabled=enabled,
            )
        return cls._instance

    def predict(self, lat: float | None, lon: float | None) -> dict[str, Any]:
        """Return the ml_forecast payload for a location, never raising."""
        if not self.enabled or self.predictor is None:
            return {"available": False, "reason": "forecast_disabled"}
        if lat is None or lon is None:
            return {
                "available": False,
                "reason": "location_missing",
                "message": "No coordinates available to run the ML forecast.",
            }
        try:
            return self.predictor.predict(lat, lon)
        except Exception as exc:  # noqa: BLE001
            logger.warning("ML forecast inference failed: %s", exc)
            return {
                "available": False,
                "reason": "forecast_failed",
                "message": "ML weather forecast failed; using rule-based weather instead.",
            }

    def available(self) -> dict[str, Any]:
        if not self.enabled or self.predictor is None:
            return {"available": False, "reason": "forecast_disabled"}
        try:
            return self.predictor.available()
        except Exception as exc:  # noqa: BLE001
            logger.warning("ML forecast availability check failed: %s", exc)
            return {"available": False, "reason": "forecast_failed"}
