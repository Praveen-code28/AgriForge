"""Regression tests for the production-readiness audit fixes.

Covers:
 - AIReport schema keeps the crew report's ``references`` through serialization
 - Weather client falls back to OPENWEATHER_API_KEY from the environment
 - Analysis writes are atomic (no partial rows when a later step fails) and
   unhandled errors return a generic, path-free 500
 - Auth rate limiting blocks a burst of login attempts
 - TreatmentService rejects path-traversal crop/disease values
 - Image processing failures return a friendly 400 (not a 500)
"""

import io
import json

from fastapi.testclient import TestClient
from PIL import Image
from unittest.mock import MagicMock

from backend.app.api import deps
from backend.app.core.config import get_settings
from backend.app.core.rate_limit import reset_rate_limit_state
from backend.app.crew.agriforge_crew import AgriForgeCrew
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.ml.crop_validation import CropValidationLayer
from backend.app.repositories.prediction_repository import PredictionRepository
from backend.app.schemas.ai_report import AIReport
from backend.app.services.analysis_service import AnalysisService, DiseaseService, WeatherService
from backend.app.services.treatment_service import TreatmentService


def _make_test_image() -> io.BytesIO:
    buf = io.BytesIO()
    Image.new("RGB", (224, 224), color=(34, 139, 34)).save(buf, format="JPEG")
    buf.seek(0)
    return buf


class _FakeLLM:
    def __init__(self):
        self.calls = 0

    def call(self, messages):
        self.calls += 1
        if self.calls == 1:
            return "Humid conditions favour disease spread."
        if self.calls == 2:
            return "Early blight is caused by Alternaria solani."
        return json.dumps({
            "weather_summary": "warm",
            "weather_impact": "favours spread",
            "farmer_summary": "early blight detected",
            "if_untreated": "yield loss",
        })


# ---------------------------------------------------------------------------
# Fix A: crew report citations survive response-model serialization
# ---------------------------------------------------------------------------
def test_ai_report_preserves_references():
    agents = type("A", (), {"llm": _FakeLLM(), "search_tool": None})()
    crew = AgriForgeCrew(agents)

    result = crew.run(
        {"primary": {"plant": "tomato", "disease": "early_blight", "confidence": 0.91}},
        {"weather_analysis": {"risk_score": 45}},
        {"found": True, "treatment": {"immediate_actions": ["Remove infected leaves"]}},
    )

    parsed = AIReport(**result)
    dump = parsed.model_dump()
    assert "references" in dump
    assert len(dump["references"]) >= 1
    assert {"source", "field"} <= set(dump["references"][0].keys())


# ---------------------------------------------------------------------------
# Fix B: weather client reads the API key from the environment
# ---------------------------------------------------------------------------
def test_weather_client_env_key_fallback(monkeypatch):
    from ml.weather.orchestrator import WeatherIntelligence

    monkeypatch.setenv("OPENWEATHER_API_KEY", "env-secret-key")
    engine = WeatherIntelligence(knowledge_base_path="ml/weather/knowledge", api_key=None)
    client = engine._get_weather_client()
    assert client.api_key == "env-secret-key"


# ---------------------------------------------------------------------------
# Fix C + F: atomic analysis writes, generic 500, friendly image errors
# ---------------------------------------------------------------------------
def _app_with_overrides(db_session, prediction_repo=None, inference=None, rate_limit_enabled=False):
    app = create_app()
    get_settings().RATE_LIMIT_ENABLED = rate_limit_enabled

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db

    class StubInference:
        classes = ["tomato_early_blight", "tomato_healthy", "potato_late_blight"]

        def predict(self, image_path):
            return [{
                "plant": "tomato",
                "disease": "early_blight",
                "confidence": 0.91,
                "remedy": "Remove infected leaves.",
            }]

        def supported_crops_metadata(self):
            return {"tomato": ["early_blight", "healthy"]}

    stub = StubInference()
    settings = get_settings()
    treatment = TreatmentService(
        settings.repo_root / settings.KNOWLEDGE_BASE_PATH,
        default_country=settings.DEFAULT_COUNTRY,
    )
    weather_mock = MagicMock()
    weather_mock.analyze.return_value = {
        "weather_analysis": {"risk": "Moderate", "risk_score": 45}
    }

    disease_service = DiseaseService(inference or stub, CropValidationLayer())
    app.dependency_overrides[deps.get_disease_inference] = lambda: inference or stub
    app.dependency_overrides[deps.get_disease_service] = lambda: disease_service
    app.dependency_overrides[deps.get_treatment_service] = lambda: treatment
    app.dependency_overrides[deps.get_weather_service] = lambda: WeatherService(weather_mock)
    app.dependency_overrides[deps.get_analysis_service] = lambda: AnalysisService(
        disease_service, treatment, WeatherService(weather_mock)
    )
    app.dependency_overrides[deps.get_prediction_repo] = lambda: (
        prediction_repo or PredictionRepository()
    )
    return app


def _auth_token(client: TestClient) -> str:
    client.post(
        "/api/v1/auth/register",
        json={"email": "audit@example.com", "password": "secret123"},
    )
    return client.post(
        "/api/v1/auth/login",
        data={"username": "audit@example.com", "password": "secret123"},
    ).json()["access_token"]


def test_analysis_partial_write_rolls_back(db_session):
    from backend.app.models import AnalysisReport, Prediction, WeatherAnalysis

    class FailingRepo(PredictionRepository):
        def create_analysis_report(self, *args, **kwargs):
            raise RuntimeError("report write failed")

    app = _app_with_overrides(db_session, prediction_repo=FailingRepo())
    with TestClient(app, raise_server_exceptions=False) as client:
        token = _auth_token(client)
        resp = client.post(
            "/api/v1/analysis/complete",
            headers={"Authorization": f"Bearer {token}"},
            files={"image": ("leaf.jpg", _make_test_image(), "image/jpeg")},
            data={"lat": "12.97", "lon": "77.59"},
        )

    # Generic 500, no internal detail leaked.
    assert resp.status_code == 500
    assert resp.json()["detail"] == "Internal server error."
    assert "report write failed" not in resp.text

    # No partial rows: the whole transaction was rolled back.
    assert db_session.query(Prediction).count() == 0
    assert db_session.query(WeatherAnalysis).count() == 0
    assert db_session.query(AnalysisReport).count() == 0


def test_image_processing_error_returns_400(db_session):
    class BrokenInference:
        classes = []

        def predict(self, image_path):
            raise RuntimeError("PIL cannot read truncated file")

        def supported_crops_metadata(self):
            return {}

    app = _app_with_overrides(db_session, inference=BrokenInference())
    with TestClient(app) as client:
        token = _auth_token(client)
        resp = client.post(
            "/api/v1/analysis/complete",
            headers={"Authorization": f"Bearer {token}"},
            files={"image": ("leaf.jpg", _make_test_image(), "image/jpeg")},
            data={"lat": "12.97", "lon": "77.59"},
        )

    assert resp.status_code == 400
    assert "Unable to analyze" in resp.json()["detail"]
    assert "truncated file" not in resp.text


# ---------------------------------------------------------------------------
# Fix D: auth rate limiting
# ---------------------------------------------------------------------------
def test_login_rate_limit_blocks_burst(db_session):
    settings = get_settings()
    settings.RATE_LIMIT_ENABLED = True
    reset_rate_limit_state()

    app = _app_with_overrides(db_session, rate_limit_enabled=True)
    try:
        with TestClient(app) as client:
            _auth_token(client)
            statuses = []
            for _ in range(settings.AUTH_RATE_LIMIT_ATTEMPTS + 3):
                resp = client.post(
                    "/api/v1/auth/login",
                    data={"username": "audit@example.com", "password": "wrong"},
                )
                statuses.append(resp.status_code)
        assert 429 in statuses
        assert statuses[-1] == 429
    finally:
        reset_rate_limit_state()
        settings.RATE_LIMIT_ENABLED = False


# ---------------------------------------------------------------------------
# Fix E: path traversal guard in the treatment service
# ---------------------------------------------------------------------------
def test_treatment_service_rejects_path_traversal(tmp_path):
    service = TreatmentService(tmp_path, default_country="India")

    for crop, disease in [
        ("../evil", "late_blight"),
        ("potato", "../../../../etc/passwd"),
        ("potato", "late_blight"),
        (".", "late_blight"),
    ]:
        result = service.get_treatment(crop, disease)
        assert result["found"] is False
        assert result["treatment_plan"]["chemical_verified"] is False
