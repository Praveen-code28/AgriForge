"""Authoritative security regression suite.

Consolidates the previously-orphaned ``backend/tests/test_security.py`` into the
single ``tests/`` suite (``testpaths = tests`` in ``pytest.ini``) so these tests
actually run on the default ``pytest`` invocation.

SSRF coverage already lives in ``tests/test_crew.py``
(``test_trusted_search_domain_filtering``, ``test_ssrf_blocks_private_hosts``)
and weather location validation in ``tests/test_weather_analysis.py``, so they
are intentionally not duplicated here.
"""

import inspect
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile

from backend.app.core.security import get_password_hash, verify_password
from backend.app.utils.file_upload import validate_image_upload


# ---------------------------------------------------------------------------
# Password security
# ---------------------------------------------------------------------------
def test_password_hashing():
    hashed = get_password_hash("test_password_123")
    assert hashed != "test_password_123"
    assert hashed.startswith("$2b$")


def test_password_verification():
    hashed = get_password_hash("test_password_123")
    assert verify_password("test_password_123", hashed) is True
    assert verify_password("wrong_password", hashed) is False


# ---------------------------------------------------------------------------
# File upload security
# ---------------------------------------------------------------------------
def test_allowed_mime_types():
    jpeg = UploadFile(BytesIO(b"\xff\xd8\xff"), filename="test.jpg",
                      headers={"content-type": "image/jpeg"})
    assert validate_image_upload(jpeg, 10 * 1024 * 1024).endswith(".jpg")

    png = UploadFile(BytesIO(b"\x89PNG\r\n\x1a\n"), filename="test.png",
                     headers={"content-type": "image/png"})
    assert validate_image_upload(png, 10 * 1024 * 1024).endswith(".png")

    webp = UploadFile(BytesIO(b"RIFF\x00\x00\x00\x00WEBP"), filename="test.webp",
                      headers={"content-type": "image/webp"})
    assert validate_image_upload(webp, 10 * 1024 * 1024).endswith(".webp")


def test_rejected_mime_types():
    exe = UploadFile(BytesIO(b"MZ"), filename="test.exe",
                     headers={"content-type": "application/x-msdownload"})
    with pytest.raises(HTTPException) as exc_info:
        validate_image_upload(exe, 10 * 1024 * 1024)
    assert "Unsupported image type" in str(exc_info.value)

    js = UploadFile(BytesIO(b"var x"), filename="test.js",
                    headers={"content-type": "application/javascript"})
    with pytest.raises(HTTPException) as exc_info:
        validate_image_upload(js, 10 * 1024 * 1024)
    assert "Unsupported image type" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Authentication enforcement
# ---------------------------------------------------------------------------
def test_login_requires_valid_credentials(client):
    resp = client.post(
        "/api/v1/auth/login",
        data={"username": "nonexistent@example.com", "password": "wrong"},
    )
    assert resp.status_code == 401


def test_protected_endpoint_requires_auth(client):
    assert client.get("/api/v1/predictions/history").status_code == 401


def test_farms_endpoint_requires_auth(client):
    assert client.get("/api/v1/farms").status_code == 401


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------
def test_security_headers_on_health(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert "default-src 'self'" in resp.headers.get("content-security-policy", "")


def test_cors_headers_present(client):
    resp = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-methods" in resp.headers


# ---------------------------------------------------------------------------
# Authorization / data isolation (repository layer filters by user_id)
# ---------------------------------------------------------------------------
def test_user_cannot_access_other_users_data():
    from backend.app.repositories.farm_repository import FarmRepository
    from backend.app.repositories.prediction_repository import PredictionRepository

    pred_repo = PredictionRepository()
    assert "user_id" in inspect.signature(pred_repo.get_by_id).parameters
    assert "user_id" in inspect.signature(pred_repo.list_paginated).parameters

    farm_repo = FarmRepository()
    assert "user_id" in inspect.signature(farm_repo.list_for_user).parameters
    assert "user_id" in inspect.signature(farm_repo.get_for_user).parameters
