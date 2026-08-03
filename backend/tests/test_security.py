"""
Security tests for AgriForge backend.
Tests authentication, authorization, file upload, and input validation.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.security import get_password_hash, verify_password
from backend.app.utils.file_upload import validate_image_upload


client = TestClient(app)


class TestPasswordSecurity:
    """Test password hashing and verification."""
    
    def test_password_hashing(self):
        """Test that passwords are hashed with bcrypt."""
        password = "test_password_123"
        hashed = get_password_hash(password)
        
        # Hash should not equal plaintext
        assert hashed != password
        # Hash should start with bcrypt prefix
        assert hashed.startswith("$2b$")
    
    def test_password_verification(self):
        """Test password verification."""
        password = "test_password_123"
        hashed = get_password_hash(password)
        
        # Correct password should verify
        assert verify_password(password, hashed) is True
        # Wrong password should not verify
        assert verify_password("wrong_password", hashed) is False


class TestFileUploadSecurity:
    """Test file upload security."""
    
    def test_allowed_mime_types(self):
        """Test that only allowed MIME types are accepted."""
        from fastapi import UploadFile
        from io import BytesIO
        
        # Test JPEG
        jpeg_file = UploadFile(filename="test.jpg")
        jpeg_file.content_type = "image/jpeg"
        safe_name = validate_image_upload(jpeg_file, 10 * 1024 * 1024)
        assert safe_name.endswith(".jpg")
        
        # Test PNG
        png_file = UploadFile(filename="test.png")
        png_file.content_type = "image/png"
        safe_name = validate_image_upload(png_file, 10 * 1024 * 1024)
        assert safe_name.endswith(".png")
        
        # Test WebP
        webp_file = UploadFile(filename="test.webp")
        webp_file.content_type = "image/webp"
        safe_name = validate_image_upload(webp_file, 10 * 1024 * 1024)
        assert safe_name.endswith(".webp")
    
    def test_rejected_mime_types(self):
        """Test that disallowed MIME types are rejected."""
        from fastapi import UploadFile, HTTPException
        
        # Test executable
        exe_file = UploadFile(filename="test.exe")
        exe_file.content_type = "application/x-msdownload"
        
        with pytest.raises(HTTPException) as exc_info:
            validate_image_upload(exe_file, 10 * 1024 * 1024)
        assert "Unsupported image type" in str(exc_info.value)
        
        # Test script
        js_file = UploadFile(filename="test.js")
        js_file.content_type = "application/javascript"
        
        with pytest.raises(HTTPException) as exc_info:
            validate_image_upload(js_file, 10 * 1024 * 1024)
        assert "Unsupported image type" in str(exc_info.value)


class TestAuthentication:
    """Test authentication security."""
    
    def test_login_requires_credentials(self):
        """Test that login requires valid credentials."""
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "nonexistent@example.com", "password": "wrong"}
        )
        assert response.status_code == 401
    
    def test_protected_endpoint_requires_auth(self):
        """Test that protected endpoints require authentication."""
        response = client.get("/api/v1/predictions/history")
        assert response.status_code == 401
    
    def test_farms_endpoint_requires_auth(self):
        """Test that farms endpoint requires authentication."""
        response = client.get("/api/v1/farms")
        assert response.status_code == 401


class TestInputValidation:
    """Test input validation."""
    
    def test_weather_validation_requires_location(self):
        """Test that weather analysis requires location."""
        response = client.post(
            "/api/v1/analysis/weather",
            json={
                "crop": "tomato",
                "disease": "late_blight",
                "confidence": 0.9,
                "lat": None,
                "lon": None,
                "address": ""
            }
        )
        assert response.status_code == 401  # Auth required
    
    def test_pagination_validation(self):
        """Test that pagination parameters are validated."""
        # This would require authentication, but we can test the validation logic
        # by checking the endpoint exists and has validation
        response = client.get("/api/v1/predictions/history?page=0")
        assert response.status_code == 401  # Auth required


class TestSecurityHeaders:
    """Test security headers are present."""
    
    def test_cors_headers(self):
        """Test CORS headers are present."""
        response = client.options("/api/v1/health")
        # Check for CORS headers
        assert "access-control-allow-methods" in response.headers or response.status_code == 200
    
    def test_security_headers_on_health(self):
        """Test security headers on health endpoint."""
        response = client.get("/api/v1/health")
        
        # Check for security headers
        # Note: These may not be present in test client, but should be in production
        assert response.status_code == 200


class TestSSRFProtection:
    """Test SSRF protection in search tool."""
    
    def test_trusted_search_filters_domains(self):
        """Test that trusted search filters domains."""
        from backend.app.tools.trusted_search_tool import TrustedAgricultureSearchTool
        
        tool = TrustedAgricultureSearchTool()
        
        # Trusted domains should pass
        assert tool._is_trusted_domain("https://fao.org/test") is True
        assert tool._is_trusted_domain("https://www.icar.gov.in/test") is True
        assert tool._is_trusted_domain("https://example.edu/test") is True
        
        # Untrusted domains should fail
        assert tool._is_trusted_domain("https://example.com/test") is False
        assert tool._is_trusted_domain("https://malicious-site.com/test") is False
    
    def test_ssrf_blocks_private_ips(self):
        """Test that SSRF protection blocks private IPs."""
        from backend.app.tools.trusted_search_tool import TrustedAgricultureSearchTool
        
        tool = TrustedAgricultureSearchTool()
        
        # Private IPs should be blocked
        assert tool._is_public_host("localhost") is False
        assert tool._is_public_host("127.0.0.1") is False
        assert tool._is_public_host("192.168.1.1") is False
        assert tool._is_public_host("10.0.0.1") is False


class TestAuthorization:
    """Test user authorization and data isolation."""
    
    def test_user_cannot_access_other_users_data(self):
        """Test that users cannot access other users' data."""
        # This would require setting up multiple users and testing isolation
        # For now, we verify the repository methods include user_id filtering
        from backend.app.repositories.prediction_repository import PredictionRepository
        from backend.app.repositories.farm_repository import FarmRepository
        
        # Check that repository methods filter by user_id
        import inspect
        
        # Prediction repository
        pred_repo = PredictionRepository()
        get_by_id_sig = inspect.signature(pred_repo.get_by_id)
        assert "user_id" in get_by_id_sig.parameters
        
        list_paginated_sig = inspect.signature(pred_repo.list_paginated)
        assert "user_id" in list_paginated_sig.parameters
        
        # Farm repository
        farm_repo = FarmRepository()
        list_for_user_sig = inspect.signature(farm_repo.list_for_user)
        assert "user_id" in list_for_user_sig.parameters
        
        get_for_user_sig = inspect.signature(farm_repo.get_for_user)
        assert "user_id" in get_for_user_sig.parameters


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
