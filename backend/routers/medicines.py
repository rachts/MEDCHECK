from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from config import settings
from models import MedicineProfileResponse, MedicineSearchResult
from services.auth import get_current_user
from services.drug_lookup import fetch_and_cache_single_drug, to_india_ban_info
from services.india_banned import lookup_ban
from services.knowledge_base import get_or_build_medicine_profile, normalize_drug_query
from services.medicine_chat import resolve_ban_ingredients
from services.rate_limit import limiter
from services.search_engine import search_medicine_database

router = APIRouter()


def _fallback_ban_ingredients(raw_name: str) -> List[str]:
    """
    Normalizes the requested medicine name directly for CDSCO ban matching when
    profile-based resolution yields no ingredients or no match.
    """
    normalized_name = normalize_drug_query(raw_name)
    if not normalized_name:
        return []
    if "+" in normalized_name:
        parts = [normalize_drug_query(part) for part in normalized_name.split("+")]
        return [part for part in parts if part]
    if "/" in normalized_name:
        parts = [normalize_drug_query(part) for part in normalized_name.split("/")]
        return [part for part in parts if part]
    return [normalized_name]


@router.get("/api/medicine/{name:path}/profile", response_model=MedicineProfileResponse)
@limiter.limit(settings.RATE_LIMIT_PROFILE)
async def get_medicine_profile(
    name: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Returns rich individual medicine profile: side effects by frequency,
    food interactions, stomach health score, and clinical guidance.
    """
    if not name or not name.strip():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medicine name is required.",
        )
    label_info = await fetch_and_cache_single_drug(name)
    profile = get_or_build_medicine_profile(
        name,
        label=label_info.model_dump() if label_info.found else None
    )
    ban_ingredients = resolve_ban_ingredients(
        name,
        canonical_key=profile.generic_name,
        profile=profile,
    )
    ban_info = to_india_ban_info(lookup_ban(ban_ingredients))
    if not ban_info and not (profile.is_fdc and profile.fdc_ingredients):
        fallback_ingredients = _fallback_ban_ingredients(name)
        if fallback_ingredients:
            ban_info = to_india_ban_info(lookup_ban(fallback_ingredients))
    if ban_info:
        profile.india_ban = ban_info
    return profile


@router.get("/api/medicines/search", response_model=List[MedicineSearchResult])
@limiter.limit(settings.RATE_LIMIT_SEARCH)
async def search_medicines(
    request: Request,
    q: str = Query("", description="Search term for medicine name or brand"),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Autocomplete search returning rich preview cards with stomach risk and top side effects.
    """
    results = search_medicine_database(q)
    return results
