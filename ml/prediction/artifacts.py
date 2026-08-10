"""Global model artifact + metadata persistence under ``models/weather/``.

The trained global model lives in ``models/weather/global/`` containing:
- model files: ``<target>_<horizon>.joblib`` (one HistGB model per kept target/horizon)
- metadata.json with:
    - model type / version / training date / data source / date range
    - geographic coverage (min/max lat/lon, n locations, full location table)
    - feature list, target variables, horizons
    - evaluation metrics (temporal + cross-location + per-location) and baselines
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib

from .features import FEATURE_COLUMNS, HORIZONS, TARGET_VARS
from .locations import GLOBAL_MODEL_DIR_NAME

logger = logging.getLogger(__name__)

METADATA_FILE = "metadata.json"
MODEL_VERSION = 1


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_model_artifacts(
    output_root: Path,
    models: Dict[str, Any],
    metadata: Dict[str, Any],
    dir_name: str = GLOBAL_MODEL_DIR_NAME,
) -> Path:
    """Persist kept models and metadata.json into ``output_root/<dir_name>``.

    ``models`` maps "<target>_<horizon>" -> fitted sklearn estimator.
    ``metadata`` is merged with required fields before writing.
    """
    out = _ensure_dir(output_root / dir_name)
    for key, estimator in models.items():
        joblib.dump(estimator, out / f"{key}.joblib")
    meta = {
        "model_type": "sklearn.ensemble.HistGradientBoostingRegressor",
        "model_version": MODEL_VERSION,
        "trained_at": _now_iso(),
        "feature_schema": list(FEATURE_COLUMNS),
        "horizons": list(HORIZONS),
        "targets": list(TARGET_VARS),
        **metadata,
    }
    (out / METADATA_FILE).write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    logger.info("Saved %d model(s) + metadata to %s", len(models), out)
    return out


def load_metadata(model_dir: Path) -> Optional[Dict[str, Any]]:
    """Load metadata.json from a model directory (None if missing)."""
    path = model_dir / METADATA_FILE
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read metadata %s: %s", path, exc)
        return None


def list_model_dirs(models_root: Path) -> List[Path]:
    """Return immediate subdirectories of ``models_root`` that contain metadata.json."""
    if not models_root.exists():
        return []
    return sorted(p for p in models_root.iterdir() if p.is_dir() and (p / METADATA_FILE).exists())


def _coverage_fields() -> List[str]:
    return ["geographic_coverage", "feature_schema", "training_start", "training_end"]


def validate_metadata(meta: Optional[Dict[str, Any]]) -> bool:
    """Check that a metadata dict is a usable global model artifact."""
    if not isinstance(meta, dict):
        return False
    missing = [f for f in _coverage_fields() if f not in meta]
    if missing:
        logger.warning("Model metadata missing required fields: %s", missing)
        return False
    if meta.get("feature_schema") != FEATURE_COLUMNS:
        logger.warning("Model feature schema does not match current FEATURE_COLUMNS")
        return False
    coverage = meta.get("geographic_coverage") or {}
    if not isinstance(coverage, dict) or not coverage.get("locations"):
        logger.warning("Model geographic coverage missing location table")
        return False
    return True


def training_locations(meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return the [{name, latitude, longitude}] training-location table from metadata."""
    coverage = meta.get("geographic_coverage") or {}
    return coverage.get("locations") or []


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two coordinates in kilometers."""
    import math

    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def nearest_training_location(
    meta: Dict[str, Any], lat: float, lon: float
) -> Optional[Dict[str, Any]]:
    """Return the nearest training location dict + distance_km (None if empty)."""
    locations = training_locations(meta)
    if not locations:
        return None
    best = None
    best_dist = float("inf")
    for loc in locations:
        dist = haversine_km(lat, lon, loc["latitude"], loc["longitude"])
        if dist < best_dist:
            best_dist = dist
            best = loc
    return {**best, "distance_km": round(best_dist, 2)}
