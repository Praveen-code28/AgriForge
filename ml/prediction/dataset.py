"""Real historical weather data acquisition + supervised dataset building.

Sources (both free, no API key required):
- Historical Archive API: https://archive-api.open-meteo.com/v1/archive
  (ERA5-based reanalysis, daily temperature_2m_mean + precipitation_sum)
- Realtime Forecast API with past_days: https://api.open-meteo.com/v1/forecast
  (recent observed values used to build inference-time features)

Multi-location: every row carries location_id / latitude / longitude so the
global model learns location relationships. No values are fabricated.
"""

from __future__ import annotations

from datetime import date
from typing import List, Optional, Sequence, Tuple

import pandas as pd
import requests

from .locations import Location

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
REALTIME_URL = "https://api.open-meteo.com/v1/forecast"
DAILY_VARS = "temperature_2m_mean,precipitation_sum"
TIMEOUT_SECONDS = 30
MAX_RETRIES = 5
RETRY_BACKOFF_SECONDS = 3


def _request_with_retry(url: str, params: dict, timeout: int) -> requests.Response:
    import time

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503, 504):
                wait = RETRY_BACKOFF_SECONDS * attempt
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        except requests.ConnectionError:
            if attempt == MAX_RETRIES:
                raise
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    raise RuntimeError(f"Request to {url} failed after {MAX_RETRIES} retries")


def _validate_lat_lon(lat: float, lon: float) -> None:
    if not (-90.0 <= float(lat) <= 90.0):
        raise ValueError(f"latitude out of range: {lat}")
    if not (-180.0 <= float(lon) <= 180.0):
        raise ValueError(f"longitude out of range: {lon}")


def _parse_daily(data: dict) -> pd.DataFrame:
    daily = data.get("daily", {})
    dates = [date.fromisoformat(d) for d in daily.get("time", [])]
    temps = daily.get("temperature_2m_mean", [])
    precips = daily.get("precipitation_sum", [])
    if not (len(dates) == len(temps) == len(precips)):
        raise ValueError("Inconsistent response: date/temp/precip length mismatch")
    df = pd.DataFrame(
        {
            "date": dates,
            "temperature": [float(t) if t is not None else float("nan") for t in temps],
            "precipitation": [float(p) if p is not None else float("nan") for p in precips],
        }
    )
    return df.sort_values("date").reset_index(drop=True)


def fetch_historical(
    lat: float,
    lon: float,
    start: date,
    end: date,
    timeout: int = TIMEOUT_SECONDS,
) -> pd.DataFrame:
    """Fetch real daily historical weather from Open-Meteo archive."""
    _validate_lat_lon(lat, lon)
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": DAILY_VARS,
        "timezone": "UTC",
    }
    resp = _request_with_retry(ARCHIVE_URL, params, timeout)
    return _parse_daily(resp.json())


def fetch_many_locations(
    locations: Sequence[Location],
    start: date,
    end: date,
    timeout: int = TIMEOUT_SECONDS,
) -> pd.DataFrame:
    """Fetch real daily weather for many locations and combine into one frame.

    The returned frame has columns: location_id, latitude, longitude, date,
    temperature, precipitation. A small delay is inserted between fetches to
    stay within the free API's rate limits.
    """
    import time

    frames = []
    for loc in locations:
        df = fetch_historical(loc.latitude, loc.longitude, start, end, timeout=timeout)
        df["location_id"] = loc.name
        df["latitude"] = float(loc.latitude)
        df["longitude"] = float(loc.longitude)
        frames.append(df)
        time.sleep(0.5)
    combined = pd.concat(frames, axis=0, ignore_index=True)
    return combined.sort_values(["location_id", "date"]).reset_index(drop=True)


def fetch_recent_observations(
    lat: float,
    lon: float,
    past_days: int = 14,
    timeout: int = TIMEOUT_SECONDS,
) -> pd.DataFrame:
    """Fetch recent real observations (realtime API with ``past_days``).

    Used at inference time to build lag/rolling features for an arbitrary
    user location. The returned frame is sorted ascending by date. If
    insufficient days are returned, callers should treat the model as
    unavailable rather than predict on garbage.
    """
    _validate_lat_lon(lat, lon)
    if past_days < 8:
        raise ValueError("past_days must be >= 8 to build features")
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": DAILY_VARS,
        "past_days": past_days,
        "forecast_days": 0,
        "timezone": "UTC",
    }
    resp = _request_with_retry(REALTIME_URL, params, timeout)
    return _parse_daily(resp.json())


def build_training_rows(
    df: pd.DataFrame,
    horizons: Sequence[int] = (1, 3, 7),
) -> pd.DataFrame:
    """Expand a multi-location daily series into supervised rows.

    Per location, each row at date t contains:
    - features built from observed values up to t-1 plus the location
    - targets temperature/precipitation at t+h for each h in horizons
    Rows whose targets fall outside the dataset are dropped.
    """
    from .features import build_feature_vector

    rows: List[dict] = []
    max_h = max(horizons)
    for loc_id, grp in df.groupby("location_id", sort=False):
        clean = (
            grp.dropna(subset=["temperature", "precipitation"])
            .sort_values("date")
            .reset_index(drop=True)
        )
        dates: List[date] = clean["date"].tolist()
        temps: List[float] = clean["temperature"].tolist()
        precips: List[float] = clean["precipitation"].tolist()
        lat = float(clean["latitude"].iloc[0])
        lon = float(clean["longitude"].iloc[0])
        for i in range(7, len(clean) - max_h):
            features = build_feature_vector(lat, lon, dates, temps, precips, ref_index=i)
            row: dict = {"location_id": loc_id, "date": dates[i]}
            row.update(features)
            for h in horizons:
                row[f"temperature_target_{h}"] = float(temps[i + h])
                row[f"precipitation_target_{h}"] = float(precips[i + h])
            rows.append(row)
    return pd.DataFrame(rows)


def split_by_location(
    df: pd.DataFrame, held_out_ids: Sequence[str]
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Partition rows into (train locations, held-out locations)."""
    held_set = set(held_out_ids)
    train = df[~df["location_id"].isin(held_set)]
    held_out = df[df["location_id"].isin(held_set)]
    return train.reset_index(drop=True), held_out.reset_index(drop=True)


def temporal_split_by_date(
    df: pd.DataFrame,
    val_frac: float = 0.15,
    test_frac: float = 0.15,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Chronological split by global date cutoffs (no shuffle, no leakage).

    Returns (train, val, test) where:
    - every row's date in train is before every date in val, and
    - every date in val is before every date in test.
    Rows across locations share the same date cutoffs.
    """
    if not (0 < val_frac < 1 and 0 < test_frac < 1 and val_frac + test_frac < 1):
        raise ValueError("val_frac/test_frac must be positive and sum below 1")
    dates = sorted(df["date"].unique())
    n = len(dates)
    val_cut = int(round(n * (1 - test_frac)))
    train_cut = int(round(n * (1 - val_frac - test_frac)))
    train_dates = set(dates[:train_cut])
    val_dates = set(dates[train_cut:val_cut])
    test_dates = set(dates[val_cut:])
    train = df[df["date"].isin(train_dates)]
    val = df[df["date"].isin(val_dates)]
    test = df[df["date"].isin(test_dates)]
    if len(train) == 0 or len(val) == 0 or len(test) == 0:
        raise ValueError("Split produced an empty partition; need more data rows")
    assert train["date"].max() < val["date"].min() < test["date"].min()
    return train.reset_index(drop=True), val.reset_index(drop=True), test.reset_index(drop=True)
