import pytest
import sys
import os

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from models import CheckRequest, InteractionItem, Severity, RuleConfidence
from services.supabase_cache import get_canonical_pair
from services.openfda import sanitize_for_openfda_query, extract_label_info
from services.knowledge_base import (
    CLINICAL_KB_VERSION,
    get_or_build_medicine_profile
)
from services.clinical_rules import (
    KNOWN_CLINICAL_RULES,
    resolve_canonical_name,
    expand_aliases
)
from services.gi_engine import (
    calculate_composite_gi_score,
    detect_side_effect_amplifications
)
from services.timeline_engine import (
    generate_food_conflicts_and_timeline
)
from services.search_engine import (
    search_medicine_database
)
from services.interaction_analyzer import (
    analyze_drug_pair
)

# Aliases for tests
get_primary_generic_name = resolve_canonical_name
resolve_drug_aliases = expand_aliases
from services.auth import create_access_token
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

# Helper for authenticated client headers
def get_auth_headers():
    token = create_access_token({"sub": "test_doctor", "uid": "doc-123", "is_guest": False})
    return {"Authorization": f"Bearer {token}"}

# =============================================================================
# 1. Brand-Name & Synonym Resolution Tests
# =============================================================================

def test_brand_name_resolution():
    """Verify that common brand names resolve to their active generic ingredients."""
    assert get_primary_generic_name("Advil") == "ibuprofen"
    assert get_primary_generic_name("Tylenol") == "paracetamol"
    assert get_primary_generic_name("Coumadin") == "warfarin"
    assert get_primary_generic_name("Glucophage") == "metformin"
    assert get_primary_generic_name("Lipitor") == "atorvastatin"
    assert get_primary_generic_name("Prilosec") == "omeprazole"
    assert get_primary_generic_name("Plavix") == "clopidogrel"
    assert get_primary_generic_name("Synthroid") == "levothyroxine"

def test_alias_expansion():
    """Verify that resolve_drug_aliases includes generic, brand, and synonym terms."""
    advil_aliases = resolve_drug_aliases("Advil")
    assert "advil" in advil_aliases
    assert "ibuprofen" in advil_aliases

    tylenol_aliases = resolve_drug_aliases("Tylenol")
    assert "tylenol" in tylenol_aliases
    assert "paracetamol" in tylenol_aliases
    assert "acetaminophen" in tylenol_aliases

# =============================================================================
# 2. Clinical Rule Engine Tests with Brand Names
# =============================================================================

@pytest.mark.asyncio
async def test_warfarin_and_advil_high_risk():
    """Critical clinical safety test: Warfarin + Advil MUST trigger high-risk alert."""
    result = await analyze_drug_pair("Warfarin", "Advil")
    assert result is not None
    assert result.severity.value == "high"
    assert "bleeding" in result.explanation.lower() or "hemorrhage" in result.explanation.lower()
    assert result.mechanism is not None
    assert result.stomach_impact is not None

@pytest.mark.asyncio
async def test_coumadin_and_bayer_aspirin_high_risk():
    """Brand-to-brand pair: Coumadin (Warfarin) + Bayer (Aspirin) -> High Risk."""
    result = await analyze_drug_pair("Coumadin", "Bayer")
    assert result is not None
    assert result.severity.value == "high"

@pytest.mark.asyncio
async def test_tylenol_and_alcohol_moderate_risk():
    """Tylenol (Paracetamol) + Alcohol -> Moderate hepatic toxicity risk."""
    result = await analyze_drug_pair("Tylenol", "Alcohol")
    assert result is not None
    assert result.severity.value == "moderate"

@pytest.mark.asyncio
async def test_rule_order_invariance():
    """Drug pair evaluation must produce identical severity regardless of input order."""
    forward = await analyze_drug_pair("Ibuprofen", "Aspirin")
    reverse = await analyze_drug_pair("Aspirin", "Ibuprofen")
    assert forward is not None
    assert reverse is not None
    assert forward.severity == reverse.severity == Severity.MODERATE

# =============================================================================
# 3. Individual Medicine Profile Intelligence Tests
# =============================================================================

def test_ibuprofen_profile_intelligence():
    """Verify Ibuprofen profile returns categorized side effects, food interactions, and high GI score."""
    profile = get_or_build_medicine_profile("Ibuprofen")
    assert profile.generic_name == "ibuprofen"
    assert profile.category.startswith("NSAID")
    assert len(profile.side_effects) >= 4
    frequencies = [se.frequency.value for se in profile.side_effects]
    assert "very_common" in frequencies or "common" in frequencies
    assert profile.gi_profile.stomach_health_score >= 50
    assert profile.gi_profile.risk_tier.value == "high"
    food_types = [fi.type for fi in profile.food_interactions]
    assert "take_with_food" in food_types

def test_levothyroxine_food_rules():
    """Levothyroxine must strictly require empty stomach and dairy separation."""
    profile = get_or_build_medicine_profile("Levothyroxine")
    food_types = [fi.type for fi in profile.food_interactions]
    assert "empty_stomach" in food_types
    assert "avoid_dairy_2h" in food_types

# =============================================================================
# 4. Stomach Guardian Composite Score Tests
# =============================================================================

def test_stomach_guardian_sarah_scenario():
    """
    Sarah Demo: Warfarin + Aspirin + Ibuprofen
    Combining multiple NSAIDs + Anticoagulant MUST trigger High GI score (>= 75).
    """
    drugs = ["warfarin", "aspirin", "ibuprofen"]
    profiles = {d: get_or_build_medicine_profile(d) for d in drugs}
    composite, tier, contributors, recs = calculate_composite_gi_score(drugs, profiles)
    assert composite >= 75
    assert tier == "high"
    assert len(contributors) >= 3

def test_stomach_guardian_ppi_mitigation():
    """Adding a PPI (Omeprazole) should reduce the GI stress penalty."""
    high_risk_drugs = ["aspirin", "ibuprofen"]
    high_profiles = {d: get_or_build_medicine_profile(d) for d in high_risk_drugs}
    score_without_ppi, _, _, _ = calculate_composite_gi_score(high_risk_drugs, high_profiles)

    with_ppi_drugs = ["aspirin", "ibuprofen", "omeprazole"]
    with_ppi_profiles = {d: get_or_build_medicine_profile(d) for d in with_ppi_drugs}
    score_with_ppi, _, _, recs = calculate_composite_gi_score(with_ppi_drugs, with_ppi_profiles)

    assert score_with_ppi < score_without_ppi


def test_stomach_guardian_contributor_kinds_and_ledger_math():
    """Every GI contributor must carry a kind ('base' | 'synergy') and reconcile to composite_gi_score."""
    for drugs, expected_score in [
        (["aspirin", "warfarin"], 92),
        (["warfarin", "aspirin", "ibuprofen"], 100),
    ]:
        profiles = {d: get_or_build_medicine_profile(d) for d in drugs}
        composite, _, contributors, _ = calculate_composite_gi_score(drugs, profiles)
        assert composite == expected_score
        assert all(c.get("kind") in ("base", "synergy") for c in contributors)

        base_scores = [c["score_impact"] for c in contributors if c["kind"] == "base" and c["tier"] != "unknown"]
        synergy_impacts = [c["score_impact"] for c in contributors if c["kind"] == "synergy"]
        reconciled = min(100, (sum(base_scores) // len(base_scores)) + sum(synergy_impacts))
        assert reconciled == composite

        # Also verify the serialized /api/check response threads `kind` on every contributor.
        resp = client.post(
            "/api/check",
            json={"medicines": drugs},
            headers=get_auth_headers(),
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["composite_gi_score"] == expected_score
        api_contributors = payload["composite_gi_contributors"]
        assert len(api_contributors) == len(contributors)
        assert all(c.get("kind") in ("base", "synergy") for c in api_contributors)
        api_base = [c["score_impact"] for c in api_contributors if c["kind"] == "base" and c["tier"] != "unknown"]
        api_synergy = [c["score_impact"] for c in api_contributors if c["kind"] == "synergy"]
        assert min(100, (sum(api_base) // len(api_base)) + sum(api_synergy)) == payload["composite_gi_score"]


def test_curated_profiles_have_stomach_health_score_rationale():
    """Every profile in CURATED_MEDICINE_PROFILES must carry a non-empty stomach_health_score_rationale."""
    from services.knowledge_base import CURATED_MEDICINE_PROFILES

    assert len(CURATED_MEDICINE_PROFILES) > 0
    for key, profile in CURATED_MEDICINE_PROFILES.items():
        rationale = profile.get("stomach_health_score_rationale")
        assert isinstance(rationale, str) and rationale.strip(), (
            f"Curated profile {key!r} is missing a non-empty stomach_health_score_rationale"
        )

# =============================================================================
# 5. Side Effect Amplification Tests
# =============================================================================

def test_side_effect_amplification_bleeding():
    """Warfarin + Ibuprofen must flag amplified GI Bleeding hazard."""
    drugs = ["warfarin", "ibuprofen"]
    profiles = {d: get_or_build_medicine_profile(d) for d in drugs}
    amplifications = detect_side_effect_amplifications(drugs, profiles)
    effects = [a.effect for a in amplifications]
    assert any("Bleeding" in e for e in effects)

def test_side_effect_amplification_drowsiness():
    """Multiple sedatives/alcohol must flag amplified CNS Depression/Drowsiness."""
    drugs = ["alprazolam", "alcohol"]
    profiles = {d: get_or_build_medicine_profile(d) for d in drugs}
    amplifications = detect_side_effect_amplifications(drugs, profiles)
    effects = [a.effect for a in amplifications]
    assert any("Drowsiness" in e or "CNS Depression" in e for e in effects)

# =============================================================================
# 6. Food Conflicts & Daily Timeline Tests
# =============================================================================

def test_food_conflict_and_timeline():
    """Levothyroxine (empty stomach) + Ibuprofen (with food) generates conflict and slots."""
    drugs = ["levothyroxine", "ibuprofen"]
    profiles = {d: get_or_build_medicine_profile(d) for d in drugs}
    conflicts, timeline = generate_food_conflicts_and_timeline(drugs, profiles)
    assert len(conflicts) >= 1
    assert "empty stomach" in conflicts[0].conflict.lower()
    assert len(timeline) >= 3


def test_schedule_gates_antibiotic_note_to_baskets_with_antibiotic():
    """
    Fix 2:
    (a) Aspirin + Warfarin schedule must contain no mention of augmentin/antibiotic.
    (b) A basket containing a twice-daily antibiotic (e.g. Augmentin) still receives the mid-day antibiotic note.
    """
    resp_no_abx = client.post(
        "/api/check",
        json={"medicines": ["Aspirin", "Warfarin"]},
        headers=get_auth_headers(),
    )
    assert resp_no_abx.status_code == 200
    timeline_no_abx = resp_no_abx.json()["daily_food_timeline"]
    serialized_no_abx = " ".join(
        f"{slot.get('title', '')} {slot.get('note', '')} {slot.get('medicine', '')}".lower()
        for slot in timeline_no_abx
    )
    assert "augmentin" not in serialized_no_abx
    assert "antibiotic" not in serialized_no_abx
    assert "if taking" not in serialized_no_abx

    resp_with_abx = client.post(
        "/api/check",
        json={"medicines": ["Paracetamol", "Augmentin"]},
        headers=get_auth_headers(),
    )
    assert resp_with_abx.status_code == 200
    timeline_with_abx = resp_with_abx.json()["daily_food_timeline"]
    lunch_slots = [s for s in timeline_with_abx if "lunch" in (s.get("title") or "").lower()]
    assert len(lunch_slots) == 1
    assert "twice-daily antibiotic" in lunch_slots[0]["note"].lower()
    assert "augmentin" in lunch_slots[0]["note"].lower()
    assert "if taking" not in lunch_slots[0]["note"].lower()

# =============================================================================
# 7. Search Autocomplete Tests
# =============================================================================

def test_search_medicine_database():
    """Search for 'adv' should match Advil with stomach score and top side effects."""
    results = search_medicine_database("adv")
    assert len(results) >= 1
    assert any("Advil" in r.name or "Ibuprofen" in r.name for r in results)
    assert results[0].stomach_score is not None

# =============================================================================
# 8. End-to-End API Endpoint Tests (with Authentication)
# =============================================================================

def test_api_health_endpoint():
    """Test public health check endpoint with GET, HEAD, and /health alias."""
    # Test GET /api/health
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("ok", "degraded")
    assert "clinical_kb_version" in data

    # Test HEAD /api/health (used by uptime monitors & curl -I)
    head_resp = client.head("/api/health")
    assert head_resp.status_code == 200

    # Test /health alias
    alias_resp = client.get("/health")
    assert alias_resp.status_code == 200
    alias_head = client.head("/health")
    assert alias_head.status_code == 200

def test_api_medicine_profile_endpoint():
    """Test GET /api/medicine/{name}/profile with Bearer auth."""
    response = client.get("/api/medicine/Ibuprofen/profile", headers=get_auth_headers())
    assert response.status_code == 200
    data = response.json()
    assert data["generic_name"] == "ibuprofen"
    assert len(data["side_effects"]) > 0
    assert data["gi_profile"]["stomach_health_score"] >= 50


def test_api_medicine_profile_resolves_explorer_display_names():
    """Explorer display names (parenthetical aliases and spaced slashes) must resolve to curated profiles."""
    import uuid
    uid = f"profile_disp_{uuid.uuid4().hex[:8]}"
    headers = {"Authorization": f"Bearer {create_access_token({'sub': uid, 'uid': uid, 'is_guest': False})}"}

    paracetamol_resp = client.get("/api/medicine/Paracetamol (Acetaminophen)/profile", headers=headers)
    assert paracetamol_resp.status_code == 200
    p_data = paracetamol_resp.json()
    assert p_data["data_source"] == "curated_kb"
    assert p_data["generic_name"] == "paracetamol"
    assert p_data["gi_profile"]["risk_tier"] == "gentle"
    assert p_data["gi_profile"]["stomach_health_score"] == 10
    assert len(p_data["side_effects"]) > 0

    for path in (
        "/api/medicine/Amoxicillin / Clavulanate/profile",
        "/api/medicine/amoxicillin%20%2F%20clavulanate/profile",
    ):
        amox_resp = client.get(path, headers=headers)
        assert amox_resp.status_code == 200
        a_data = amox_resp.json()
        assert a_data["data_source"] == "curated_kb"
        assert a_data["generic_name"] == "amoxicillin/clavulanate"
        assert a_data["gi_profile"]["risk_tier"] == "moderate"
        assert a_data["gi_profile"]["stomach_health_score"] == 45
        assert len(a_data["side_effects"]) > 0

    unknown_resp = client.get("/api/medicine/UnknownCompound999/profile", headers=headers)
    assert unknown_resp.status_code == 200
    u_data = unknown_resp.json()
    assert u_data["data_source"] == "unknown_fallback"
    assert u_data["gi_profile"]["risk_tier"] == "unknown"

    empty_resp = client.get("/api/medicine//profile", headers=headers)
    assert empty_resp.status_code == 404

def test_api_medicines_search_endpoint():
    """Test GET /api/medicines/search?q=aspirin with Bearer auth."""
    response = client.get("/api/medicines/search?q=aspirin", headers=get_auth_headers())
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert data[0]["generic_name"] == "aspirin"

def test_api_check_sarah_scenario():
    """Test POST /api/check with Sarah Scenario (Warfarin, Aspirin, Ibuprofen) with auth."""
    response = client.post(
        "/api/check", 
        json={"medicines": ["Warfarin", "Aspirin", "Ibuprofen"]},
        headers=get_auth_headers()
    )
    assert response.status_code == 200
    data = response.json()
    assert data["safe"] is False
    assert len(data["interactions"]) >= 2
    assert data["composite_gi_score"] >= 70
    assert data["composite_gi_tier"] == "high"
    assert len(data["aggregated_side_effects"]) >= 1
    assert len(data["profiles"]) == 3

def test_zero_evidence_safe_flag_and_coverage():
    """Verify that a basket containing unverified drugs returns analysis_coverage == 'partial', safe == False, and an incomplete analysis warning."""
    response = client.post(
        "/api/check",
        json={"medicines": ["Paracetamol", "FakeCompoundX999"]},
        headers=get_auth_headers()
    )
    assert response.status_code == 200
    data = response.json()
    assert data["analysis_coverage"] == "partial"
    assert data["safe"] is False
    assert data["verified_medicines_count"] == 1
    assert data["total_medicines_count"] == 2
    assert "Analysis is incomplete" in data["summary"]
    assert "cannot guarantee safety" in data["summary"]

def test_fully_verified_safe_basket():
    """Verify that two verified non-interacting drugs yield analysis_coverage == 'full' and safe == True."""
    response = client.post(
        "/api/check",
        json={"medicines": ["Paracetamol", "Amoxicillin"]},
        headers=get_auth_headers()
    )
    assert response.status_code == 200
    data = response.json()
    assert data["analysis_coverage"] == "full"
    assert data["safe"] is True
    assert data["verified_medicines_count"] == 2
    assert data["total_medicines_count"] == 2
    assert len(data["interactions"]) == 0

def test_therapeutic_duplication_dolo_and_crocin():
    """Verify that two brands of paracetamol (Dolo 650 + Crocin) yield a high-severity therapeutic duplication finding and safe == False."""
    response = client.post(
        "/api/check",
        json={"medicines": ["Dolo 650", "Crocin"]},
        headers=get_auth_headers()
    )
    assert response.status_code == 200
    data = response.json()
    assert data["safe"] is False
    assert len(data["interactions"]) >= 1
    dup = data["interactions"][0]
    assert dup["severity"] == "high"
    assert "Therapeutic duplication" in dup["explanation"]
    assert "paracetamol" in dup["explanation"].lower()

def test_fdc_combiflam_and_crocin_not_safe():
    """Verify that FDC Combiflam (Ibuprofen + Paracetamol) + Crocin (Paracetamol) detects paracetamol duplication and safe == False."""
    response = client.post(
        "/api/check",
        json={"medicines": ["Combiflam", "Crocin"]},
        headers=get_auth_headers()
    )
    assert response.status_code == 200
    data = response.json()
    assert data["safe"] is False
    assert len(data["interactions"]) >= 1
    dup = data["interactions"][0]
    assert dup["severity"] == "high"
    assert "Therapeutic duplication" in dup["explanation"]
    assert "paracetamol" in dup["explanation"].lower()


@pytest.mark.asyncio
async def test_canonical_drug_caching_brand_hits_generic_cache():
    """Verify that querying or saving details for a brand name hits the resolved generic cache entry."""
    from services.supabase_cache import save_drug_details_to_cache, get_cached_drug_details
    await save_drug_details_to_cache(
        generic_name="paracetamol",
        brand_names=["Crocin", "Dolo 650"],
        side_effects=["Nausea"],
        food_warnings=[],
        drug_interactions=[],
        severity="low",
        raw_text="Generic paracetamol monograph"
    )
    # Looking up by brand name Crocin should hit the paracetamol cache entry
    cached = await get_cached_drug_details("Crocin")
    assert cached is not None
    assert cached["generic_name"] == "paracetamol"
    assert "Crocin" in cached["brand_names"]


def test_phase3_clinical_engine_hardening():
    """Verify Phase 3 data rules: levo+ppi spacing, lisinopril avoid_potassium, warfarin avoid_cranberry, pantoprazole empty_stomach."""
    from services.knowledge_base import get_or_build_medicine_profile
    from services.timeline_engine import generate_food_conflicts_and_timeline

    # Lisinopril food rule
    l_prof = get_or_build_medicine_profile("lisinopril")
    assert any(fi.type == "avoid_potassium" for fi in l_prof.food_interactions)

    # Warfarin food rule
    w_prof = get_or_build_medicine_profile("warfarin")
    assert any(fi.type == "avoid_cranberry" for fi in w_prof.food_interactions)

    # Pantoprazole empty stomach critical
    p_prof = get_or_build_medicine_profile("pantoprazole")
    p_empty = [fi for fi in p_prof.food_interactions if fi.type == "empty_stomach"]
    assert len(p_empty) >= 1
    assert p_empty[0].severity == "critical"

    # Levothyroxine + Pantoprazole spacing conflict
    conflicts, timeline = generate_food_conflicts_and_timeline(
        ["levothyroxine", "pantoprazole"],
        {"levothyroxine": get_or_build_medicine_profile("levothyroxine"), "pantoprazole": p_prof}
    )
    assert any("absorption spacing" in c.conflict_type.lower() or "gastric ph" in c.conflict_type.lower() for c in conflicts)


@pytest.mark.asyncio
async def test_label_boxed_warning_fallback_caps_confidence_to_theoretical():
    """FDA label co-occurrence in a boxed warning must stay HIGH severity but THEORETICAL confidence."""
    label_a = {
        "found": True,
        "raw_text_summary": "BOXED WARNING: Do not co-administer TestAlpha with TestBeta due to severe toxicity.",
        "boxed_warnings": ["BOXED WARNING: Avoid concomitant use with TestBeta."],
    }

    result = await analyze_drug_pair("TestAlpha", "TestBeta", label_a=label_a, label_b=None)
    assert result is not None
    assert result.severity == Severity.HIGH
    assert result.confidence == RuleConfidence.THEORETICAL
    assert result.evidence_source == "FDA Boxed Warning Section (textual co-occurrence, not pair-verified)"
