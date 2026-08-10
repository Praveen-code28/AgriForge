"""Feature engineering shared by training and inference.

Features are built ONLY from real observed daily weather values plus the
requested geographic location:
- location: latitude, longitude
- seasonality: cyclic day-of-year (sin/cos) and month
- lag values (t-1, t-2, t-3, t-7)
- rolling means (3-day, 7-day)

No future information is ever used to build features for a given row.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Dict, List, Sequence

# Ordered list of feature column names (the feature schema).
FEATURE_COLUMNS: List[str] = [
    "latitude",
    "longitude",
    "doy_sin",
    "doy_cos",
    "month",
    "temp_lag1",
    "temp_lag2",
    "temp_lag3",
    "temp_lag7",
    "precip_lag1",
    "precip_lag2",
    "precip_lag3",
    "precip_lag7",
    "temp_roll3",
    "temp_roll7",
    "precip_roll3",
    "precip_roll7",
]

# Forecast horizons in days.
HORIZONS: List[int] = [1, 3, 7]

# Target variable keys (column prefixes used to build *_target_{h}).
TARGET_VARS: List[str] = ["temperature", "precipitation"]

# Minimum number of observed days required to build one feature row.
MIN_WINDOW_DAYS: int = 8  # need t-7 .. t-1 (7 values) plus the row date context


def _doy_cyclic(d: date) -> tuple[float, float]:
    """Return (sin, cos) encoding of the day-of-year for seasonality."""
    doy = d.timetuple().tm_yday
    angle = 2.0 * math.pi * doy / 366.0
    return round(math.sin(angle), 6), round(math.cos(angle), 6)


def _safe_mean(values: Sequence[float]) -> float:
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def build_feature_vector(
    latitude: float,
    longitude: float,
    dates: Sequence[date],
    temps: Sequence[float],
    precip: Sequence[float],
    ref_index: int,
) -> Dict[str, float]:
    """Build the feature vector for the row at ``ref_index``.

    Uses ONLY observed values at indices ``ref_index-7 .. ref_index-1``,
    never the target row itself and never any future value. Latitude and
    longitude are the requested location (the user's actual coordinates).
    """
    if ref_index < 7:
        raise ValueError(
            f"ref_index must be >= 7 to build lag/rolling features (got {ref_index})"
        )
    if not (len(dates) > ref_index and len(temps) > ref_index and len(precip) > ref_index):
        raise ValueError("Not enough observations to build features")

    idx = ref_index
    doy_sin, doy_cos = _doy_cyclic(dates[idx])

    return {
        "latitude": round(float(latitude), 5),
        "longitude": round(float(longitude), 5),
        "doy_sin": doy_sin,
        "doy_cos": doy_cos,
        "month": float(dates[idx].month),
        "temp_lag1": round(float(temps[idx - 1]), 4),
        "temp_lag2": round(float(temps[idx - 2]), 4),
        "temp_lag3": round(float(temps[idx - 3]), 4),
        "temp_lag7": round(float(temps[idx - 7]), 4),
        "precip_lag1": round(float(precip[idx - 1]), 4),
        "precip_lag2": round(float(precip[idx - 2]), 4),
        "precip_lag3": round(float(precip[idx - 3]), 4),
        "precip_lag7": round(float(precip[idx - 7]), 4),
        "temp_roll3": _safe_mean(temps[idx - 3:idx]),
        "temp_roll7": _safe_mean(temps[idx - 7:idx]),
        "precip_roll3": _safe_mean(precip[idx - 3:idx]),
        "precip_roll7": _safe_mean(precip[idx - 7:idx]),
    }


def feature_vector_to_list(features: Dict[str, float]) -> List[float]:
    """Return feature values in FEATURE_COLUMNS order (for model input)."""
    return [features[name] for name in FEATURE_COLUMNS]
