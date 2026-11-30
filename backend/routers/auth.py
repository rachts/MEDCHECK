import logging
import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status

from config import settings
from models import (
    PasswordResetConfirm,
    PasswordResetRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
)
import services.auth as auth_service
from services.auth import (
    authenticate_user,
    clear_session_cookie,
    create_access_token,
    create_password_reset,
    create_user,
    is_breached_password,
    maybe_cleanup_stale_guests,
    reset_password_with_token,
    set_session_cookie,
)
from services.rate_limit import limiter

logger = logging.getLogger("medcheck_api")
router = APIRouter()

_ORIG_IS_BREACHED_PASSWORD = is_breached_password
_ORIG_MAYBE_CLEANUP_STALE_GUESTS = maybe_cleanup_stale_guests

BREACHED_PASSWORD_DETAIL = (
    "This password has appeared in a known data breach. Please choose a different password."
)


async def _reject_if_breached_password(password: str) -> None:
    """Reject passwords known to HIBP when enabled; fail open on helper errors."""
    if not settings.HIBP_BREACH_CHECK:
        return
    breach_fn = (
        is_breached_password
        if is_breached_password is not _ORIG_IS_BREACHED_PASSWORD
        else auth_service.is_breached_password
    )
    try:
        breached = await breach_fn(password)
    except Exception as exc:
        logger.warning(
            "HIBP breach check failed (%s); failing open.",
            type(exc).__name__,
        )
        return
    if breached:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=BREACHED_PASSWORD_DETAIL,
        )


@router.post("/api/auth/register", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def register(request: Request, response: Response, user_in: UserCreate):
    """Registers a new user account and returns a JWT access token."""
    await _reject_if_breached_password(user_in.password)
    user = await create_user(
        username=user_in.username,
        password=user_in.password,
        email=user_in.email,
        is_guest=False
    )
    token = create_access_token({"sub": user["username"], "uid": user["id"], "is_guest": False})
    # The token is also written to an httpOnly cookie so a browser client has no
    # reason to persist it in localStorage, where any injected script could read
    # it. The body still carries it verbatim for non-browser callers.
    set_session_cookie(response, token, settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user["id"],
        username=user["username"],
        is_guest=False
    )


@router.post("/api/auth/login", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def login(request: Request, response: Response, user_in: UserLogin):
    """Authenticates user credentials and returns a JWT access token."""
    user = await authenticate_user(user_in.username, user_in.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token({"sub": user["username"], "uid": user["id"], "is_guest": user["is_guest"]})
    set_session_cookie(response, token, settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user["id"],
        username=user["username"],
        is_guest=user["is_guest"]
    )


@router.post("/api/auth/guest", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def create_guest_session(request: Request, response: Response):
    """Generates an instant anonymous guest JWT session for clinical evaluation."""
    guest_name = f"guest_{uuid.uuid4().hex[:8]}"
    guest_pwd = uuid.uuid4().hex
    user = await create_user(username=guest_name, password=guest_pwd, is_guest=True)
    # Anonymous sessions are short-lived: an unattended guest token is a bearer
    # credential nobody can revoke, so it must not carry the 7-day account expiry.
    token = create_access_token(
        {"sub": user["username"], "uid": user["id"], "is_guest": True},
        expires_delta=timedelta(minutes=settings.GUEST_TOKEN_EXPIRE_MINUTES)
    )
    set_session_cookie(response, token, settings.GUEST_TOKEN_EXPIRE_MINUTES * 60)
    cleanup_fn = (
        maybe_cleanup_stale_guests
        if maybe_cleanup_stale_guests is not _ORIG_MAYBE_CLEANUP_STALE_GUESTS
        else auth_service.maybe_cleanup_stale_guests
    )
    try:
        await cleanup_fn()
    except Exception as exc:
        logger.warning("Stale guest cleanup failed (%s): %s", type(exc).__name__, exc)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user["id"],
        username=user["username"],
        is_guest=True
    )


@router.post("/api/auth/logout")
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def logout(request: Request, response: Response):
    """
    Clears the httpOnly session cookie.

    Deliberately unauthenticated: logging out must succeed even when the session
    has already expired or the cookie is corrupt, otherwise a client can be left
    holding a cookie it has no way to shed. There is nothing to authorise -- the
    only effect is deleting the caller's own cookie.
    """
    clear_session_cookie(response)
    return {"status": "logged_out"}


@router.post("/api/auth/forgot-password")
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def forgot_password(request: Request, payload: PasswordResetRequest):
    """Creates a single-use password reset token without disclosing whether the account exists."""
    token = await create_password_reset(payload.username)
    if token:
        reset_link = f"{settings.PASSWORD_RESET_LINK_BASE}?reset_token={token}"
        # MEDCHECK has no email service configured, so the link is delivered
        # through the server log for now; when an email service is configured,
        # send the link there and delete this log line, because a token in a
        # log is a credential in a log.
        logger.info(
            "Password reset link for user '%s': %s",
            payload.username.strip().lower(),
            reset_link,
        )
    return {
        "message": (
            "If an account with that username exists, a password reset link has been "
            f"created. The link is valid for {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes."
        )
    }


@router.post("/api/auth/reset-password")
@limiter.limit(settings.RATE_LIMIT_AUTH)
async def reset_password(request: Request, payload: PasswordResetConfirm):
    """Validates a password reset token and updates the account password once."""
    await _reject_if_breached_password(payload.new_password)
    updated = await reset_password_with_token(payload.token, payload.new_password)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This reset link is invalid or has expired. Please request a new one.",
        )
    return {
        "status": "password_updated",
        "message": "Your password has been updated. Please sign in with your new password.",
    }
