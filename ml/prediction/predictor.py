"""Runtime inference for the global ML weather forecast layer.

The global model generalizes to arbitrary locations WITHIN its training
domain (any location in India's agro-climatic zones and adjacent regions
covered by the anchors). A geographic validity gate refuses predictions for
locations wildly outside that domain:

- ``location_out_of_supported_range`` when the requested location is farther
  than ``supported_radius_km`` from the nearest training location, or falls
  outside the training bounding box.

Every failure path returns ``{"available": False, "reason": ...}`` so the
existing OpenWeather/rule-based pipeline is the graceful fallback.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import pandas as pd

from .artifacts import (
    list_model_dirs,
    load_metadata,
    nearest_training_location,
    validate_metadata,
)
from .dataset import fetch_recent_observations
from .features import (
    FEATURE_COLUMNS,
    HORIZONS,
    MIN_WINDOW_DAYS,
    TARGET_VARS,
    build_feature_vector,
    feature_vector_to_list,
)
from .locations import GLOBAL_MODEL_DIR_NAME

logger = logging.getLogger(__name__)


class WeatherForecastPredictor:
    def __init__(self, models_root: Path, supported_radius_km: float = 500.0):
        self.models_root = Path(models_root)
        self.supported_radius_km = float(supported_radius_km)

    def _load_global_model(self) -> Optional[Tuple[Path, Dict[str, Any]]]:
        """Return (model_dir, metadata) for the single global model artifact."""
        preferred = self.models_root / GLOBAL_MODEL_DIR_NAME
        dirs = list_model_dirs(self.models_root)
        if preferred in dirs:
            dirs = [preferred] + [d for d in dirs if d != preferred]
        for model_dir in dirs:
            meta = load_metadata(model_dir)
            if validate_metadata(meta):
                return model_dir, meta
        return None

    def _check_location_supported(
        self, meta: Dict[str, Any], lat: float, lon: float
    ) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Return (supported, nearest_location_info)."""
        coverage = meta.get("geographic_coverage") or {}
        if (
            lat < coverage.get("min_latitude", -90)
            or lat > coverage.get("max_latitude", 90)
            or lon < coverage.get("min_longitude", -180)
            or lon > coverage.get("max_longitude", 180)
        ):
            return False, None
        nearest = nearest_training_location(meta, lat, lon)
        if nearest is None:
            return False, None
        if nearest["distance_km"] > self.supported_radius_km:
            return False, nearest
        return True, nearest

    def _build_recent_features(self, lat: float, lon: float) -> Optional[List[float]]:
        try:
            recent = fetch_recent_observations(lat, lon, past_days=14)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Recent observation fetch failed: %s", exc)
            return None
        clean = recent.dropna(subset=["temperature", "precipitation"])
        if len(clean) < MIN_WINDOW_DAYS:
            logger.warning("Insufficient recent observations (%d < %d)", len(clean), MIN_WINDOW_DAYS)
            return None
        dates: List[date] = clean["date"].tolist()
        temps: List[float] = clean["temperature"].tolist()
        precips: List[float] = clean["precipitation"].tolist()
        ref_index = len(dates) - 1
        try:
            features = build_feature_vector(lat, lon, dates, temps, precips, ref_index=ref_index)
            return feature_vector_to_list(features)
        except ValueError as exc:
            logger.warning("Could not build recent feature vector: %s", exc)
            return None

    def available(self) -> Dict[str, Any]:
        """Summary of the available global model (or available=False)."""
        loaded = self._load_global_model()
        if loaded is None:
            return {"available": False, "reason": "no_trained_models"}
        _, meta = loaded
        return {
            "available": True,
            "model_version": meta.get("model_version"),
            "trained_at": meta.get("trained_at"),
            "geographic_coverage": meta.get("geographic_coverage"),
            "kept_models": meta.get("kept_models", []),
        }

    def predict(self, lat: float, lon: float) -> Dict[str, Any]:
        """Predict future weather at +1/+3/+7 days for the requested location."""
        try:
            lat_f = float(lat)
            lon_f = float(lon)
        except (TypeError, ValueError):
            return {"available": False, "reason": "invalid_coordinates"}
        if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lon_f <= 180.0):
            return {"available": False, "reason": "invalid_coordinates"}

        loaded = self._load_global_model()
        if loaded is None:
            return {
                "available": False,
                "reason": "no_trained_models",
                "message": "No trained global weather forecast model exists.",
            }
        model_dir, meta = loaded

        supported, nearest = self._check_location_supported(meta, lat_f, lon_f)
        if not supported:
            return {
                "available": False,
                "reason": "location_out_of_supported_range",
                "message": (
                    "The requested location is outside the geographic domain covered by "
                    "the trained forecast model."
                ),
                "nearest_training_location": nearest,
            }

        features = self._build_recent_features(lat_f, lon_f)
        if features is None:
            return {
                "available": False,
                "reason": "insufficient_historical_observations",
                "message": "Recent observed weather could not be fetched to build features.",
            }

        predictions: Dict[str, Dict[str, float]] = {}
        for target in TARGET_VARS:
            for horizon in HORIZONS:
                model_path = model_dir / f"{target}_{horizon}.joblib"
                if not model_path.exists():
                    continue
                try:
                    model = joblib.load(model_path)
                    raw = float(model.predict([features])[0])
                    if target == "precipitation":
                        raw = max(0.0, raw)
                    key = "temperature_c" if target == "temperature" else "precipitation_mm"
                    predictions.setdefault(f"+{horizon}", {})[key] = round(raw, 2)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Prediction failed for %s_%d: %s", target, horizon, exc)
                    continue

        if not predictions:
            return {
                "available": False,
                "reason": "no_models_available",
                "message": "No kept model files exist for the global artifact.",
            }

        return {
            "available": True,
            "reason": None,
            "model": {
                "model_type": meta.get("model_type"),
                "model_version": meta.get("model_version"),
                "trained_at": meta.get("trained_at"),
                "training_date_range": [meta.get("training_start"), meta.get("training_end")],
                "training_data_source": meta.get("training_data_source"),
                "kept_models": meta.get("kept_models", []),
                "test_metrics": meta.get("results"),
            },
            "location": {
                "lat": lat_f,
                "lon": lon_f,
                "nearest_training_location": nearest,
            },
            "feature_date": str(date.today()),
            "horizons": [f"+{h}" for h in HORIZONS],
            "predictions": predictions,
        }
