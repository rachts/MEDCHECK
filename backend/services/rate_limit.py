from typing import Optional

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from config import settings
from services.auth import SESSION_COOKIE_NAME, extract_token_identity


def rate_limit_key(request: Request) -> str:
    """
    Computes a distinct rate limit key per client.
    - For authenticated requests (Bearer token or session cookie): extracts the unique
      subject / user identifier ('sub' or 'uid'), or a SHA-256 hash of the token.
    - For guest / unauthenticated requests: falls back to client IP address.
    """
    token: Optional[str] = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif SESSION_COOKIE_NAME in request.cookies:
        token = request.cookies.get(SESSION_COOKIE_NAME)

    if token:
        user_key = extract_token_identity(token)
        if user_key:
            return f"usr_{user_key}"

    ip = get_remote_address(request) or "127.0.0.1"
    return f"ip_{ip}"


limiter_kwargs = {"key_func": rate_limit_key}
if settings.REDIS_URL:
    limiter_kwargs["storage_uri"] = settings.REDIS_URL

limiter = Limiter(**limiter_kwargs)
