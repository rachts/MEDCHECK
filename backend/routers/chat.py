import logging
from typing import Any, Dict, List, Optional

import anyio
from fastapi import APIRouter, Depends, Request

from config import settings
from models import ChatRequest, ChatResponse, DrugLabelResult
from services.auth import get_current_user
from services.drug_lookup import fetch_and_cache_single_drug, to_india_ban_info
import services.groq_client as groq_client
from services.groq_client import call_groq_api
from services.india_banned import build_ban_overview_answer, lookup_ban
from services.india_catalogue import match_product_for_chat
from services.knowledge_base import (
    CURATED_MEDICINE_PROFILES,
    get_or_build_medicine_profile,
)
from services.medicine_chat import (
    AI_FALLBACK_DISCLAIMER,
    CATALOGUE_DISCLAIMER,
    build_catalogue_answer,
    build_chat_prompts,
    build_fallback_chat_prompts,
    compose_medicine_context,
    format_canonical_medicine_name,
    format_fdc_display_name,
    get_known_interactions_for_medicine,
    resolve_ban_ingredients,
    resolve_medicine_for_chat,
)
from services.rate_limit import limiter

logger = logging.getLogger("medcheck_api")
router = APIRouter()

_ORIG_CALL_GROQ_API = call_groq_api


def _format_queried_medicine_display(raw_name: str) -> str:
    cleaned = (raw_name or "").strip()
    if "+" in cleaned:
        return " + ".join(
            format_canonical_medicine_name(part.strip())
            for part in cleaned.split("+")
            if part.strip()
        )
    return format_canonical_medicine_name(cleaned) or cleaned


async def _call_groq_safely(user_prompt: str, system_prompt: str, label: str) -> Optional[str]:
    groq_fn = call_groq_api if call_groq_api is not _ORIG_CALL_GROQ_API else groq_client.call_groq_api
    try:
        ai_answer = await groq_fn(user_prompt, system_prompt=system_prompt)
    except Exception as exc:
        logger.warning(f"Groq assistant call raised unexpectedly for '{label}': {exc}")
        return None
    return ai_answer.strip() if isinstance(ai_answer, str) and ai_answer.strip() else None


async def _build_fallback_or_not_found(
    req: ChatRequest,
    not_found_medicine: str,
    not_found_message: str,
    user_id: str,
    known_generic: Optional[str] = None,
) -> ChatResponse:
    system_prompt, user_prompt = build_fallback_chat_prompts(
        typed_medicine=req.medicine,
        question=req.question,
        known_generic=known_generic,
    )
    cleaned_answer = await _call_groq_safely(user_prompt, system_prompt, req.medicine)
    if cleaned_answer is not None:
        logger.info(
            f"User {user_id} chat AI fallback for '{req.medicine}' "
            f"(follow_up={bool(req.question)})"
        )
        return ChatResponse(
            found=False,
            medicine=req.medicine,
            profile=None,
            answer=cleaned_answer,
            ai_available=True,
            ai_fallback=True,
            disclaimer=AI_FALLBACK_DISCLAIMER,
            message=None,
        )

    return ChatResponse(
        found=False,
        medicine=not_found_medicine,
        profile=None,
        answer=None,
        ai_available=False,
        ai_fallback=False,
        disclaimer=None,
        message=not_found_message,
    )


async def _build_unresolved_chat_response(
    req: ChatRequest,
    user_id: str,
    ban_ingredients: List[str],
    ban_display_name: str,
    not_found_medicine: str,
    not_found_message: str,
    known_generic: Optional[str] = None,
    allow_ban_overview: bool = False,
) -> ChatResponse:
    """
    Handles /api/chat when clinical profile resolution failed:
    checks CDSCO ban status, Indian medicines catalogue match, ban overview
    (when applicable), and finally AI fallback or honest not-found response.
    """
    india_ban = to_india_ban_info(lookup_ban(ban_ingredients))

    if allow_ban_overview and not india_ban:
        q_low = req.medicine.lower()
        if "banned" in q_low or "ban list" in q_low:
            return ChatResponse(
                found=False,
                medicine=req.medicine,
                profile=None,
                answer=build_ban_overview_answer(),
                ai_available=False,
                ai_fallback=False,
                disclaimer=None,
                message=None,
                india_ban=None,
                india_ban_overview=True,
            )

    product = await anyio.to_thread.run_sync(match_product_for_chat, req.medicine)
    if product is not None:
        product_ban = to_india_ban_info(lookup_ban(resolve_ban_ingredients(product.name)))
        effective_ban = product_ban or india_ban
        return ChatResponse(
            found=False,
            medicine=req.medicine,
            profile=None,
            answer=build_catalogue_answer(product, req.question),
            ai_available=False,
            ai_fallback=False,
            disclaimer=CATALOGUE_DISCLAIMER,
            message=None,
            india_ban=effective_ban,
            india_ban_overview=False,
            catalogue_match=True,
            catalogue=product,
        )

    if india_ban:
        return ChatResponse(
            found=False,
            medicine=ban_display_name,
            profile=None,
            answer=india_ban.message,
            ai_available=False,
            ai_fallback=False,
            disclaimer=None,
            message=None,
            india_ban=india_ban,
            india_ban_overview=False,
        )

    return await _build_fallback_or_not_found(
        req=req,
        not_found_medicine=not_found_medicine,
        not_found_message=not_found_message,
        user_id=user_id,
        known_generic=known_generic,
    )


@router.post("/api/chat", response_model=ChatResponse)
@limiter.limit(settings.RATE_LIMIT_CHECK)
async def chat_about_medicine(
    request: Request,
    req: ChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Medicine chatbot endpoint grounded strictly in MEDCHECK's curated clinical profiles,
    OpenFDA labels, interaction rules, and India's CDSCO banned medicines list,
    summarized in plain language via Groq, with Indian medicines catalogue reference
    and an explicit AI fallback overview when the medicine is absent from the database.
    """
    user_id = current_user.get("id", "anonymous")
    resolved = resolve_medicine_for_chat(req.medicine)
    if not resolved:
        return await _build_unresolved_chat_response(
            req=req,
            user_id=user_id,
            ban_ingredients=resolve_ban_ingredients(req.medicine),
            ban_display_name=_format_queried_medicine_display(req.medicine),
            not_found_medicine=req.medicine,
            not_found_message=(
                f"'{req.medicine}' was not found in the MEDCHECK database. "
                "Please check the spelling or try entering the generic active ingredient name."
            ),
            allow_ban_overview=True,
        )

    canonical_key, profile_query = resolved
    canonical_display = format_canonical_medicine_name(canonical_key)

    label_info: Optional[DrugLabelResult] = None
    if canonical_key in CURATED_MEDICINE_PROFILES:
        profile = get_or_build_medicine_profile(profile_query)
    else:
        label_info = await fetch_and_cache_single_drug(canonical_key)
        profile = get_or_build_medicine_profile(
            profile_query,
            label=label_info.model_dump() if label_info.found else None,
        )

    if profile.is_fdc and profile.fdc_ingredients:
        canonical_display = format_fdc_display_name(profile.fdc_ingredients) or canonical_display

    if profile.data_source == "unknown_fallback":
        return await _build_unresolved_chat_response(
            req=req,
            user_id=user_id,
            ban_ingredients=resolve_ban_ingredients(req.medicine, canonical_key=canonical_key),
            ban_display_name=canonical_display or _format_queried_medicine_display(req.medicine),
            not_found_medicine=canonical_display or req.medicine,
            not_found_message=(
                f"No detailed prescribing label data is currently available for '{req.medicine}'. "
                "Please check the spelling or try entering the generic active ingredient name."
            ),
            known_generic=canonical_display,
            allow_ban_overview=False,
        )

    ban_ingredients = resolve_ban_ingredients(
        req.medicine,
        canonical_key=canonical_key,
        profile=profile,
    )
    india_ban = to_india_ban_info(lookup_ban(ban_ingredients))
    if india_ban:
        profile.india_ban = india_ban

    known_interactions, boxed_from_rules = get_known_interactions_for_medicine(
        canonical_key,
        fdc_ingredients=profile.fdc_ingredients,
    )

    label_boxed = (
        "\n\n".join(label_info.boxed_warnings)
        if label_info and label_info.boxed_warnings
        else None
    )
    boxed_warning = label_boxed or boxed_from_rules

    label_interaction_notes = (
        [str(item) for item in label_info.drug_interactions if str(item).strip()][:6]
        if label_info and label_info.drug_interactions
        else []
    )

    ingredient_profiles = (
        [get_or_build_medicine_profile(ing) for ing in profile.fdc_ingredients]
        if profile.is_fdc
        else None
    )

    context = compose_medicine_context(
        canonical_display=canonical_display,
        profile=profile,
        known_interactions=known_interactions,
        boxed_warning=boxed_warning,
        label_interaction_notes=label_interaction_notes,
        typed_medicine=req.medicine,
        india_ban=india_ban,
        ingredient_profiles=ingredient_profiles,
    )
    system_prompt, user_prompt = build_chat_prompts(
        context=context,
        canonical_display=canonical_display,
        question=req.question,
        typed_medicine=req.medicine,
        india_ban=india_ban,
    )

    cleaned_answer = await _call_groq_safely(user_prompt, system_prompt, canonical_key)
    if india_ban:
        final_answer = (
            f"{india_ban.message}\n\n{cleaned_answer}"
            if cleaned_answer is not None
            else india_ban.message
        )
        ai_available = cleaned_answer is not None
    else:
        final_answer = cleaned_answer
        ai_available = cleaned_answer is not None

    logger.info(
        f"User {user_id} chat lookup for '{canonical_key}' "
        f"(follow_up={bool(req.question)}, ai_available={ai_available}, india_ban={bool(india_ban)})"
    )

    return ChatResponse(
        found=True,
        medicine=canonical_display,
        profile=profile,
        answer=final_answer,
        ai_available=ai_available,
        ai_fallback=False,
        disclaimer=None,
        message=None,
        boxed_warning=boxed_warning,
        known_interactions=known_interactions,
        label_interaction_notes=label_interaction_notes,
        india_ban=india_ban,
        india_ban_overview=False,
    )
