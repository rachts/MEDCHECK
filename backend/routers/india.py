from typing import Any, Dict

import anyio
from fastapi import APIRouter, Depends, Query, Request

from config import settings
from models import (
    CatalogueSearchResponse,
    IndiaBannedSearchItem,
    IndiaBannedSearchResponse,
)
from services.auth import get_current_user
from services.india_banned import search_banned_with_total
from services.india_catalogue import search_catalogue
from services.rate_limit import limiter

router = APIRouter()


@router.get("/api/india/banned", response_model=IndiaBannedSearchResponse)
@limiter.limit(settings.RATE_LIMIT_SEARCH)
async def search_india_banned(
    request: Request,
    query: str = Query("", description="Search term for India banned medicine name or ingredient"),
    limit: int = Query(20, ge=1, le=200, description="Maximum number of entries to return"),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Searches India's official CDSCO banned and halted medicines dataset.
    Empty query returns the first `limit` Prohibited entries.
    """
    total, results = search_banned_with_total(query=query, limit=limit)
    return IndiaBannedSearchResponse(
        total=total,
        results=[IndiaBannedSearchItem(**item) for item in results],
    )


@router.get("/api/india/catalogue/search", response_model=CatalogueSearchResponse)
@limiter.limit(settings.RATE_LIMIT_SEARCH)
async def search_india_catalogue(
    request: Request,
    query: str = Query("", description="Search term for Indian medicines catalogue"),
    limit: int = Query(10, ge=1, le=200, description="Maximum number of entries to return"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Searches the Indian medicines brand reference catalogue.
    """
    results = await anyio.to_thread.run_sync(search_catalogue, query, limit)
    return CatalogueSearchResponse(
        total=len(results),
        results=results,
    )
