import os
import sys
import time
import uuid
import logging
import anyio

# Ensure backend directory is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from config import settings
from services.logging_config import setup_logging, request_id_ctx
from services.rate_limit import limiter, rate_limit_key
from services.knowledge_base import CLINICAL_KB_VERSION
from services.supabase_cache import get_supabase_client
from routers import (
    auth_router,
    chat_router,
    check_router,
    client_error_router,
    india_router,
    medicines_router,
)

# 1. Initialize Structured Logging
setup_logging(settings.LOG_LEVEL)
logger = logging.getLogger("medcheck_api")

# 2. Rate Limiter initialized in services/rate_limit.py (imported above)

# 3. Create FastAPI Application
app = FastAPI(
    title="MEDCHECK Clinical Intelligence API",
    description="Production-styled architecture medicine safety API with deep individual pharmacology profiling, Stomach Guardian heuristic mucosal scoring, and pairwise interaction checking.",
    version="2.0.0"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# 4. Global Validation Error Handler (Sanitized Error Responses)
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        field = ".".join(str(loc) for loc in err.get("loc", []))
        msg = err.get("msg", "Invalid value")
        errors.append(f"{field}: {msg}")
    
    logger.warning(f"Request validation error on {request.url.path}: {errors}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Input validation failed. Please check the provided parameters.",
            "errors": errors
        }
    )

# 5. Security & Request-ID Middleware

MAX_REQUEST_BODY_BYTES = 1_048_576

# Deny access to device APIs this service has no use for.
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
    "magnetometer=(), microphone=(), payment=(), usb=()"
)


@app.middleware("http")
async def security_and_tracing_middleware(request: Request, call_next):
    # Maximum 1MB payload protection
    content_length = request.headers.get("Content-Length")
    if content_length:
        try:
            declared_length = int(content_length)
        except ValueError:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Malformed Content-Length header."}
            )
        if declared_length > MAX_REQUEST_BODY_BYTES:
            return JSONResponse(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                content={"detail": "Request payload exceeds maximum allowed size (1MB)."}
            )

    if request.method in ("POST", "PUT", "PATCH"):
        # Measure the actual streamed body too so chunked requests without Content-Length
        # (or mismatched headers) cannot bypass the 1MB cap.
        chunks = []
        total_bytes = 0
        async for chunk in request.stream():
            total_bytes += len(chunk)
            if total_bytes > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    content={"detail": "Request payload exceeds maximum allowed size (1MB)."}
                )
            chunks.append(chunk)
        # Starlette's BaseHTTPMiddleware caches _body on _CachedRequest so downstream
        # handlers can still read the full payload after the stream is consumed here.
        request._body = b"".join(chunks)

    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(req_id)
    start_time = time.time()

    try:
        response = await call_next(request)
    finally:
        request_id_ctx.reset(token)

    process_time = time.time() - start_time
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Process-Time"] = f"{process_time:.4f}"

    # Inject Security Headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = PERMISSIONS_POLICY
    response.headers["Content-Security-Policy"] = settings.content_security_policy
    # HSTS applies to every TLS-terminated deployment, not production alone.
    if settings.ENV in ("production", "staging"):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    return response

# 6. Strict CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)

# 7. Optional HTTP -> HTTPS redirect.
# Added last so it becomes the outermost middleware and short-circuits before any
# request body is read. Opt-in via FORCE_HTTPS because this service normally runs
# behind a TLS-terminating proxy, where an unconditional redirect would loop.
if settings.FORCE_HTTPS:
    app.add_middleware(HTTPSRedirectMiddleware)
    logger.info("FORCE_HTTPS enabled: plaintext HTTP requests will be redirected to HTTPS.")

# ==============================================================================
# ROUTERS
# ==============================================================================

app.include_router(auth_router)
app.include_router(client_error_router)
app.include_router(medicines_router)
app.include_router(india_router)
app.include_router(check_router)
app.include_router(chat_router)

# ==============================================================================
# CLINICAL INTELLIGENCE ENDPOINTS
# ==============================================================================

@app.get("/api/health")
@app.head("/api/health")
@app.get("/health")
@app.head("/health")
@limiter.limit("120/minute")
async def health_check(request: Request):
    """Health check endpoint reporting database connectivity and clinical KB version."""
    db_status = "ok"
    try:
        import sqlite3
        from contextlib import closing
        def _check_sqlite():
            with closing(sqlite3.connect(settings.SQLITE_DB_PATH, timeout=2.0)) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
        await anyio.to_thread.run_sync(_check_sqlite)
    except Exception as e:
        db_status = f"unhealthy: {e}"

    supabase_status = "offline_fallback"
    sb_client = get_supabase_client()
    if sb_client is not None:
        try:
            await anyio.to_thread.run_sync(
                lambda: sb_client.table("interaction_pairs").select("canonical_pair").limit(1).execute()
            )
            supabase_status = "connected"
        except Exception:
            supabase_status = "error_fallback"

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": "MEDCHECK Clinical Intelligence API",
        "version": "2.0.0",
        "clinical_kb_version": CLINICAL_KB_VERSION,
        "database": db_status,
        "supabase": supabase_status,
        "environment": settings.ENV
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app", 
        host=settings.HOST, 
        port=settings.PORT, 
        reload=(settings.ENV == "development")
    )
