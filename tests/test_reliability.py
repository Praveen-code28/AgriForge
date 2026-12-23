"""Reliability and regression tests for the production-hardening changes.

Covers the bug fixes made during the QA pass:
 - disease service confidence-margin output and error mapping
 - password hashing edge cases (bcrypt 72-byte limit, malformed hashes)
 - location resolution never fabricates coordinates
 - weather HTTP client timeouts
 - database init does not run create_all() against PostgreSQL
 - API validation: uploads, pagination, ownership, bounds, duplicate email
 - combined analysis tolerates skipped weather data
"""

import io
from unittest.mock import MagicMock

import pytest
import requests
from PIL import Image

from backend.app.core.exceptions import ImageProcessingError
from backend.app.core.security import (
    MAX_PASSWORD_BYTES,
    get_password_hash,
    verify_password,
)
from backend.app.ml.crop_validation import CropValidationLayer
from backend.app.services.analysis_service import AnalysisService, DiseaseService, WeatherService
from ml.weather.location import LocationResolver
from ml.weather.weather_client import OpenWeatherMapClient


def _image_bytes() -> io.BytesIO:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(20, 120, 20)).save(buf, format="JPEG")
    buf.seek(0)
    return buf


def _register_and_login(client, email="reliability@test.com"):
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "goodpassword", "full_name": "QA"},
    )
    response = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "goodpassword"},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# ---------------------------------------------------------------------------
# Disease service
# ---------------------------------------------------------------------------
class _FakeInference:
    def __init__(self, predictions=None, error=None):
        self._predictions = predictions or []
        self._error = error

    def predict(self, image_path):
        if self._error:
            raise self._error
        return self._predictions

    def supported_crops_metadata(self):
        return {"tomato": ["early_blight", "healthy"]}


def test_disease_service_reports_confidence_margin():
    predictions = [
        {"plant": "tomato", "disease": "early_blight", "confidence": 0.91},
        {"plant": "tomato", "disease": "late_blight", "confidence": 0.06},
        {"plant": "tomato", "disease": "healthy", "confidence": 0.03},
    ]
    service = DiseaseService(_FakeInference(predictions), CropValidationLayer())

    result = service.predict_disease("leaf.jpg")

    assert result["primary"]["disease"] == "early_blight"
    assert result["confidence_interval"] == pytest.approx(0.85)
    assert result["crop_validation"]["is_supported_crop"] is True


def test_disease_service_single_prediction_margin_is_zero():
    service = DiseaseService(
        _FakeInference([{"plant": "potato", "disease": "healthy", "confidence": 0.8}]),
        CropValidationLayer(),
    )
    assert service.predict_disease("leaf.jpg")["confidence_interval"] == 0.0


def test_disease_service_maps_unexpected_errors_to_image_processing_error():
    service = DiseaseService(_FakeInference(error=RuntimeError("corrupt file")), CropValidationLayer())
    with pytest.raises(ImageProcessingError):
        service.predict_disease("leaf.jpg")


# ---------------------------------------------------------------------------
# Password / JWT utilities
# ---------------------------------------------------------------------------
def test_verify_password_rejects_malformed_hash_without_raising():
    assert verify_password("anything", "not-a-bcrypt-hash") is False


def test_get_password_hash_rejects_over_long_password():
    with pytest.raises(ValueError):
        get_password_hash("a" * (MAX_PASSWORD_BYTES + 1))


def test_register_rejects_over_long_password(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "long@test.com", "password": "a" * 80},
    )
    assert response.status_code == 422


def test_register_duplicate_email_returns_400(client):
    payload = {"email": "dupe@test.com", "password": "goodpassword"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 400


# ---------------------------------------------------------------------------
# Location resolution
# ---------------------------------------------------------------------------
def test_coordinate_resolution_does_not_invent_district_names():
    location = LocationResolver().resolve(lat=12.97, lon=77.59)
    assert (location.lat, location.lon) == (12.97, 77.59)
    assert location.district is None
    assert location.state is None


def test_address_resolution_uses_geocoder(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "results": [
                    {
                        "name": "Bengaluru",
                        "latitude": 12.9763,
                        "longitude": 77.5929,
                        "admin1": "Karnataka",
                        "admin2": "Bengaluru Urban",
                        "country": "India",
                    }
                ]
            }

    calls = {}

    def fake_get(url, params=None, timeout=None):
        calls["url"] = url
        calls["params"] = params
        calls["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("ml.weather.location.requests.get", fake_get)

    location = LocationResolver().resolve(address="Bengaluru")

    assert location.lat == pytest.approx(12.9763)
    assert location.state == "Karnataka"
    assert calls["timeout"] == 8
    assert calls["params"]["name"] == "Bengaluru"


def test_address_resolution_failure_raises_instead_of_fabricating(monkeypatch):
    def fake_get(*args, **kwargs):
        raise requests.Timeout("slow")

    monkeypatch.setattr("ml.weather.location.requests.get", fake_get)

    with pytest.raises(ValueError):
        LocationResolver().resolve(address="Nowhere")


def test_address_resolution_without_results_raises(monkeypatch):
    class EmptyResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"results": []}

    monkeypatch.setattr(
        "ml.weather.location.requests.get", lambda *a, **k: EmptyResponse()
    )

    with pytest.raises(ValueError):
        LocationResolver().resolve(address="atlantis")


# ---------------------------------------------------------------------------
# Weather client
# ---------------------------------------------------------------------------
def test_weather_client_sends_timeout(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "main": {"temp": 25.0, "humidity": 60, "pressure": 1010},
                "weather": [{"description": "clear sky"}],
                "wind": {"speed": 2.5},
                "clouds": {"all": 10},
            }

    def fake_get(url, params=None, timeout=None):
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("ml.weather.weather_client.requests.get", fake_get)

    weather = OpenWeatherMapClient(api_key="test-key").get_current(1.0, 2.0)

    assert captured["timeout"] == OpenWeatherMapClient.REQUEST_TIMEOUT_SECONDS
    assert weather.wind_speed == pytest.approx(9.0)
    assert weather.condition == "clear sky"


def test_weather_client_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    with pytest.raises(ValueError):
        OpenWeatherMapClient(api_key=None)


# ---------------------------------------------------------------------------
# Database initialization
# ---------------------------------------------------------------------------
def test_init_db_skips_create_all_on_postgres(monkeypatch):
    from backend.app.db import session as db_session
    from backend.app.models import Base

    monkeypatch.setattr(db_session, "is_sqlite", lambda: False)

    def fail(*args, **kwargs):
        raise AssertionError("create_all must not run against PostgreSQL")

    monkeypatch.setattr(Base.metadata, "create_all", fail)

    # Must return without touching metadata (PostgreSQL schema is Alembic-owned).
    db_session.init_db()


# ---------------------------------------------------------------------------
# API validation / authorization
# ---------------------------------------------------------------------------
def test_upload_with_spoofed_content_type_is_rejected(client):
    headers = _register_and_login(client)
    response = client.post(
        "/api/v1/analysis/complete",
        headers=headers,
        files={"image": ("leaf.jpg", b"not really a jpeg", "image/jpeg")},
    )
    assert response.status_code == 400
    assert "does not match" in response.json()["detail"].lower()


def test_unsupported_upload_type_is_rejected(client):
    headers = _register_and_login(client, "mime@test.com")
    response = client.post(
        "/api/v1/analysis/complete",
        headers=headers,
        files={"image": ("leaf.gif", b"GIF89a", "image/gif")},
    )
    assert response.status_code == 400


def test_pagination_rejects_invalid_bounds(client):
    headers = _register_and_login(client, "page@test.com")
    assert client.get("/api/v1/predictions/history?page=0", headers=headers).status_code == 400
    assert client.get("/api/v1/predictions/history?page_size=500", headers=headers).status_code == 400


def test_weather_endpoint_rejects_unsupported_crop(client):
    headers = _register_and_login(client, "crop@test.com")
    response = client.post(
        "/api/v1/analysis/weather",
        headers=headers,
        json={"crop": "rice", "disease": "blast", "confidence": 0.9, "lat": 1.0, "lon": 2.0},
    )
    assert response.status_code == 422


def test_weather_endpoint_requires_both_coordinates(client):
    headers = _register_and_login(client, "coords@test.com")
    response = client.post(
        "/api/v1/analysis/weather",
        headers=headers,
        json={"crop": "tomato", "disease": "healthy", "confidence": 0.9, "lat": 1.0},
    )
    assert response.status_code == 422


def test_prediction_cannot_use_another_users_farm(client):
    owner = _register_and_login(client, "owner@test.com")
    other = _register_and_login(client, "other@test.com")
    farm = client.post(
        "/api/v1/farms", headers=owner, json={"name": "Owner field"}
    ).json()

    response = client.post(
        "/api/v1/analysis/complete",
        headers=other,
        files={"image": ("leaf.jpg", _image_bytes(), "image/jpeg")},
        data={"farm_id": str(farm["id"])},
    )

    assert response.status_code == 403


def test_analysis_without_auth_is_rejected(client):
    response = client.post(
        "/api/v1/analysis/complete",
        files={"image": ("leaf.jpg", _image_bytes(), "image/jpeg")},
    )
    assert response.status_code == 401


def test_yield_prediction_validates_soil_bounds(client):
    headers = _register_and_login(client, "yield@test.com")
    response = client.post(
        "/api/v1/analysis/yield",
        headers=headers,
        json={"soil_ph": 20, "nitrogen": 100, "phosphorus": 40, "potassium": 150, "crop": "tomato"},
    )
    assert response.status_code == 422


def test_health_reports_dependencies(client):
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["database"] == "available"
    assert "dl_model" in body and "llm" in body


# ---------------------------------------------------------------------------
# Combined analysis with missing weather
# ---------------------------------------------------------------------------
def test_combined_analysis_handles_skipped_weather():
    predictions = [
        {"plant": "tomato", "disease": "early_blight", "confidence": 0.9},
        {"plant": "tomato", "disease": "late_blight", "confidence": 0.05},
    ]
    treatment = MagicMock()
    treatment.get_treatment.return_value = {"found": True, "farmer_advice": "Remove leaves"}
    weather = MagicMock()
    weather.analyze.return_value = {"skipped": True, "reason": "no location"}

    service = AnalysisService(
        DiseaseService(_FakeInference(predictions), CropValidationLayer()),
        treatment,
        WeatherService(weather),
    )

    result = service.complete_analysis("leaf.jpg")

    assert result["combined"]["crop"] == "tomato"
    assert result["combined"]["weather_risk"] is None
    assert result["combined"]["spray_today"] is None
    assert result["weather"]["skipped"] is True


def test_analysis_weather_service_routes_healthy_to_summary():
    inference = MagicMock()
    inference.analyze_healthy_summary.return_value = {"skipped": True}

    result = WeatherService(inference).analyze("tomato", "healthy", 1.0, 1.0, 2.0)

    assert result["skipped"] is True
    inference.analyze_healthy_summary.assert_called_once()
    inference.analyze.assert_not_called()


# ---------------------------------------------------------------------------
# Database URL normalization (psycopg2 driver must stay explicit)
# ---------------------------------------------------------------------------
import pytest as _pytest

from backend.app.core.config import Settings


@_pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "postgres://user:pass@db:5432/agriforge",
            "postgresql+psycopg2://user:pass@db:5432/agriforge",
        ),
        (
            "postgresql://user:pass@db:5432/agriforge",
            "postgresql+psycopg2://user:pass@db:5432/agriforge",
        ),
        (
            "postgresql+psycopg2://user:pass@db:5432/agriforge",
            "postgresql+psycopg2://user:pass@db:5432/agriforge",
        ),
        ("sqlite:///./local.db", "sqlite:///./local.db"),
    ],
)
def test_database_url_normalization_keeps_psycopg2(raw, expected):
    settings = Settings(_env_file=None, DATABASE_URL=raw)
    assert settings.DATABASE_URL == expected


# ---------------------------------------------------------------------------
# Engine selection must honour explicit-driver PostgreSQL URLs
# ---------------------------------------------------------------------------
from types import SimpleNamespace as _Namespace

import backend.app.db.session as _session_module
from backend.app.db.session import _database_backend


@_pytest.mark.parametrize(
    ("url", "backend"),
    [
        ("postgresql+psycopg2://u:p@db:5432/x", "postgresql"),
        ("postgresql://u:p@db:5432/x", "postgresql"),
        ("sqlite:///./local.db", "sqlite"),
    ],
)
def test_database_backend_ignores_driver_suffix(url, backend):
    assert _database_backend(url) == backend


def test_create_engine_does_not_silently_fall_back_to_sqlite(monkeypatch):
    """A normalized postgresql+psycopg2 URL must enter the Postgres branch.

    Regression: an earlier ``startswith("postgresql://")`` check missed the
    ``+psycopg2`` form and silently returned a SQLite engine even when
    ALLOW_SQLITE_FALLBACK was false.
    """
    monkeypatch.setattr(
        _session_module,
        "settings",
        _Namespace(
            DATABASE_URL="postgresql+psycopg2://u:p@db:5432/x",
            DB_CONNECT_TIMEOUT_SECONDS=5,
            ALLOW_SQLITE_FALLBACK=False,
        ),
    )

    attempted = []

    def _fake_build(url):
        attempted.append(url)
        if "sqlite" in url:
            return object()  # would represent the silent-fallback bug
        raise ConnectionError("database down")

    monkeypatch.setattr(_session_module, "_build_engine", _fake_build)

    with _pytest.raises(RuntimeError):
        _session_module._create_engine()

    assert attempted and attempted[0].startswith("postgresql+psycopg2://")


def test_rate_limiter_evicts_keys_when_bounded(monkeypatch):
    from backend.app.core import rate_limit

    rate_limit.reset_rate_limit_state()
    monkeypatch.setattr(rate_limit, "MAX_TRACKED_KEYS", 3)
    limiter = rate_limit.InMemoryRateLimiter(attempts=2, window_seconds=60)

    assert limiter.allow("ip-1") is True
    assert limiter.allow("ip-2") is True
    assert limiter.allow("ip-3") is True
    assert limiter.allow("ip-4") is True
    assert len(rate_limit._state) <= 3
    rate_limit.reset_rate_limit_state()


def test_invalid_farm_id_does_not_leave_orphan_upload(client, tmp_path, monkeypatch):
    from backend.app.core.config import get_settings
    from tests.conftest import _make_test_image

    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    client.post(
        "/api/v1/auth/register",
        json={"email": "orphan@example.com", "password": "Password123!", "full_name": "Orphan"},
    )
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "orphan@example.com", "password": "Password123!"},
    )
    token = login.json()["access_token"]

    resp = client.post(
        "/api/v1/analysis/complete",
        headers={"Authorization": f"Bearer {token}"},
        files={"image": ("leaf.jpg", _make_test_image(), "image/jpeg")},
        data={"farm_id": "999999"},
    )
    assert resp.status_code == 403
    assert list(tmp_path.iterdir()) == []


def test_validate_config_rejects_weak_secret_in_production():
    from backend.app.core.config import Settings, validate_config

    prod_settings = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="please-change-this-development-secret-key",
    )
    summary = validate_config(prod_settings)
    assert summary["ok"] is False
    assert any("SECRET_KEY" in err for err in summary["errors"])


def test_trusted_search_rejects_userinfo_bypass():
    from backend.app.tools.trusted_search_tool import TrustedAgricultureSearchTool

    tool = TrustedAgricultureSearchTool()
    assert tool._is_trusted_domain("https://fao.org@evil.example/path") is False
    assert tool._is_trusted_domain("https://fao.org/en/") is True

