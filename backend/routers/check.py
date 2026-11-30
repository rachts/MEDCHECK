import asyncio
import itertools
import logging
import time
from typing import Any, Dict, List, Optional, Set

from fastapi import APIRouter, Depends, Request
from slowapi.util import get_remote_address

from config import settings
from models import (
    CheckRequest,
    CheckResponse,
    DrugLabelResult,
    IndiaBanAlert,
    InteractionItem,
    MedicineProfileResponse,
    RuleConfidence,
    Severity,
)
from services.audit_logger import log_clinical_check
from services.auth import get_current_user
from services.clinical_rules import RULE_TABLE_LAST_REVIEWED, resolve_canonical_name
from services.drug_lookup import fetch_and_cache_single_drug, to_india_ban_info
from services.gi_engine import (
    calculate_composite_gi_score,
    detect_side_effect_amplifications,
)
from services.india_banned import lookup_ban
from services.interaction_analyzer import analyze_drug_pair
from services.knowledge_base import get_fdc_info, get_or_build_medicine_profile
from services.medicine_chat import resolve_ban_ingredients
from services.rate_limit import limiter
from services.supabase_cache import get_cached_interaction, save_interaction_to_cache
from services.timeline_engine import generate_food_conflicts_and_timeline

logger = logging.getLogger("medcheck_api")
router = APIRouter()


async def _execute_check_pipeline(
    request: Request,
    req: CheckRequest,
    current_user: Dict[str, Any]
) -> CheckResponse:
    start_time = time.time()
    medicines = req.medicines
    user_id = current_user.get("id", "anonymous")
    logger.info(f"User {user_id} analyzing basket ({len(medicines)} medicines): {medicines}")

    # Build ingredient mappings and sets for each medicine in basket
    # {resolve_canonical_name(name)} ∪ canonicalized get_fdc_info(name) ingredients
    med_ingredient_sets: Dict[str, Set[str]] = {}
    med_ingredients: Dict[str, List[str]] = {}
    all_ingredient_queries: Set[str] = set()

    for med in medicines:
        canon = resolve_canonical_name(med)
        fdc = get_fdc_info(med)
        ings_set = {canon}
        if fdc and fdc.get("ingredients"):
            fdc_ings = [resolve_canonical_name(i) for i in fdc["ingredients"]]
            ings_set.update(fdc_ings)
            med_ingredients[med] = fdc_ings
        elif "+" in med:
            typed_parts = [resolve_canonical_name(p) for p in med.split("+") if p.strip()]
            ings_set = set(typed_parts) if typed_parts else {canon}
            med_ingredients[med] = typed_parts or [canon]
        else:
            med_ingredients[med] = [canon]
        med_ingredient_sets[med] = ings_set
        all_ingredient_queries.update(ings_set)
        all_ingredient_queries.add(med.strip().lower())

    # 1. Concurrently fetch/cache labels for all medicines and constituents in parallel
    label_results: List[DrugLabelResult] = await asyncio.gather(
        *[fetch_and_cache_single_drug(q) for q in all_ingredient_queries]
    )
    drug_labels_map: Dict[str, DrugLabelResult] = {
        q: label for q, label in zip(all_ingredient_queries, label_results)
    }

    # 2. Build full profiles for all medicines in basket
    profiles: Dict[str, MedicineProfileResponse] = {}
    unverified_drugs: List[str] = []

    for med in medicines:
        lbl = drug_labels_map.get(med.strip().lower()) or drug_labels_map.get(resolve_canonical_name(med))
        profiles[med] = get_or_build_medicine_profile(
            med,
            label=lbl.model_dump() if (lbl and lbl.found) else None
        )

        # Coverage: a medicine counts as verified only if ALL its ingredients are verified
        all_ings_verified = True
        for ing in med_ingredient_sets[med]:
            ing_prof = get_or_build_medicine_profile(ing)
            ing_lbl = drug_labels_map.get(ing)
            is_verified = (ing_prof and ing_prof.data_source != "unknown_fallback") or (ing_lbl and ing_lbl.found)
            if not is_verified:
                all_ings_verified = False
                break

        if not all_ings_verified or profiles[med].data_source == "unknown_fallback":
            unverified_drugs.append(med.capitalize())

    # 3. Parallelized Pairwise Evaluation bounded by Semaphore
    pairs = list(itertools.combinations(medicines, 2))
    detected_interactions: List[InteractionItem] = []
    semaphore = asyncio.Semaphore(5)

    severity_score_map = {
        Severity.HIGH: 3,
        Severity.MODERATE: 2,
        Severity.LOW: 1,
        Severity.NONE: 0
    }

    async def evaluate_pair(drug_a: str, drug_b: str) -> Optional[InteractionItem]:
        async with semaphore:
            # Check therapeutic duplication first: if ingredient sets intersect, emit duplication finding and skip pair analysis
            shared_ingredients = med_ingredient_sets.get(drug_a, set()) & med_ingredient_sets.get(drug_b, set())
            if shared_ingredients:
                shared_names = ", ".join(sorted(s.capitalize() for s in shared_ingredients))
                dup_item = InteractionItem(
                    drug_a=drug_a,
                    drug_b=drug_b,
                    severity=Severity.HIGH,
                    explanation=f"Therapeutic duplication: same active ingredient. Concurrent use of {drug_a} and {drug_b} leads to duplicate dosing of {shared_names}. Increases risk of cumulative toxicity and adverse events.",
                    mechanism=f"Both medications contain or deliver the same active compound ({shared_names}), resulting in additive pharmacological exposure without increased therapeutic efficacy.",
                    clinical_impact=f"Substantially increases the hazard of concentration-dependent adverse effects, organ toxicity, and accidental overdose of {shared_names}.",
                    action_guidance=f"Avoid concurrent use of {drug_a} and {drug_b}. Use only one product containing {shared_names} unless explicitly directed by a physician.",
                    evidence_source="Deterministic canonical-name match",
                    confidence=RuleConfidence.ESTABLISHED,
                    last_reviewed=RULE_TABLE_LAST_REVIEWED
                )
                return dup_item

            # Non-duplicate pairs: check cache first for product pair
            cached_interaction = await get_cached_interaction(drug_a, drug_b)
            if cached_interaction:
                if cached_interaction.severity.value != "none":
                    return cached_interaction
                return None

            ings_a = med_ingredients.get(drug_a, [resolve_canonical_name(drug_a)])
            ings_b = med_ingredients.get(drug_b, [resolve_canonical_name(drug_b)])
            is_either_fdc = len(ings_a) > 1 or len(ings_b) > 1

            if is_either_fdc:
                highest_finding: Optional[InteractionItem] = None
                highest_score = -1

                for ia in ings_a:
                    for ib in ings_b:
                        lbl_ia = drug_labels_map.get(ia)
                        lbl_ib = drug_labels_map.get(ib)
                        finding = await analyze_drug_pair(
                            drug_a=ia,
                            drug_b=ib,
                            label_a=lbl_ia.model_dump() if lbl_ia else None,
                            label_b=lbl_ib.model_dump() if lbl_ib else None
                        )
                        if finding:
                            score = severity_score_map.get(finding.severity, 0)
                            if score > highest_score:
                                highest_score = score
                                highest_finding = finding

                if highest_finding and highest_finding.severity != Severity.NONE and highest_finding.severity.value != "none":
                    combined_interaction = InteractionItem(
                        drug_a=drug_a,
                        drug_b=drug_b,
                        severity=highest_finding.severity,
                        explanation=highest_finding.explanation,
                        mechanism=highest_finding.mechanism,
                        clinical_impact=highest_finding.clinical_impact,
                        stomach_impact=highest_finding.stomach_impact,
                        food_consideration=highest_finding.food_consideration,
                        action_guidance=highest_finding.action_guidance,
                        evidence_source=highest_finding.evidence_source,
                        confidence=highest_finding.confidence,
                        last_reviewed=highest_finding.last_reviewed
                    )
                    await save_interaction_to_cache(
                        drug_a=drug_a,
                        drug_b=drug_b,
                        severity=combined_interaction.severity.value,
                        explanation=combined_interaction.explanation,
                        mechanism=combined_interaction.mechanism,
                        clinical_impact=combined_interaction.clinical_impact,
                        stomach_impact=combined_interaction.stomach_impact,
                        food_consideration=combined_interaction.food_consideration,
                        action_guidance=combined_interaction.action_guidance,
                        evidence_source=combined_interaction.evidence_source,
                        confidence=combined_interaction.confidence.value if combined_interaction.confidence else "established",
                        last_reviewed=combined_interaction.last_reviewed
                    )
                    return combined_interaction
                else:
                    await save_interaction_to_cache(
                        drug_a=drug_a,
                        drug_b=drug_b,
                        severity="none",
                        explanation="No clinically significant interaction detected across combination ingredients in verified database."
                    )
                    return None
            else:
                label_a = drug_labels_map.get(drug_a.strip().lower()) or drug_labels_map.get(resolve_canonical_name(drug_a))
                label_b = drug_labels_map.get(drug_b.strip().lower()) or drug_labels_map.get(resolve_canonical_name(drug_b))

                interaction = await analyze_drug_pair(
                    drug_a=drug_a,
                    drug_b=drug_b,
                    label_a=label_a.model_dump() if label_a else None,
                    label_b=label_b.model_dump() if label_b else None
                )

                has_label_data = (label_a and label_a.found) or (label_b and label_b.found)

                if interaction:
                    await save_interaction_to_cache(
                        drug_a=drug_a,
                        drug_b=drug_b,
                        severity=interaction.severity.value,
                        explanation=interaction.explanation,
                        mechanism=interaction.mechanism,
                        clinical_impact=interaction.clinical_impact,
                        stomach_impact=interaction.stomach_impact,
                        food_consideration=interaction.food_consideration,
                        action_guidance=interaction.action_guidance,
                        evidence_source=interaction.evidence_source,
                        confidence=interaction.confidence.value if interaction.confidence else "established",
                        last_reviewed=interaction.last_reviewed
                    )
                    if interaction.severity == Severity.NONE or interaction.severity.value == "none":
                        return None
                    return interaction
                elif has_label_data:
                    await save_interaction_to_cache(
                        drug_a=drug_a,
                        drug_b=drug_b,
                        severity="none",
                        explanation="No clinically significant interaction detected in verified database."
                    )
                    return None
                return None

    if pairs:
        pair_results = await asyncio.gather(*[evaluate_pair(a, b) for a, b in pairs])
        detected_interactions = [item for item in pair_results if item is not None]

    # 4. Calculate Stomach Guardian Composite GI Score
    gi_score, gi_tier, gi_contributors, gi_recs = calculate_composite_gi_score(medicines, profiles)

    # 5. Detect Side Effect Amplifications
    amplified_side_effects = detect_side_effect_amplifications(medicines, profiles)

    # 6. Generate Food Conflicts & 24-Hour Timeline anchored to the patient's wake time
    timeline_kwargs = {}
    if req.patient_wake_time:
        timeline_kwargs["patient_wake_time"] = req.patient_wake_time
    food_conflicts, timeline = generate_food_conflicts_and_timeline(
        medicines, profiles, **timeline_kwargs
    )

    # Calculate analysis coverage across the basket
    unverified_drugs = [
        med.capitalize() for med in medicines
        if profiles.get(med) is None or profiles[med].data_source == "unknown_fallback"
    ]
    verified_count = len(medicines) - len(unverified_drugs)
    total_count = len(medicines)

    if total_count == 0:
        analysis_coverage = "none"
    elif verified_count == total_count:
        analysis_coverage = "full"
    elif verified_count > 0:
        analysis_coverage = "partial"
    else:
        analysis_coverage = "none"

    limited_data_warnings = []
    if unverified_drugs:
        limited_data_warnings.append(
            f"Limited or unverified clinical data for: {', '.join(unverified_drugs)}. Analysis is incomplete."
        )

    # Safe boolean strictly gated: can ONLY be True if analysis_coverage == 'full' AND zero interactions found
    if analysis_coverage != "full":
        is_safe = False
        summary_text = (
            f"Analysis is incomplete. Unverified medicines detected ({', '.join(unverified_drugs)}); "
            "cannot guarantee safety."
        )
    else:
        is_safe = len(detected_interactions) == 0
        if is_safe:
            if len(medicines) == 1:
                summary_text = f"Profile analyzed for {medicines[0].capitalize()}. Add a second medicine to check pairwise interactions."
            else:
                summary_text = "No known interactions detected between the selected medicines in verified clinical databases."
        else:
            summary_text = f"Identified {len(detected_interactions)} potential interaction{'s' if len(detected_interactions) > 1 else ''} across {len(pairs)} analyzed pairs."

    # Check each basket medicine independently against CDSCO India banned list.
    india_ban_alerts: List[IndiaBanAlert] = []
    for med in medicines:
        med_ban_ings = resolve_ban_ingredients(
            med,
            canonical_key=profiles[med].generic_name if med in profiles else resolve_canonical_name(med),
            profile=profiles.get(med),
        )
        ban_info = to_india_ban_info(lookup_ban(med_ban_ings))
        if ban_info:
            india_ban_alerts.append(IndiaBanAlert(medicine=med, info=ban_info))
            if med in profiles:
                profiles[med].india_ban = ban_info

    # 7. Audit Logging (Non-blocking but resilient)
    latency_ms = (time.time() - start_time) * 1000.0
    client_ip = get_remote_address(request)
    try:
        await log_clinical_check(
            user_id=user_id,
            medicines=medicines,
            interaction_count=len(detected_interactions),
            gi_score=gi_score,
            ip_address=client_ip,
            response_time_ms=latency_ms
        )
    except Exception as e:
        logger.warning(f"Audit log recording error: {e}")

    return CheckResponse(
        medicines=medicines,
        interactions=detected_interactions,
        safe=is_safe,
        summary=summary_text,
        analyzed_pairs_count=len(pairs),
        composite_gi_score=gi_score,
        composite_gi_tier=gi_tier,
        composite_gi_contributors=gi_contributors,
        composite_gi_recommendations=gi_recs,
        food_conflicts=food_conflicts,
        daily_food_timeline=timeline,
        aggregated_side_effects=amplified_side_effects,
        profiles=profiles,
        limited_data_warnings=limited_data_warnings,
        analysis_coverage=analysis_coverage,
        verified_medicines_count=verified_count,
        total_medicines_count=total_count,
        india_ban_alerts=india_ban_alerts,
    )


@router.post("/api/check", response_model=CheckResponse)
@limiter.shared_limit(settings.RATE_LIMIT_CHECK, scope="basket_check")
async def check_medicines_basket(
    request: Request,
    req: CheckRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Full clinical intelligence pipeline for a basket of medicines:
    - Parallelized pairwise drug-drug interactions with concurrency throttling
    - Composite Stomach Guardian GI Risk Score & Compounded Anticoagulant+NSAID Risk
    - Side Effect Amplification Detection (Bleeding, Sedation, Hypotension, Hyperkalemia, Hepatic)
    - Food Conflict & Dynamic 24-Hour Patient Schedule
    - Complete Individual Drug Intelligence Profiles
    """
    return await _execute_check_pipeline(request, req, current_user)


@router.post("/api/basket/analyze", response_model=CheckResponse, include_in_schema=False)
@limiter.shared_limit(settings.RATE_LIMIT_CHECK, scope="basket_check")
async def analyze_basket_alias(
    request: Request,
    req: CheckRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Compatibility alias for /api/check sharing the exact same rate limit bucket."""
    return await _execute_check_pipeline(request, req, current_user)
