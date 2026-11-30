import logging
from typing import Optional

from models import DrugLabelResult, IndiaBanInfo
from services.clinical_rules import resolve_canonical_name
from services.india_banned import BanMatch
from services.interaction_analyzer import parse_drug_label_from_dict
from services.openfda import fetch_drug_label
from services.supabase_cache import get_cached_drug_detail, save_drug_detail_to_cache

logger = logging.getLogger("medcheck_api")


async def fetch_and_cache_single_drug(drug_name: str) -> DrugLabelResult:
    canonical_name = resolve_canonical_name(drug_name)
    cleaned_name = canonical_name if canonical_name else drug_name.strip().lower()

    # 1. Check local/Supabase cache
    cached_detail = await get_cached_drug_detail(cleaned_name)
    if cached_detail:
        return DrugLabelResult(
            generic_name=cached_detail.get("generic_name", cleaned_name),
            brand_names=cached_detail.get("brand_names", []),
            raw_text_summary=cached_detail.get("raw_text_summary", "") or "",
            product_types=cached_detail.get("product_types", []),
            is_rx=cached_detail.get("is_rx"),
            pharm_class_cs=cached_detail.get("pharm_class_cs"),
            dosage_forms=cached_detail.get("dosage_forms", []),
            boxed_warnings=cached_detail.get("boxed_warnings", []),
            warnings=cached_detail.get("warnings", []),
            contraindications=cached_detail.get("contraindications", []),
            precautions=cached_detail.get("precautions", []),
            adverse_reactions=cached_detail.get("adverse_reactions", []),
            drug_interactions=cached_detail.get("drug_interactions", []),
            food_warnings=cached_detail.get("food_warnings", []),
            side_effects=cached_detail.get("side_effects", []),
            found=True,
            source="cache"
        )

    # 2. Fetch live OpenFDA label.
    try:
        extracted_label = await fetch_drug_label(cleaned_name)
        if extracted_label:
            parsed = parse_drug_label_from_dict(extracted_label)
            await save_drug_detail_to_cache(
                generic_name=parsed.get("generic_name", cleaned_name),
                brand_names=parsed.get("brand_names", []),
                side_effects=parsed.get("side_effects", []),
                food_warnings=parsed.get("food_warnings", []),
                drug_interactions=parsed.get("drug_interactions", []),
                severity=parsed.get("severity", "moderate"),
                raw_text=extracted_label.get("raw_text_summary"),
                product_types=extracted_label.get("product_types", []),
                is_rx=extracted_label.get("is_rx"),
                pharm_class_cs=extracted_label.get("pharm_class_cs"),
                dosage_forms=extracted_label.get("dosage_forms", [])
            )
            return DrugLabelResult(
                generic_name=extracted_label.get("generic_name", cleaned_name),
                brand_names=extracted_label.get("brand_names", []),
                substance_names=extracted_label.get("substance_names", []),
                raw_text_summary=extracted_label.get("raw_text_summary", ""),
                product_types=extracted_label.get("product_types", []),
                is_rx=extracted_label.get("is_rx"),
                pharm_class_cs=extracted_label.get("pharm_class_cs"),
                dosage_forms=extracted_label.get("dosage_forms", []),
                boxed_warnings=extracted_label.get("boxed_warnings", []),
                warnings=extracted_label.get("warnings", []),
                contraindications=extracted_label.get("contraindications", []),
                precautions=extracted_label.get("precautions", []),
                adverse_reactions=extracted_label.get("adverse_reactions", []),
                drug_interactions=extracted_label.get("drug_interactions", []),
                food_warnings=extracted_label.get("food_warnings", []),
                side_effects=extracted_label.get("side_effects", []),
                found=True,
                source="openfda"
            )
    except Exception as e:
        logger.warning(f"Error fetching OpenFDA label for '{drug_name}': {e}")

    return DrugLabelResult(
        generic_name=cleaned_name,
        brand_names=[],
        substance_names=[],
        raw_text_summary="",
        found=False,
        source="fallback"
    )


def to_india_ban_info(match: Optional[BanMatch]) -> Optional[IndiaBanInfo]:
    if not match:
        return None
    return IndiaBanInfo(
        matched=True,
        heading=match.heading,
        message=match.message,
        entry_name=match.entry_name,
        status=match.status,
        notification=match.notification,
        date=match.date,
        source=match.source,
        qualified=match.qualified,
    )
