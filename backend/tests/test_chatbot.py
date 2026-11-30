import os
import sys
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from main import app
import routers.chat as chat_router
from config import settings
from services.auth import create_access_token
from services import groq_client
from services.knowledge_base import (
    CURATED_MEDICINE_PROFILES,
    FDC_BRAND_MAPPINGS,
    get_or_build_medicine_profile,
)
from services.medicine_chat import (
    AI_FALLBACK_DISCLAIMER,
    SYSTEM_PROMPT_INITIAL,
    SYSTEM_PROMPT_FOLLOWUP,
    SYSTEM_PROMPT_FALLBACK,
    compose_medicine_context,
    format_canonical_medicine_name,
    format_fdc_display_name,
    get_known_interactions_for_medicine,
    resolve_medicine_for_chat,
)
from models import DrugLabelResult

client = TestClient(app)


def make_auth_headers(prefix: str = "chat_test") -> dict:
    uid = f"{prefix}_{uuid.uuid4().hex[:8]}"
    token = create_access_token({"sub": uid, "uid": uid, "is_guest": False})
    return {"Authorization": f"Bearer {token}"}


def test_chat_rejects_unauthenticated_requests():
    """Unauthenticated POST /api/chat must return 401 identical to /api/check."""
    resp = client.post("/api/chat", json={"medicine": "Warfarin", "question": None})
    assert resp.status_code == 401
    assert "Could not validate clinical session credentials" in resp.json()["detail"]


def test_chat_accepts_guest_token():
    """Guest tokens issued by /api/auth/guest must authenticate /api/chat."""
    guest_resp = client.post("/api/auth/guest")
    assert guest_resp.status_code == 200
    token = guest_resp.json()["access_token"]

    with patch.object(groq_client, "call_groq_api", new=AsyncMock(return_value=None)):
        resp = client.post(
            "/api/chat",
            json={"medicine": "Dolo 650", "question": None},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 200
    assert resp.json()["found"] is True


def test_chat_rejects_xss_and_empty_medicine():
    """Validation rejects script payloads and blank medicine strings with 422."""
    headers = make_auth_headers("val")
    xss_resp = client.post(
        "/api/chat",
        json={"medicine": "<script>alert('xss')</script>", "question": None},
        headers=headers,
    )
    assert xss_resp.status_code == 422

    blank_resp = client.post(
        "/api/chat",
        json={"medicine": "   ", "question": None},
        headers=headers,
    )
    assert blank_resp.status_code == 422


def test_chat_unknown_medicine_fallback_succeeds_with_mocked_groq():
    """Unknown medicine with Groq available returns ai_fallback: true, answer, disclaimer, and profile: null."""
    captured = {}

    async def fake_groq(prompt: str, system_prompt: str = None):
        captured["prompt"] = prompt
        captured["system_prompt"] = system_prompt
        return (
            "What it is:\nNotARealCompound999 is not a standard known medicine.\n\n"
            "What it is used for:\nUnknown outside a label.\n\n"
            "Common side effects:\nNot listed.\n\n"
            "Important cautions:\nCheck with a pharmacist before taking any unknown tablet.\n\n"
            "For your own treatment, please ask your doctor or pharmacist."
        )

    with patch.object(groq_client, "call_groq_api", new=fake_groq):
        resp = client.post(
            "/api/chat",
            json={"medicine": "NotARealCompound999", "question": None},
            headers=make_auth_headers("unk_ok"),
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is False
    assert data["ai_fallback"] is True
    assert data["ai_available"] is True
    assert data["medicine"] == "NotARealCompound999"
    assert data["profile"] is None
    assert "What it is:" in (data["answer"] or "")
    assert data["disclaimer"] == (
        "This is AI-fetched data, not from the MEDCHECK database. Kindly consult a pharmacist before use."
    )
    assert data["message"] is None
    assert captured["system_prompt"] == SYSTEM_PROMPT_FALLBACK
    assert "NotARealCompound999" in captured["prompt"]


def test_chat_unknown_medicine_followup_uses_fallback_path():
    """Follow-up question on an unknown medicine uses the same AI fallback path and keeps the disclaimer."""
    captured = {}

    async def fake_groq(prompt: str, system_prompt: str = None):
        captured["prompt"] = prompt
        captured["system_prompt"] = system_prompt
        return "Take it only as a doctor advises.\n\nFor your own treatment, please ask your doctor or pharmacist."

    with patch.object(groq_client, "call_groq_api", new=fake_groq):
        resp = client.post(
            "/api/chat",
            json={"medicine": "NotARealCompound999", "question": "Can I take this after breakfast?"},
            headers=make_auth_headers("unk_fu"),
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is False
    assert data["ai_fallback"] is True
    assert data["ai_available"] is True
    assert data["profile"] is None
    assert data["medicine"] == "NotARealCompound999"
    assert data["disclaimer"] == AI_FALLBACK_DISCLAIMER
    assert "Can I take this after breakfast?" in captured["prompt"]
    assert captured["system_prompt"] == SYSTEM_PROMPT_FALLBACK


def test_chat_unknown_medicine_with_no_groq_key_returns_not_found(monkeypatch):
    """Unknown medicine with no GROQ_API_KEY configured returns today's not-found response without calling Groq HTTP."""
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)

    resp = client.post(
        "/api/chat",
        json={"medicine": "NotARealCompound999", "question": None},
        headers=make_auth_headers("unk_nokey"),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is False
    assert data["ai_fallback"] is False
    assert data["ai_available"] is False
    assert data["profile"] is None
    assert data["answer"] is None
    assert data["disclaimer"] is None
    assert "not found" in (data["message"] or "").lower()


def test_chat_unknown_medicine_when_groq_fails_returns_not_found_no_500():
    """Unknown medicine when Groq returns None or raises an exception degrades cleanly to today's response, never a 500."""
    with patch.object(groq_client, "call_groq_api", new=AsyncMock(return_value=None)):
        resp_none = client.post(
            "/api/chat",
            json={"medicine": "NotARealCompound999", "question": None},
            headers=make_auth_headers("unk_fail1"),
        )
    assert resp_none.status_code == 200
    data_none = resp_none.json()
    assert data_none["found"] is False
    assert data_none["ai_fallback"] is False
    assert data_none["ai_available"] is False
    assert data_none["profile"] is None
    assert data_none["answer"] is None
    assert data_none["disclaimer"] is None
    assert "not found" in (data_none["message"] or "").lower()

    with patch.object(
        groq_client,
        "call_groq_api",
        new=AsyncMock(side_effect=RuntimeError("Groq service unreachable")),
    ):
        resp_err = client.post(
            "/api/chat",
            json={"medicine": "NotARealCompound999", "question": None},
            headers=make_auth_headers("unk_fail2"),
        )
    assert resp_err.status_code == 200
    data_err = resp_err.json()
    assert data_err["found"] is False
    assert data_err["ai_fallback"] is False
    assert data_err["ai_available"] is False
    assert data_err["profile"] is None
    assert data_err["answer"] is None
    assert data_err["disclaimer"] is None
    assert "not found" in (data_err["message"] or "").lower()


def test_chat_unknown_fallback_profile_branch_triggers_ai_fallback():
    """Second found:false branch (profile.data_source == 'unknown_fallback') also uses AI fallback cleanly."""
    missing_label = DrugLabelResult(generic_name="mysterycompound", found=False, source="fallback")

    async def fake_groq(prompt: str, system_prompt: str = None):
        return (
            "What it is:\nMysteryBrand is a general example.\n\n"
            "For your own treatment, please ask your doctor or pharmacist."
        )

    with (
        patch.object(chat_router, "resolve_medicine_for_chat", return_value=("mysterycompound", "MysteryBrand")),
        patch.object(chat_router, "fetch_and_cache_single_drug", new=AsyncMock(return_value=missing_label)),
        patch.object(groq_client, "call_groq_api", new=fake_groq),
    ):
        resp_ok = client.post(
            "/api/chat",
            json={"medicine": "MysteryBrand", "question": None},
            headers=make_auth_headers("unk_prof_ok"),
        )
    assert resp_ok.status_code == 200
    ok_data = resp_ok.json()
    assert ok_data["found"] is False
    assert ok_data["ai_fallback"] is True
    assert ok_data["ai_available"] is True
    assert ok_data["medicine"] == "MysteryBrand"
    assert ok_data["profile"] is None
    assert ok_data["disclaimer"] == AI_FALLBACK_DISCLAIMER
    assert "MysteryBrand" in ok_data["answer"]

    with (
        patch.object(chat_router, "resolve_medicine_for_chat", return_value=("mysterycompound", "MysteryBrand")),
        patch.object(chat_router, "fetch_and_cache_single_drug", new=AsyncMock(return_value=missing_label)),
        patch.object(groq_client, "call_groq_api", new=AsyncMock(return_value=None)),
    ):
        resp_fail = client.post(
            "/api/chat",
            json={"medicine": "MysteryBrand", "question": None},
            headers=make_auth_headers("unk_prof_fail"),
        )
    assert resp_fail.status_code == 200
    fail_data = resp_fail.json()
    assert fail_data["found"] is False
    assert fail_data["ai_fallback"] is False
    assert fail_data["ai_available"] is False
    assert fail_data["answer"] is None
    assert fail_data["disclaimer"] is None
    assert "no detailed prescribing label data" in (fail_data["message"] or "").lower()


def test_chat_prompts_enforce_simple_english_india_rules():
    """All three system prompts enforce simple English for India, no em dashes, and the standard closing line."""
    closing_line = "For your own treatment, please ask your doctor or pharmacist."
    for prompt in (SYSTEM_PROMPT_INITIAL, SYSTEM_PROMPT_FOLLOWUP, SYSTEM_PROMPT_FALLBACK):
        assert closing_line in prompt
        assert "India" in prompt
        assert "\u2014" not in prompt
        assert "simple English" in prompt

    for heading in (
        "What it is:",
        "What it is used for:",
        "How it is usually taken:",
        "Common side effects:",
        "Food and alcohol cautions:",
        "Serious warnings:",
    ):
        assert heading in SYSTEM_PROMPT_INITIAL

    for heading in (
        "What it is:",
        "What it is used for:",
        "Common side effects:",
        "Important cautions:",
    ):
        assert heading in SYSTEM_PROMPT_FALLBACK

    assert "MEDCHECK database" in SYSTEM_PROMPT_FALLBACK
    assert "personal dosing" in SYSTEM_PROMPT_FALLBACK


def test_chat_without_api_key_returns_profile_and_ai_available_false(monkeypatch):
    """With no GROQ_API_KEY configured, /api/chat returns full profile with answer null and ai_available false."""
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)

    resp = client.post(
        "/api/chat",
        json={"medicine": "Warfarin", "question": None},
        headers=make_auth_headers("nokey"),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is True
    assert data["ai_fallback"] is False
    assert data["disclaimer"] is None
    assert data["medicine"] == "Warfarin"
    assert data["answer"] is None
    assert data["ai_available"] is False
    assert data["profile"]["generic_name"] == "warfarin"
    assert len(data["profile"]["side_effects"]) > 0
    assert len(data["profile"]["food_interactions"]) > 0
    assert data["boxed_warning"] is not None
    assert len(data["known_interactions"]) >= 2


def test_chat_brand_canonicalisation_and_mocked_groq_initial():
    """Brands like Dolo 650, Crocin, Ecosprin resolve canonically and pass grounded profile context to Groq."""
    captured = {}

    async def fake_groq(prompt: str, system_prompt: str = None):
        captured["prompt"] = prompt
        captured["system_prompt"] = system_prompt
        return (
            "What it is:\nParacetamol is a pain reliever and fever reducer.\n"
            "What it is used for:\nRelieving mild to moderate pain and fever."
        )

    with patch.object(groq_client, "call_groq_api", new=fake_groq):
        dolo_resp = client.post(
            "/api/chat",
            json={"medicine": "Dolo 650", "question": None},
            headers=make_auth_headers("brand1"),
        )
        assert dolo_resp.status_code == 200
        dolo_data = dolo_resp.json()
        assert dolo_data["found"] is True
        assert dolo_data["ai_fallback"] is False
        assert dolo_data["disclaimer"] is None
        assert dolo_data["medicine"] == "Paracetamol"
        assert dolo_data["profile"]["generic_name"] == "paracetamol"
        assert dolo_data["ai_available"] is True
        assert "pain reliever" in dolo_data["answer"]
        assert "ONLY from the supplied medicine data" in captured["system_prompt"]
        assert "Dolo 650" in captured["prompt"]
        assert "Paracetamol" in captured["prompt"]
        assert "CYP2E1" in captured["prompt"]

        crocin_resp = client.post(
            "/api/chat",
            json={"medicine": "Crocin", "question": None},
            headers=make_auth_headers("brand2"),
        )
        assert crocin_resp.status_code == 200
        assert crocin_resp.json()["medicine"] == "Paracetamol"

        ecosprin_resp = client.post(
            "/api/chat",
            json={"medicine": "Ecosprin", "question": None},
            headers=make_auth_headers("brand3"),
        )
        assert ecosprin_resp.status_code == 200
        assert ecosprin_resp.json()["medicine"] == "Aspirin"


def test_chat_follow_up_question_uses_same_grounded_data():
    """Follow-up questions supply both the profile data and the user's question to Groq."""
    captured = {}

    async def fake_groq(prompt: str, system_prompt: str = None):
        captured["prompt"] = prompt
        captured["system_prompt"] = system_prompt
        return "Avoid excessive alcohol because it raises the risk of lactic acidosis."

    with patch.object(chat_router, "call_groq_api", new=fake_groq):
        resp = client.post(
            "/api/chat",
            json={"medicine": "Metformin", "question": "Can I drink alcohol with this?"},
            headers=make_auth_headers("followup"),
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is True
    assert data["medicine"] == "Metformin"
    assert data["ai_available"] is True
    assert "lactic acidosis" in data["answer"]
    assert "Can I drink alcohol with this?" in captured["prompt"]
    assert "follow-up" in captured["system_prompt"].lower()


def test_chat_graceful_degradation_when_groq_fails():
    """When call_groq_api returns None (e.g. circuit breaker open), profile still returns cleanly."""
    with patch.object(groq_client, "call_groq_api", new=AsyncMock(return_value=None)):
        resp = client.post(
            "/api/chat",
            json={"medicine": "Metformin", "question": None},
            headers=make_auth_headers("degrade"),
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is True
    assert data["profile"]["generic_name"] == "metformin"
    assert data["answer"] is None
    assert data["ai_available"] is False


def test_chat_rate_limiting_enforced():
    """POST /api/chat enforces RATE_LIMIT_CHECK (10/minute per client)."""
    headers = make_auth_headers("ratelimit")
    with patch.object(groq_client, "call_groq_api", new=AsyncMock(return_value=None)):
        statuses = []
        for _ in range(11):
            r = client.post(
                "/api/chat",
                json={"medicine": "Dolo 650", "question": None},
                headers=headers,
            )
            statuses.append(r.status_code)
    assert statuses[:10] == [200] * 10
    assert statuses[10] == 429


@pytest.mark.asyncio
async def test_groq_client_no_key_smoke_and_request_shape(monkeypatch):
    """Smoke check: missing GROQ_API_KEY returns None; configured key posts to Groq OpenAI-compatible URL."""
    monkeypatch.setattr(settings, "GROQ_API_KEY", None)
    assert await groq_client.call_groq_api("hello") is None

    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b")
    groq_client.circuit_breaker.record_success()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "Grounded summary"}}]
    }

    mock_post = AsyncMock(return_value=mock_resp)
    mock_http = MagicMock()
    mock_http.__aenter__ = AsyncMock(return_value=MagicMock(post=mock_post))
    mock_http.__aexit__ = AsyncMock(return_value=False)

    with patch("services.groq_client.httpx.AsyncClient", return_value=mock_http):
        result = await groq_client.call_groq_api("user text", system_prompt="sys text")

    assert result == "Grounded summary"
    call_args = mock_post.call_args
    assert call_args.args[0] == "https://api.groq.com/openai/v1/chat/completions"
    assert call_args.kwargs["json"]["model"] == "openai/gpt-oss-120b"
    assert call_args.kwargs["json"]["temperature"] == 0.1
    assert call_args.kwargs["json"]["max_tokens"] == 800


@pytest.mark.parametrize("brand,expected_ingredients", list(FDC_BRAND_MAPPINGS.items()))
def test_chat_resolution_surfaces_all_fdc_ingredients(brand: str, expected_ingredients: list):
    """Every FDC brand must resolve without alias collapse and include a dedicated block per ingredient."""
    resolved = resolve_medicine_for_chat(brand)
    assert resolved is not None, f"Failed to resolve FDC brand {brand!r}"
    canonical_key, profile_query = resolved
    assert profile_query.lower() == brand.lower()

    profile = get_or_build_medicine_profile(profile_query)
    assert profile.is_fdc is True
    assert profile.fdc_ingredients == expected_ingredients

    canonical_display = format_fdc_display_name(profile.fdc_ingredients)
    ingredient_profiles = [get_or_build_medicine_profile(ing) for ing in profile.fdc_ingredients]
    known_interactions, boxed_warning = get_known_interactions_for_medicine(
        canonical_key,
        fdc_ingredients=profile.fdc_ingredients,
    )
    context = compose_medicine_context(
        canonical_display=canonical_display,
        profile=profile,
        known_interactions=known_interactions,
        boxed_warning=boxed_warning,
        typed_medicine=brand,
        ingredient_profiles=ingredient_profiles,
    )

    assert "Fixed-Dose Combination: Yes" in context
    assert f"MEDICINE PROFILE: {canonical_display}" in context
    assert f"Name Typed by Visitor: {brand}" in context
    assert "INGREDIENT PROFILES (ALL ACTIVE INGREDIENTS):" in context

    ingredients_section = context.split("INGREDIENT PROFILES (ALL ACTIVE INGREDIENTS):", 1)[1]
    for ing in expected_ingredients:
        ing_profile = get_or_build_medicine_profile(ing)
        assert format_canonical_medicine_name(ing) in canonical_display
        assert f"Ingredient: {ing_profile.name} (Generic: {ing_profile.generic_name})" in ingredients_section
        assert ing_profile.description in ingredients_section
        assert (
            f"- Stomach Health Score: {ing_profile.gi_profile.stomach_health_score}/100 "
            f"(Risk tier: {ing_profile.gi_profile.risk_tier.value})"
        ) in ingredients_section
        for se in ing_profile.side_effects:
            assert (
                f"- {se.effect} (frequency: {se.frequency.value}, rate: {se.frequency_percentage}, "
                f"severity: {se.severity}, category: {se.category})"
            ) in ingredients_section


def test_combiflam_chat_context_includes_paracetamol_side_effects():
    """Regression test: Combiflam context includes paracetamol's block, curated side effects, and overdose/dose risks."""
    resolved = resolve_medicine_for_chat("Combiflam")
    assert resolved == ("ibuprofen", "Combiflam")

    profile = get_or_build_medicine_profile("Combiflam")
    assert profile.is_fdc is True
    assert profile.fdc_ingredients == ["ibuprofen", "paracetamol"]

    canonical_display = format_fdc_display_name(profile.fdc_ingredients)
    assert canonical_display == "Ibuprofen + Paracetamol"

    ingredient_profiles = [get_or_build_medicine_profile(ing) for ing in profile.fdc_ingredients]
    known_interactions, boxed_warning = get_known_interactions_for_medicine(
        "ibuprofen",
        fdc_ingredients=profile.fdc_ingredients,
    )
    context = compose_medicine_context(
        canonical_display=canonical_display,
        profile=profile,
        known_interactions=known_interactions,
        boxed_warning=boxed_warning,
        typed_medicine="Combiflam",
        ingredient_profiles=ingredient_profiles,
    )

    assert "MEDICINE PROFILE: Ibuprofen + Paracetamol" in context
    assert "Name Typed by Visitor: Combiflam" in context
    assert "Fixed-Dose Combination: Yes" in context

    ingredients_section = context.split("INGREDIENT PROFILES (ALL ACTIVE INGREDIENTS):", 1)[1]
    assert "Ingredient: Paracetamol (Acetaminophen) (Generic: paracetamol)" in ingredients_section
    paracetamol_block = ingredients_section.split(
        "Ingredient: Paracetamol (Acetaminophen) (Generic: paracetamol)", 1
    )[1]

    for se in CURATED_MEDICINE_PROFILES["paracetamol"]["side_effects"]:
        assert (
            f"- {se['effect']} (frequency: {se['frequency']}, rate: {se['frequency_percentage']}, "
            f"severity: {se['severity']}, category: {se['category']})"
        ) in paracetamol_block

    assert "Hepatotoxicity & Acute Liver Failure (Overdose)" in paracetamol_block
    assert "4,000mg/24hr" in paracetamol_block
    assert "CYP2E1" in paracetamol_block


def test_non_fdc_chat_context_remains_unchanged():
    """Non-FDC medicines do not emit an ingredient profiles block and keep single-ingredient display framing."""
    resolved = resolve_medicine_for_chat("Dolo 650")
    assert resolved == ("paracetamol", "Dolo 650")
    profile = get_or_build_medicine_profile("Dolo 650")
    assert profile.is_fdc is False
    known_interactions, boxed_warning = get_known_interactions_for_medicine("paracetamol")

    ctx_default = compose_medicine_context(
        canonical_display=format_canonical_medicine_name("paracetamol"),
        profile=profile,
        known_interactions=known_interactions,
        boxed_warning=boxed_warning,
        typed_medicine="Dolo 650",
    )
    ctx_none = compose_medicine_context(
        canonical_display=format_canonical_medicine_name("paracetamol"),
        profile=profile,
        known_interactions=known_interactions,
        boxed_warning=boxed_warning,
        typed_medicine="Dolo 650",
        ingredient_profiles=None,
    )
    assert ctx_default == ctx_none
    assert "INGREDIENT PROFILES" not in ctx_default
    assert "MEDICINE PROFILE: Paracetamol" in ctx_default


def test_chat_endpoint_combiflam_uses_combination_display_and_ingredient_context():
    """POST /api/chat on Combiflam frames medicine as 'Ibuprofen + Paracetamol' and sends Paracetamol risks to Groq."""
    captured = {}

    async def fake_groq(prompt: str, system_prompt: str = None):
        captured["prompt"] = prompt
        captured["system_prompt"] = system_prompt
        return "What it is:\nCombiflam contains ibuprofen and paracetamol.\n\nFor your own treatment, please ask your doctor or pharmacist."

    with patch.object(groq_client, "call_groq_api", new=fake_groq):
        resp = client.post(
            "/api/chat",
            json={"medicine": "Combiflam", "question": None},
            headers=make_auth_headers("fdc_combiflam"),
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is True
    assert data["medicine"] == "Ibuprofen + Paracetamol"
    assert data["profile"]["generic_name"] == "ibuprofen"
    assert data["profile"]["is_fdc"] is True
    assert data["profile"]["gi_profile"]["stomach_health_score"] == 85
    assert data["profile"]["data_source"] == "curated_kb"
    assert "Name Typed by Visitor: Combiflam" in captured["prompt"]
    assert "MEDICINE PROFILE: Ibuprofen + Paracetamol" in captured["prompt"]
    assert "INGREDIENT PROFILES (ALL ACTIVE INGREDIENTS):" in captured["prompt"]
    assert "Hepatotoxicity & Acute Liver Failure (Overdose)" in captured["prompt"]
    assert "Combiflam (generic name: Ibuprofen + Paracetamol)" in captured["prompt"]
