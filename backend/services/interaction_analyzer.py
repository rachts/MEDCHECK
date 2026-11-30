import json
import logging
import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Pattern
from models import InteractionItem, Severity, RuleConfidence, ParsedDrugInfo
from services.clinical_rules import match_known_clinical_rule, expand_aliases, resolve_canonical_name

logger = logging.getLogger("interaction_analyzer")

# Shortest alias worth matching. Single characters are too ambiguous even with
# word boundaries; two characters ("t4") are legitimate drug abbreviations.
MIN_ALIAS_LENGTH = 2

# Bounds on the drug-interaction sentences carried out of an FDA label. The
# source sections routinely run to several thousand characters; these are
# display/cache values, not the archival text (raw_text keeps that).
MAX_INTERACTION_ENTRIES = 12
MAX_INTERACTION_ENTRY_CHARS = 400

_ALIAS_PATTERN_CACHE: Dict[str, Pattern[str]] = {}


def _label_review_date() -> str:
    """
    Provenance stamp for a finding derived from a live FDA label.

    Unlike the curated rule table -- which carries a fixed editorial review date
    -- this path reads label text fetched seconds ago, so the date the label was
    cross-referenced *is* today. This is the one place where a clock-derived
    value is the honest one; the field used to be hardcoded to the rule table's
    date, which credited these heuristic findings with a clinical review they
    never received.
    """
    return datetime.now(timezone.utc).date().isoformat()


def _alias_pattern(alias: str) -> Optional[Pattern[str]]:
    """
    Builds a word-boundary matcher for a drug alias.

    Plain substring matching produces false positives on short aliases ("asa"
    inside "nasal"), which the previous implementation avoided with a
    `len(alias) > 3` guard. That guard silently discarded every legitimate short
    alias in the synonym table -- "asa" for aspirin, "t4" for levothyroxine,
    "apap" was long enough but "asa"/"t4" were not -- so a boxed warning naming
    only the abbreviation was never detected. Anchoring on alphanumeric
    boundaries removes the false positives without discarding short aliases.

    `\b` is not used because aliases legitimately contain '/' and '.'
    (e.g. "amoxicillin/clavulanate"), around which `\b` behaves unintuitively.
    """
    cleaned = (alias or "").strip().lower()
    if len(cleaned) < MIN_ALIAS_LENGTH:
        return None
    cached = _ALIAS_PATTERN_CACHE.get(cleaned)
    if cached is None:
        cached = re.compile(
            r"(?<![0-9a-z])" + re.escape(cleaned) + r"(?![0-9a-z])"
        )
        _ALIAS_PATTERN_CACHE[cleaned] = cached
    return cached

def _extract_interaction_statements(sections: List[str]) -> List[str]:
    """
    Reduces the FDA drug-interactions sections to individual, quotable sentences.

    The label text arrives as a handful of very long blobs. Storing them verbatim
    would put thousands of characters into a List[str] meant for display, so each
    section is split on sentence boundaries and only sentences that actually name
    something are kept -- section headers ("7 DRUG INTERACTIONS"), cross-
    references and enumeration fragments are dropped.
    """
    statements: List[str] = []
    seen = set()

    for section in sections:
        if not section:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", str(section)):
            cleaned = " ".join(sentence.split())
            if len(cleaned) < 40:
                # Too short to be a clinical statement: headers, numbering,
                # "See section 7.1", stray list markers.
                continue
            if not re.search(r"[a-z]", cleaned):
                # All-caps: a section heading rather than prose.
                continue
            if len(cleaned) > MAX_INTERACTION_ENTRY_CHARS:
                cleaned = cleaned[:MAX_INTERACTION_ENTRY_CHARS].rsplit(" ", 1)[0] + "..."
            key = cleaned.lower()
            if key in seen:
                continue
            seen.add(key)
            statements.append(cleaned)
            if len(statements) >= MAX_INTERACTION_ENTRIES:
                return statements

    return statements


def parse_drug_label_from_dict(label_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parses OpenFDA drug label dictionary into structured pharmacology fields deterministically.
    """
    generic_name = label_dict.get("generic_name", "").lower().strip()
    brand_names = [b.lower().strip() for b in label_dict.get("brand_names", [])]
    raw_text = label_dict.get("raw_text_summary", "")

    side_effects = []
    food_warnings = []

    # Populated from the label. This was previously initialised to [] and
    # returned unchanged, so the drug_interactions column of every cached
    # drug_details row was written as an empty array even though
    # extract_label_info had supplied the FDA's drug-interactions sections in the
    # input dict.
    drug_interactions = _extract_interaction_statements(
        label_dict.get("drug_interactions", []) or []
    )

    text_lower = raw_text.lower()
    if "bleeding" in text_lower or "hemorrhage" in text_lower:
        side_effects.append("Increased bleeding risk")
    if "stomach" in text_lower or "ulcer" in text_lower or "gastrointestinal" in text_lower:
        side_effects.append("Gastrointestinal irritation / ulceration")
    if "drowsiness" in text_lower or "dizziness" in text_lower or "sedation" in text_lower:
        side_effects.append("Drowsiness / Sedation")
    if "nausea" in text_lower or "vomiting" in text_lower:
        side_effects.append("Nausea / Vomiting")

    if "food" in text_lower or "meal" in text_lower:
        food_warnings.append("Take with food to minimize stomach upset")
    if "alcohol" in text_lower:
        food_warnings.append("Avoid alcohol co-administration")
    if "grapefruit" in text_lower:
        food_warnings.append("Avoid grapefruit juice (CYP3A4 inhibition)")

    return {
        "generic_name": generic_name,
        "brand_names": brand_names,
        "side_effects": side_effects,
        "food_warnings": food_warnings,
        "drug_interactions": drug_interactions,
        "severity": "moderate",
        "raw_text": raw_text
    }

async def analyze_drug_pair(
    drug_a: str,
    drug_b: str,
    label_a: Optional[Dict[str, Any]] = None,
    label_b: Optional[Dict[str, Any]] = None
) -> Optional[InteractionItem]:
    """
    Multi-stage interaction analyzer:
    1. Evidence-cited deterministic clinical rule engine (sub-millisecond priority).
    2. FDA Label cross-referencing for verified pharmacological interactions.
    """
    # 1. Deterministic Rule Match
    rule_match = match_known_clinical_rule(drug_a, drug_b)
    if rule_match:
        return rule_match

    # 2. FDA Label Cross-Mention Analysis (Deterministic heuristic)
    aliases_a = expand_aliases(drug_a)
    aliases_b = expand_aliases(drug_b)

    found_in_a = False
    found_in_b = False
    excerpt = ""
    is_boxed_warning = False

    if label_a and label_a.get("found"):
        raw_a = label_a.get("raw_text_summary", "")
        text_a = raw_a.lower()
        boxed_a = " ".join(label_a.get("boxed_warnings", [])).lower()
        for b_alias in aliases_b:
            pattern = _alias_pattern(b_alias)
            if pattern is None:
                continue
            match = pattern.search(text_a)
            if match:
                found_in_a = True
                if pattern.search(boxed_a):
                    is_boxed_warning = True
                idx = match.start()
                excerpt = raw_a[max(0, idx - 100):min(len(raw_a), idx + 200)]
                break

    if label_b and label_b.get("found"):
        raw_b = label_b.get("raw_text_summary", "")
        text_b = raw_b.lower()
        boxed_b = " ".join(label_b.get("boxed_warnings", [])).lower()
        for a_alias in aliases_a:
            pattern = _alias_pattern(a_alias)
            if pattern is None:
                continue
            match = pattern.search(text_b)
            if match:
                found_in_b = True
                if pattern.search(boxed_b):
                    is_boxed_warning = True
                if not excerpt:
                    idx = match.start()
                    excerpt = raw_b[max(0, idx - 100):min(len(raw_b), idx + 200)]
                break

    if found_in_a or found_in_b:
        severity = Severity.HIGH if is_boxed_warning else Severity.MODERATE
        # Label cross-referencing only confirms textual co-occurrence, not a curated
        # pair-verified interaction, so ESTABLISHED confidence is reserved for KNOWN_CLINICAL_RULES.
        return InteractionItem(
            drug_a=drug_a,
            drug_b=drug_b,
            severity=severity,
            explanation=f"Official FDA drug labeling for {drug_a} documents interaction considerations with {drug_b}.",
            mechanism=f"FDA Label Excerpt: {excerpt[:180]}..." if excerpt else "Documented in FDA drug interaction and warning sections.",
            action_guidance="Review dosage schedule and precautions with your healthcare provider or pharmacist.",
            evidence_source=(
                "FDA Boxed Warning Section (textual co-occurrence, not pair-verified)"
                if is_boxed_warning
                else "OpenFDA Drug Labeling Section"
            ),
            confidence=RuleConfidence.THEORETICAL,
            last_reviewed=_label_review_date()
        )

    return None
