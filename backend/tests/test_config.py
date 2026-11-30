import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from config import Settings, settings
from main import app


def test_content_security_policy_excludes_localhost_in_production():
    """Production and staging CSP must omit localhost connect-src entries."""
    prod_settings = Settings(ENV="production")
    assert "localhost" not in prod_settings.content_security_policy
    assert "127.0.0.1" not in prod_settings.content_security_policy
    assert "connect-src 'self' https://api.fda.gov;" in prod_settings.content_security_policy

    staging_settings = Settings(ENV="staging")
    assert "localhost" not in staging_settings.content_security_policy
    assert "127.0.0.1" not in staging_settings.content_security_policy


def test_content_security_policy_includes_localhost_in_development():
    """Development CSP must allow localhost and 127.0.0.1 connect-src targets and drive middleware header."""
    dev_settings = Settings(ENV="development")
    assert "http://localhost:*" in dev_settings.content_security_policy
    assert "http://127.0.0.1:*" in dev_settings.content_security_policy

    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.headers.get("Content-Security-Policy") == settings.content_security_policy
