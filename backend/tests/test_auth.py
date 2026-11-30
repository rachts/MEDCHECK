import pytest
import sys
import os
import uuid

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from main import app, limiter
from services.auth import create_access_token

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_auth_rate_limits():
    """Keep auth tests isolated from rate-limit counters across test cases."""
    if hasattr(limiter, "reset"):
        limiter.reset()
    elif hasattr(limiter, "_storage") and hasattr(limiter._storage, "reset"):
        limiter._storage.reset()
    yield

def test_unauthorized_access_to_protected_endpoints():
    """Verify that clinical endpoints strictly return 401 Unauthorized without Bearer token."""
    check_resp = client.post("/api/check", json={"medicines": ["aspirin"]})
    assert check_resp.status_code == 401
    assert "Could not validate clinical session credentials" in check_resp.json()["detail"]

    profile_resp = client.get("/api/medicine/aspirin/profile")
    assert profile_resp.status_code == 401

    search_resp = client.get("/api/medicines/search?q=aspirin")
    assert search_resp.status_code == 401

def test_user_registration_and_login_flow():
    """Verify registration, duplicate rejection, and login JWT generation."""
    uname = f"dr_smith_{uuid.uuid4().hex[:6]}"
    pwd = "SecurePassword123!"

    # 1. Register
    reg_resp = client.post("/api/auth/register", json={
        "username": uname,
        "password": pwd,
        "email": f"{uname}@hospital.org"
    })
    assert reg_resp.status_code == 200
    reg_data = reg_resp.json()
    assert reg_data["access_token"] is not None
    assert reg_data["username"] == uname
    assert reg_data["is_guest"] is False

    # 2. Reject duplicate username.
    # The password must satisfy the complexity policy so that a 400 here proves
    # the duplicate-username branch was reached, not a 422 validation rejection.
    dup_resp = client.post("/api/auth/register", json={
        "username": uname,
        "password": "AnotherPassword1"
    })
    assert dup_resp.status_code == 400

    # 3. Successful Login
    login_resp = client.post("/api/auth/login", json={
        "username": uname,
        "password": pwd
    })
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # 4. Access protected endpoint with token
    check_resp = client.post(
        "/api/check",
        json={"medicines": ["paracetamol"]},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert check_resp.status_code == 200
    assert check_resp.json()["safe"] is True

def test_guest_session_generation():
    """Verify anonymous guest session generates a functional clinical JWT token."""
    guest_resp = client.post("/api/auth/guest")
    assert guest_resp.status_code == 200
    data = guest_resp.json()
    assert data["is_guest"] is True
    assert data["access_token"] is not None

    # Test protected call with guest token
    search_resp = client.get(
        "/api/medicines/search?q=tylenol",
        headers={"Authorization": f"Bearer {data['access_token']}"}
    )
    assert search_resp.status_code == 200


# ==============================================================================
# httpOnly session cookie (audit item 5)
#
# The token is issued in the response body AND as an httpOnly cookie so a browser
# client never has to keep it in localStorage. These tests pin both halves of
# that contract: the cookie is set with the right flags, it authenticates a
# subsequent request on its own, and logout revokes it.
# ==============================================================================

def test_auth_endpoints_set_httponly_session_cookie():
    """Every credential-issuing endpoint must plant the httpOnly session cookie."""
    guest_resp = client.post("/api/auth/guest")
    assert guest_resp.status_code == 200

    set_cookie = guest_resp.headers.get("set-cookie", "")
    assert "medcheck_session=" in set_cookie
    # Attribute names and values are case-insensitive per RFC 6265; Starlette
    # emits "SameSite=lax", so compare in lowercase rather than pinning casing.
    lowered = set_cookie.lower()
    # httpOnly is the whole point: JavaScript -- including any injected script --
    # must not be able to read this value.
    assert "httponly" in lowered
    # SameSite=Lax withholds the cookie on cross-site POST, standing in for a CSRF
    # token on this JSON API.
    assert "samesite=lax" in lowered
    # The cookie must not outlive the token it carries, or the client believes it
    # still has a session it cannot use. Guest tokens expire after 2 hours.
    assert "max-age=7200" in lowered


def test_session_cookie_alone_authenticates_a_protected_request():
    """
    A request carrying only the cookie (no Authorization header) must be accepted.
    This is the browser reload path: the in-memory token is gone, the cookie is
    all that remains, and the app must stay logged in.
    """
    cookie_client = TestClient(app)
    guest_resp = cookie_client.post("/api/auth/guest")
    assert guest_resp.status_code == 200
    assert "medcheck_session" in cookie_client.cookies

    # TestClient persists cookies on the instance; send no bearer header.
    search_resp = cookie_client.get("/api/medicines/search?q=aspirin")
    assert search_resp.status_code == 200


def test_logout_clears_the_session_cookie():
    """Logout must delete the cookie so the credential cannot be replayed."""
    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert logout_resp.json()["status"] == "logged_out"

    set_cookie = logout_resp.headers.get("set-cookie", "")
    assert "medcheck_session=" in set_cookie
    # A deletion is a Set-Cookie that expires the value immediately.
    assert 'Max-Age=0' in set_cookie or "expires=" in set_cookie.lower()


def test_authorization_header_still_takes_precedence():
    """
    A valid Bearer header must authenticate even when no cookie is present -- the
    non-browser contract is unchanged by the cookie addition.
    """
    header_only_client = TestClient(app)
    guest_resp = header_only_client.post("/api/auth/guest")
    token = guest_resp.json()["access_token"]
    header_only_client.cookies.clear()

    resp = header_only_client.get(
        "/api/medicines/search?q=aspirin",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200


# ==============================================================================
# Password length is measured in BYTES, not characters (audit item 3)
#
# bcrypt's 72-unit limit is a byte limit, and bcrypt >= 4.0 raises rather than
# truncating. The frontend used to check `password.length > 72` -- UTF-16 code
# units -- so a multi-byte password passed the form and was rejected by the API.
# These tests pin the byte semantics on the side that is authoritative.
# ==============================================================================

def test_password_byte_limit_constants_agree():
    """
    The policy bound in models.py and the algorithmic bound in services/auth.py
    are separate constants by design (one is changeable, one is not). If they ever
    drift, the validator would accept a password the hasher then truncates -- the
    exact silent-truncation failure the byte check exists to prevent.
    """
    from models import MAX_PASSWORD_BYTES, MAX_PASSWORD_CHARS
    from services.auth import BCRYPT_MAX_PASSWORD_BYTES

    assert MAX_PASSWORD_BYTES == BCRYPT_MAX_PASSWORD_BYTES
    # A UTF-8 string of N bytes is at most N characters, so the character ceiling
    # can never be looser than the byte ceiling.
    assert MAX_PASSWORD_CHARS <= MAX_PASSWORD_BYTES


def test_registration_rejects_multibyte_password_over_the_byte_limit():
    """
    33 characters, 93 bytes. Comfortably inside any character-based limit and well
    outside bcrypt's, so this is precisely the input the old character check let
    through. It must be rejected with a 422, not truncated and hashed.
    """
    over_limit = "Aa1" + ("漢" * 30)
    assert len(over_limit) <= 72          # would pass a character check
    assert len(over_limit.encode("utf-8")) > 72   # must fail the byte check

    resp = client.post("/api/auth/register", json={
        "username": f"dr_multi_{uuid.uuid4().hex[:6]}",
        "password": over_limit,
    })
    assert resp.status_code == 422


def test_registration_accepts_a_password_at_exactly_the_byte_limit():
    """72 bytes is inside the limit; the boundary must not be off by one."""
    uname = f"dr_edge_{uuid.uuid4().hex[:6]}"
    exact = "Aa1" + ("x" * 69)
    assert len(exact.encode("utf-8")) == 72

    reg_resp = client.post("/api/auth/register", json={
        "username": uname,
        "password": exact,
    })
    assert reg_resp.status_code == 200

    # And it must still verify on the way back in -- hashing and verification have
    # to encode and clamp the password identically.
    login_resp = client.post("/api/auth/login", json={
        "username": uname,
        "password": exact,
    })
    assert login_resp.status_code == 200


def test_hash_and_verify_round_trip_on_multibyte_passwords():
    """
    Below the limit, a multi-byte password must round-trip unchanged. This is the
    regression guard for the clamp helper: if hashing and verification ever slice
    at different points, this login stops working.
    """
    from services.auth import get_password_hash, verify_password

    password = "Contraseña1éèü\U0001f600"
    assert len(password.encode("utf-8")) <= 72

    hashed = get_password_hash(password)
    assert verify_password(password, hashed) is True
    assert verify_password(password + "x", hashed) is False


def test_oversized_password_at_the_hasher_truncates_instead_of_raising():
    """
    The clamp inside the hasher is a last-ditch guard for a caller that bypassed
    UserCreate. bcrypt >= 4.0 raises on input over 72 bytes, so without the clamp
    this would be a 500 rather than a degraded-but-working hash.
    """
    from services.auth import get_password_hash, verify_password

    over_limit = "Aa1" + ("漢" * 40)   # 123 bytes
    assert len(over_limit.encode("utf-8")) > 72

    hashed = get_password_hash(over_limit)
    assert verify_password(over_limit, hashed) is True


def test_rate_limit_key_distinct_for_different_users():
    """Verify rate-limit keys are distinct per user and do not collapse on JWT header."""
    from main import rate_limit_key
    from services.auth import create_access_token, SESSION_COOKIE_NAME
    from starlette.requests import Request

    token_alice = create_access_token({"sub": "alice_clinician", "uid": "uid_alice_123"})
    token_bob = create_access_token({"sub": "bob_pharmacist", "uid": "uid_bob_456"})

    # Prior bug check: token_alice[:30] is identical to token_bob[:30] (standard base64 header)
    assert token_alice[:30] == token_bob[:30]

    # 1. Bearer Header requests
    scope_a = {
        "type": "http", "method": "GET", "path": "/api/check",
        "headers": [(b"authorization", f"Bearer {token_alice}".encode())],
        "client": ("192.168.1.1", 1234)
    }
    scope_b = {
        "type": "http", "method": "GET", "path": "/api/check",
        "headers": [(b"authorization", f"Bearer {token_bob}".encode())],
        "client": ("192.168.1.1", 1234)
    }
    key_a = rate_limit_key(Request(scope_a))
    key_b = rate_limit_key(Request(scope_b))

    assert key_a != key_b, f"Keys collapsed! Both got {key_a}"
    assert "uid_alice_123" in key_a
    assert "uid_bob_456" in key_b

    # 2. Cookie-based session matches Bearer token for same user
    scope_cookie = {
        "type": "http", "method": "GET", "path": "/api/check",
        "headers": [(b"cookie", f"{SESSION_COOKIE_NAME}={token_alice}".encode())],
        "client": ("192.168.1.1", 1234)
    }
    key_cookie = rate_limit_key(Request(scope_cookie))
    assert key_cookie == key_a

    # 3. Guest requests from same IP share IP bucket
    scope_guest_1 = {
        "type": "http", "method": "GET", "path": "/api/check",
        "headers": [],
        "client": ("10.0.0.50", 1234)
    }
    scope_guest_2 = {
        "type": "http", "method": "GET", "path": "/api/check",
        "headers": [],
        "client": ("10.0.0.50", 5678)
    }
    key_g1 = rate_limit_key(Request(scope_guest_1))
    key_g2 = rate_limit_key(Request(scope_guest_2))
    assert key_g1 == key_g2
    assert "10.0.0.50" in key_g1

def test_forged_jwt_falls_back_to_ip_rate_limit_key():
    """Verify that a forged or invalidly-signed JWT falls back to client IP rather than trusting claimed uid."""
    import jwt
    from fastapi import Request
    from main import rate_limit_key

    forged_token = jwt.encode({"sub": "victim_user", "uid": "victim_uid"}, "attacker_fake_secret_key", algorithm="HS256")
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/check",
        "headers": [(b"authorization", f"Bearer {forged_token}".encode())],
        "client": ("198.51.100.99", 4321)
    }
    key = rate_limit_key(Request(scope))
    assert "victim_uid" not in key
    assert key == "ip_198.51.100.99"


@pytest.mark.asyncio
async def test_rate_limit_key_matches_auth_identity():
    """Verify rate_limit_key resolves the exact same user identity as get_current_user."""
    from fastapi.security import HTTPAuthorizationCredentials
    from starlette.requests import Request
    from main import rate_limit_key
    from services.auth import SESSION_COOKIE_NAME, create_access_token, get_current_user

    # 1. Token carrying both uid and sub (Bearer header)
    token_with_uid = create_access_token({"sub": "dr_match", "uid": "uid_match_789"})
    bearer_req = Request({
        "type": "http",
        "method": "POST",
        "path": "/api/check",
        "headers": [(b"authorization", f"Bearer {token_with_uid}".encode())],
        "client": ("127.0.0.1", 1234),
    })
    auth_user = await get_current_user(
        bearer_req,
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token_with_uid),
    )
    assert rate_limit_key(bearer_req) == f"usr_{auth_user['id']}"

    # 2. Token carrying only sub (session cookie)
    token_sub_only = create_access_token({"sub": "dr_sub_only"})
    cookie_req = Request({
        "type": "http",
        "method": "POST",
        "path": "/api/check",
        "headers": [(b"cookie", f"{SESSION_COOKIE_NAME}={token_sub_only}".encode())],
        "client": ("127.0.0.1", 1234),
    })
    cookie_user = await get_current_user(cookie_req, None)
    assert rate_limit_key(cookie_req) == f"usr_{cookie_user['id']}"


# ==============================================================================
# SEC-003: Stale guest account cleanup
# ==============================================================================

@pytest.mark.asyncio
async def test_cleanup_stale_guests_deletes_only_old_guests(tmp_path, monkeypatch, caplog):
    """
    Insert a guest row from 31 days ago, a guest row from today, and a registered
    row from 90 days ago; cleanup must delete only the 31-day-old guest.
    """
    import logging
    from contextlib import closing
    from config import settings
    from services import auth as auth_service

    db_path = str(tmp_path / "guest_cleanup.db")
    monkeypatch.setattr(settings, "SQLITE_DB_PATH", db_path)
    auth_service._init_users_table()

    with closing(auth_service._get_sqlite_auth_conn()) as conn:
        conn.execute(
            """
            INSERT INTO users (id, username, email, hashed_password, is_guest, created_at)
            VALUES (?, ?, ?, ?, 1, datetime('now', '-31 days'))
            """,
            ("guest-old", "guest_old_31d", None, "hash1"),
        )
        conn.execute(
            """
            INSERT INTO users (id, username, email, hashed_password, is_guest, created_at)
            VALUES (?, ?, ?, ?, 1, datetime('now'))
            """,
            ("guest-today", "guest_today", None, "hash2"),
        )
        conn.execute(
            """
            INSERT INTO users (id, username, email, hashed_password, is_guest, created_at)
            VALUES (?, ?, ?, ?, 0, datetime('now', '-90 days'))
            """,
            ("reg-old", "dr_veteran", "vet@hospital.org", "hash3"),
        )
        conn.commit()

    with caplog.at_level(logging.INFO, logger="auth_service"):
        deleted = await auth_service.cleanup_stale_guests()

    assert deleted == 1
    assert any("1 stale guest" in rec.getMessage() for rec in caplog.records)

    with closing(auth_service._get_sqlite_auth_conn()) as conn:
        remaining_ids = {
            row[0] for row in conn.execute("SELECT id FROM users").fetchall()
        }

    assert remaining_ids == {"guest-today", "reg-old"}

    # Second run finds nothing to delete and logs nothing at info level.
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="auth_service"):
        deleted_again = await auth_service.cleanup_stale_guests()
    assert deleted_again == 0
    assert not any("stale guest" in rec.getMessage() for rec in caplog.records)


def test_guest_endpoint_throttles_cleanup_and_ignores_cleanup_errors(monkeypatch, caplog):
    """POST /api/auth/guest throttles cleanup to once per hour and never fails if cleanup errors."""
    import logging
    from unittest.mock import AsyncMock
    from services import auth as auth_service

    monkeypatch.setattr(auth_service, "_last_guest_cleanup_at", None)
    mock_cleanup = AsyncMock(return_value=2)
    monkeypatch.setattr(auth_service, "cleanup_stale_guests", mock_cleanup)

    first = client.post("/api/auth/guest")
    assert first.status_code == 200
    assert mock_cleanup.await_count == 1

    # Immediate second guest request within the same hour skips cleanup.
    second = client.post("/api/auth/guest")
    assert second.status_code == 200
    assert mock_cleanup.await_count == 1

    # Once more than an hour has elapsed, cleanup runs again.
    monkeypatch.setattr(
        auth_service,
        "_last_guest_cleanup_at",
        auth_service._last_guest_cleanup_at - 3601,
    )
    failing_cleanup = AsyncMock(side_effect=RuntimeError("sqlite locked"))
    monkeypatch.setattr(auth_service, "cleanup_stale_guests", failing_cleanup)

    with caplog.at_level(logging.WARNING, logger="auth_service"):
        third = client.post("/api/auth/guest")

    assert third.status_code == 200
    assert third.json()["is_guest"] is True
    assert failing_cleanup.await_count == 1
    assert any("Stale guest cleanup failed" in rec.getMessage() for rec in caplog.records)


# ==============================================================================
# SEC-004: HIBP k-anonymity breached-password check
# ==============================================================================

@pytest.mark.asyncio
async def test_is_breached_password_k_anonymity_and_fail_open(monkeypatch, caplog):
    """Verify SHA-1 prefix query, count > 0 parsing, and fail-open on error/non-200."""
    import hashlib
    import logging
    import httpx
    from unittest.mock import AsyncMock, MagicMock
    from services import auth as auth_service

    sample_pwd = "Password1"
    digest = hashlib.sha1(sample_pwd.encode("utf-8")).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    seen_urls = []
    seen_timeouts = []

    def _make_mock_client(status_code=200, text="", exc=None):
        class _FakeAsyncClient:
            def __init__(self, timeout=None, **kwargs):
                seen_timeouts.append(timeout)

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                return False

            async def get(self, url, **kwargs):
                seen_urls.append(url)
                if exc is not None:
                    raise exc
                resp = MagicMock()
                resp.status_code = status_code
                resp.text = text
                return resp

        return _FakeAsyncClient

    # 1. Breached match (count > 0)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_mock_client(200, f"00000000000000000000000000000000000:1\r\n{suffix}:37\r\n"),
    )
    assert await auth_service.is_breached_password(sample_pwd) is True
    assert seen_urls == [f"https://api.pwnedpasswords.com/range/{prefix}"]
    assert seen_timeouts == [2.0]
    assert suffix not in seen_urls[0]

    # 2. Padded zero count is NOT considered breached
    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_client(200, f"{suffix}:0\r\n"))
    assert await auth_service.is_breached_password(sample_pwd) is False

    # 3. Non-200 status fails open and logs warning without leaking password/hash
    caplog.clear()
    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_client(503, "Service Unavailable"))
    with caplog.at_level(logging.WARNING, logger="auth_service"):
        assert await auth_service.is_breached_password(sample_pwd) is False
    assert any("HTTP 503" in rec.getMessage() for rec in caplog.records)
    assert sample_pwd not in caplog.text
    assert digest not in caplog.text

    # 4. Network timeout fails open and logs warning without leaking password/hash
    caplog.clear()
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_mock_client(exc=httpx.ReadTimeout("timed out")),
    )
    with caplog.at_level(logging.WARNING, logger="auth_service"):
        assert await auth_service.is_breached_password(sample_pwd) is False
    assert any("failing open" in rec.getMessage() for rec in caplog.records)
    assert sample_pwd not in caplog.text
    assert digest not in caplog.text


def test_register_rejects_breached_password_with_400_and_exact_detail(monkeypatch):
    """Breached password at /api/auth/register returns 400 and does not create user."""
    from unittest.mock import AsyncMock
    from services import auth as auth_service

    monkeypatch.setattr(auth_service, "is_breached_password", AsyncMock(return_value=True))
    uname = f"dr_breach_{uuid.uuid4().hex[:8]}"

    resp = client.post(
        "/api/auth/register",
        json={"username": uname, "password": "Password1"},
    )
    assert resp.status_code == 400
    assert (
        resp.json()["detail"]
        == "This password has appeared in a known data breach. Please choose a different password."
    )
    assert auth_service._sync_get_user_by_username(uname) is None


def test_register_allows_signup_when_breach_helper_raises(monkeypatch, caplog):
    """If the breach-check helper raises an exception, registration fails open and succeeds."""
    import logging
    from unittest.mock import AsyncMock
    from services import auth as auth_service

    monkeypatch.setattr(
        auth_service,
        "is_breached_password",
        AsyncMock(side_effect=RuntimeError("HIBP outage")),
    )
    uname = f"dr_failopen_{uuid.uuid4().hex[:8]}"

    with caplog.at_level(logging.WARNING, logger="medcheck_api"):
        resp = client.post(
            "/api/auth/register",
            json={"username": uname, "password": "SafeFailOpen1!"},
        )
    assert resp.status_code == 200
    assert resp.json()["username"] == uname
    assert any("failing open" in rec.getMessage() for rec in caplog.records)


def test_register_skips_breach_check_when_setting_disabled(monkeypatch):
    """Disabling HIBP_BREACH_CHECK skips the breach-check helper completely."""
    from unittest.mock import AsyncMock
    from config import settings
    from services import auth as auth_service

    monkeypatch.setattr(settings, "HIBP_BREACH_CHECK", False)
    mock_breach = AsyncMock(return_value=True)
    monkeypatch.setattr(auth_service, "is_breached_password", mock_breach)
    uname = f"dr_disabled_{uuid.uuid4().hex[:8]}"

    resp = client.post(
        "/api/auth/register",
        json={"username": uname, "password": "Password1"},
    )
    assert resp.status_code == 200
    assert mock_breach.await_count == 0
