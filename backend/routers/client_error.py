import logging

from fastapi import APIRouter, Request

from models import ClientErrorReport
from services.rate_limit import limiter

logger = logging.getLogger("medcheck_api")
router = APIRouter()


@router.post("/api/client-error")
@limiter.limit("20/minute")
async def log_client_error(request: Request, payload: ClientErrorReport):
    """
    Logs client-side React UI exceptions for diagnostic monitoring.

    The payload is validated and length-bounded by ClientErrorReport, which also
    strips control characters so a hostile client cannot forge log lines.

    Writes the validated error/stack fields via the app logger to the plain-text
    structured log stream (stdout, viewed in Render's log viewer). No HTML surface
    renders these fields anywhere in the product, so the control-character stripping
    in ClientErrorReport is sufficient today.
    If these fields are ever rendered in an HTML log viewer, they must be HTML-escaped at that sink.
    """
    logger.error(
        "Client UI Error reported: %s | Stack: %s",
        payload.error,
        payload.stack
    )
    return {"status": "logged"}
