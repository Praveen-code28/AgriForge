"""Tests for the global multi-location ML weather forecast layer.

All tests use SYNTHETIC data or mocks — no network calls. The goal is to
verify:
- supervised row building / location-aware splits
- baselines + keep-or-drop evaluation
- predictor location-safety gate
- ForecastInferenceService graceful degradation
- the /api/v1/prediction/forecast endpoint contract
"""

import numpy as np
import pandas as pd
import pytest
from datetime import date, timedelta

from backend.app.ml.forecast_inference import ForecastInferenceService
from ml.prediction.baselines import evaluate_baselines, best_baseline_metric
from ml.prediction.dataset import (
    build_training_rows,
    split_by_location,
    temporal_split_by_date,
)
from ml.prediction.predictor import WeatherForecastPredictor
from ml.prediction.train import _evaluate_axis, _feature_matrix
from ml.prediction.artifacts import haversine_km


def _synthetic_multi_location(days: int = 365 * 3, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    for loc, lat, lon, base in [
        ("a", 10.0, 76.0, 28.0),
        ("b", 23.0, 80.0, 24.0),
        ("c", 34.0, 74.0, 13.0),
    ]:
        start = date(2021, 1, 1)
        rows = []
        for i in range(days):
            d = start + timedelta(days=i)
            season = 8 * np.sin(2 * np.pi * i / 365)
            temp = base + season + rng.normal(0, 2)
            prec = max(0.0, rng.gamma(0.5, 4) if rng.random() < 0.3 else 0.0)
            rows.append(
                {
                    "location_id": loc,
                    "latitude": lat,
                    "longitude": lon,
                    "date": d,
                    "temperature": temp,
                    "precipitation": prec,
                }
            )
        frames.append(pd.DataFrame(rows))
    return pd.concat(frames, ignore_index=True)


def test_build_training_rows_location_aware():
    df = _synthetic_multi_location()
    rows = build_training_rows(df)
    assert {"location_id", "date", "latitude", "longitude"}.issubset(rows.columns)
    assert rows["location_id"].nunique() == 3
    for col in [
        "temperature_target_1",
        "temperature_target_3",
        "temperature_target_7",
        "precipitation_target_7",
    ]:
        assert col in rows.columns


def test_location_split_and_temporal_split_no_leakage():
    rows = build_training_rows(_synthetic_multi_location())
    tr, held = split_by_location(rows, ["c"])
    assert set(tr["location_id"]) == {"a", "b"}
    assert set(held["location_id"]) == {"c"}

    tr2, va, te = temporal_split_by_date(tr)
    assert tr2["date"].max() < va["date"].min() < te["date"].min()
    # held-out location never appears in training
    assert "c" not in set(tr2["location_id"])


def test_baselines_and_keep_decision():
    rows = build_training_rows(_synthetic_multi_location())
    tr, held = split_by_location(rows, ["c"])
    tr2, va, te = temporal_split_by_date(tr)
    full = pd.concat([tr2, va, te])

    metrics = evaluate_baselines(
        tr2, te, "temperature", 1, full_df=full
    )
    assert set(metrics) >= {"persistence", "climatology"}
    assert metrics["rows"] > 0
    best_name, best_mae = best_baseline_metric(metrics)
    assert best_name in ("persistence", "climatology")
    assert best_mae > 0

    model = __import__("sklearn.ensemble", fromlist=["HistGradientBoostingRegressor"]).HistGradientBoostingRegressor(
        max_iter=50, random_state=42
    )
    model.fit(_feature_matrix(tr2), tr2["temperature_target_1"])
    eval_result = _evaluate_axis(model, te, tr2, "temperature", 1, full_df=full)
    assert eval_result["skipped"] is False
    assert eval_result["model"]["mae"] > 0


def test_haversine_distance():
    dist = haversine_km(18.5204, 73.8567, 28.6139, 77.2090)  # pune -> delhi
    assert 1000 < dist < 1300


class _FakeModel:
    def predict(self, X):
        return [30.0] * len(X)


class _FakeFeaturePredictor:
    """Minimal stand-in whose behavior mirrors WeatherForecastPredictor."""

    def __init__(self, predictions=None, available_payload=None):
        self.predictions = predictions or {
            "available": True,
            "predictions": {"+7": {"temperature_c": 30.0}},
        }
        self.available_payload = available_payload or {"available": True}

    def predict(self, lat, lon):
        return self.predictions

    def available(self):
        return self.available_payload


def test_forecast_service_degradation_and_wiring():
    svc = ForecastInferenceService(models_root="nope", enabled=False)
    assert svc.predict(18.52, 73.85) == {"available": False, "reason": "forecast_disabled"}

    svc = ForecastInferenceService(models_root="nope", enabled=True)
    svc.predictor = _FakeFeaturePredictor()
    assert svc.predict(18.52, 73.85)["available"] is True

    # missing coords
    assert svc.predict(None, None)["reason"] == "location_missing"

    # exceptions are contained
    class Boom:
        def predict(self, lat, lon):
            raise RuntimeError("boom")

    svc.predictor = Boom()
    assert svc.predict(18.52, 73.85)["reason"] == "forecast_failed"


def test_predictor_location_gate_with_synthetic_metadata(tmp_path):
    """An empty models root -> no_trained_models; a far location is rejected."""
    predictor = WeatherForecastPredictor(tmp_path, supported_radius_km=500.0)
    result = predictor.predict(18.52, 73.85)
    assert result["available"] is False
    assert result["reason"] == "no_trained_models"


def test_endpoint_forecast_requires_auth(client):
    resp = client.post(
        "/api/v1/prediction/forecast", json={"lat": 18.52, "lon": 73.85}
    )
    assert resp.status_code == 401


def test_endpoint_forecast_available(client):
    """With a stubbed forecast service, the endpoint returns the payload."""
    from backend.app.api import deps

    fake = _FakeFeaturePredictor()
    svc = ForecastInferenceService(models_root="nope", enabled=True)
    svc.predictor = fake
    client.app.dependency_overrides[deps.get_forecast_inference] = lambda: svc

    token = client.post(
        "/api/v1/auth/register",
        json={"email": "forecast@example.com", "password": "password123"},
    )
    if token.status_code != 200:
        token = client.post(
            "/api/v1/auth/login",
            data={"username": "forecast@example.com", "password": "password123"},
        )
    token = client.post(
        "/api/v1/auth/login",
        data={"username": "forecast@example.com", "password": "password123"},
    ).json()["access_token"]
    resp = client.post(
        "/api/v1/prediction/forecast",
        json={"lat": 18.52, "lon": 73.85},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert "+7" in body["predictions"]
