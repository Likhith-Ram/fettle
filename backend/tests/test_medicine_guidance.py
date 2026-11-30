"""
Tests for deterministic, multilingual safe OTC & medicine guidance across all 11 domains.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import extract
import health_issues
import main
import medicine_guidance
import templates


ALL_DOMAINS = [c.id for c in health_issues.HEALTH_CATEGORIES] + ["general"]
NON_OTC_DOMAINS = {"cardiac", "metabolic_endocrine", "urinary_renal", "bites_toxic", "general"}


@pytest.mark.parametrize("domain", ALL_DOMAINS)
@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_all_11_domains_and_languages_valid_and_calm(domain, lang):
    """Every domain across en/hi/te produces calm, non-empty guidance with zero forbidden words."""
    res = medicine_guidance.get_medicine_guidance(
        level="GREEN",
        emergency=False,
        categories=[domain],
        extracted={"age": 35, "symptoms": ["mild complaint"], "medicine_requested": True},
        language=lang,
    )
    assert res["avoid"], f"Missing avoid guidance for {domain} ({lang})"
    assert res["pharmacist_check"]
    assert res["spoken_note"]
    assert "!" not in res["spoken_note"]
    # Verify spoken_note passes elder calm sanitizer cleanly
    assert templates._sanitize_elder_text(res["spoken_note"]) == res["spoken_note"]
    if domain in NON_OTC_DOMAINS:
        assert res["otc_allowed"] is False
        assert res["safe_options"] == []


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_safety_lockouts_block_otc_tablets(lang):
    """RED, >=103F fever, leftover_pill, pregnancy, allergy, and fall always block OTC suggestions."""
    cases = [
        ("RED", False, ["fever_vector"], {"age": 40, "symptoms": ["fever"]}),
        ("GREEN", False, ["fever_vector"], {"age": 40, "symptoms": ["fever"], "temperature_f": 103.5}),
        ("YELLOW", False, ["fever_vector"], {"age": 40, "symptoms": ["fever"], "medicine_mentioned": "leftover_pill"}),
        ("GREEN", False, ["respiratory"], {"age": 28, "symptoms": ["cold"], "known_conditions": ["pregnancy"]}),
        ("GREEN", False, ["skin_allergic"], {"age": 40, "symptoms": ["itching"], "known_conditions": ["allergy"]}),
        ("YELLOW", False, ["musculoskeletal_trauma"], {"age": 70, "symptoms": ["fall"]}),
        ("YELLOW", False, ["neurological"], {"age": 70, "symptoms": ["dizziness"]}),
        ("GREEN", False, ["gastrointestinal"], {"age": 45, "symptoms": ["vomiting"]}),
    ]
    for level, emergency, cats, ext in cases:
        res = medicine_guidance.get_medicine_guidance(level, emergency, cats, ext, lang)
        assert res["otc_allowed"] is False, (lang, cats, ext, res)
        assert res["safe_options"] == []


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_liver_history_removes_paracetamol(lang):
    """Liver issue or jaundice removes paracetamol suggestion and appends liver caution."""
    res = medicine_guidance.get_medicine_guidance(
        level="GREEN",
        emergency=False,
        categories=["fever_vector"],
        extracted={"age": 45, "symptoms": ["fever"], "known_conditions": ["liver"]},
        language=lang,
    )
    combined_safe = " ".join(res["safe_options"]).lower()
    assert "paracetamol" not in combined_safe
    assert "पेरासिटामोल" not in combined_safe
    assert "పారాసెటమాల్" not in combined_safe
    assert len(res["avoid"]) >= 2


@pytest.mark.parametrize("transcript,expected_lang,expected_otc", [
    ("Which tablet should I take for mild fever? I am 35 years old.", "en", True),
    ("सिरदर्द के लिए कौन सी गोली ले सकते हैं?", "hi", True),
    ("తేలికపాటి జ్వరం ఉంది ఏ మాత్ర వేసుకోవచ్చు?", "te", True),
    ("I have chest pain, which tablet can I take?", "en", False),
    ("Which tablet should I take?", "en", False),
])
def test_multilingual_medicine_requests_end_to_end(monkeypatch, transcript, expected_lang, expected_otc):
    """Mock extraction + /api/checkin responds cleanly to medicine requests across EN/HI/TE."""
    monkeypatch.setenv("MOCK_EXTRACT", "1")
    monkeypatch.setenv("MOCK_TTS", "1")

    with patch("main.transcribe_audio", new=AsyncMock(return_value={
        "transcript": transcript,
        "language": expected_lang,
    })):
        client = TestClient(main.app)
        resp = client.post(
            "/api/checkin",
            files={"audio": ("ask.wav", b"RIFF0000", "audio/wav")},
            data={"language": expected_lang},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["extracted"]["medicine_requested"] is True
    assert body["extracted"]["medicine_mentioned"] == "none"
    med = body["family_card"]["medicine_guidance"]
    assert med["otc_allowed"] is expected_otc
    assert med["avoid"]
    assert "could not hear clearly" not in body["elder_text"].lower()
    if expected_otc:
        assert med["safe_options"]
    else:
        assert med["safe_options"] == []
