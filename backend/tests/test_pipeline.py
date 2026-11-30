"""
Unit tests for JSON knowledge loading, calm templates, extraction, STT, and TTS.
All tests run completely offline without external network calls.
"""

import asyncio
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import extract  # noqa: E402
import health_issues  # noqa: E402
import rules  # noqa: E402
import stt  # noqa: E402
import templates  # noqa: E402
import tts  # noqa: E402


# ── Templates (calm suggestions, zero alarms) ───────────────────────────────


@pytest.mark.parametrize("level", ["GREEN", "YELLOW", "RED"])
@pytest.mark.parametrize("lang", ["en", "hi", "te", "en-IN", "hi-IN", "te-IN"])
def test_elder_suggestions_never_contain_alarm_words(level, lang):
    """Elder text never uses RED/YELLOW/GREEN/warning/emergency or exclamation marks."""
    text = templates.get_elder_suggestion(level, lang)
    assert text
    assert "!" not in text
    forbidden = {
        "red", "yellow", "green", "warning", "alert", "danger",
        "emergency", "critical", "severe", "alarming",
    }
    for word in forbidden:
        assert re.search(rf"\b{re.escape(word)}\b", text.lower()) is None


def test_unclear_elder_suggestion_calm_retry():
    """Unclear speech produces a calm, reassuring try-again message."""
    for lang in ("en", "hi", "te"):
        msg = templates.get_elder_suggestion("YELLOW", lang, unclear=True)
        assert msg
        assert "!" not in msg


def test_family_card_doctor_question_triggers():
    """Family card always picks 2 relevant doctor questions based on triggers & domain."""
    card_med = templates.get_family_card(
        "RED",
        5,
        ["unwell for 4 days", "mentioned leftover_pill"],
        [],
        ["fever_vector"],
        "en",
        extracted={"medicine_mentioned": "leftover_pill", "symptom_days": 4},
    )
    assert len(card_med["doctor_questions"]) == 2
    assert any("leftover tablet" in q.lower() for q in card_med["doctor_questions"])
    assert card_med["disclaimer"] == "This is a guide, not a diagnosis. Please see a doctor."

    card_hh = templates.get_family_card(
        "YELLOW",
        3,
        ["2 others sick at home"],
        [],
        ["respiratory"],
        "en",
        extracted={"household_sick_count": 2, "medicine_mentioned": "injection"},
    )
    assert len(card_hh["doctor_questions"]) == 2
    assert any("injection" in q.lower() for q in card_hh["doctor_questions"])
    assert any("spreading" in q.lower() for q in card_hh["doctor_questions"])


# ── Extraction (EN / HI / TE mock + safe failure defaults) ──────────────────


def test_mock_extract_english_hindi_telugu(monkeypatch):
    """MOCK_EXTRACT handles English, Hindi, and Telugu transcripts."""
    monkeypatch.setenv("MOCK_EXTRACT", "1")

    en_data, en_ok, _ = asyncio.run(
        extract.extract_health_data_with_status(
            "I am 65 years old, fever for 4 days, took a leftover tablet."
        )
    )
    assert en_ok is True
    assert en_data["age"] == 65
    assert en_data["symptom_days"] == 4
    assert "fever" in en_data["symptoms"]
    assert en_data["medicine_mentioned"] == "leftover_pill"

    hi_data, hi_ok, _ = asyncio.run(
        extract.extract_health_data_with_status(
            "मेरी उम्र 68 साल है, तीन दिन से बुखार और खांसी है।"
        )
    )
    assert hi_ok is True
    assert hi_data["age"] == 68
    assert hi_data["symptom_days"] == 3
    assert "fever" in hi_data["symptoms"]
    assert "cough" in hi_data["symptoms"]

    te_data, te_ok, _ = asyncio.run(
        extract.extract_health_data_with_status(
            "నా వయసు 70 సంవత్సరాలు, నాలుగు రోజుల నుండి జ్వరం మరియు దగ్గు ఉంది."
        )
    )
    assert te_ok is True
    assert te_data["age"] == 70
    assert te_data["symptom_days"] == 4
    assert "fever" in te_data["symptoms"]
    assert "cough" in te_data["symptoms"]


def test_extract_failure_returns_safe_defaults(monkeypatch):
    """Empty or unintelligible transcript returns SAFE_DEFAULTS and ok=False."""
    monkeypatch.setenv("MOCK_EXTRACT", "1")

    empty_data, empty_ok, _ = asyncio.run(extract.extract_health_data_with_status(""))
    assert empty_ok is False
    assert empty_data == extract.SAFE_DEFAULTS

    junk_data, junk_ok, _ = asyncio.run(
        extract.extract_health_data_with_status("hello there")
    )
    assert junk_ok is False
    assert junk_data == extract.SAFE_DEFAULTS


def test_strip_reasoning_and_fences():
    """Reasoning tags and code fences from reasoning LLMs are stripped cleanly."""
    raw = '<think>reasoning trace here</think>\n```json\n{"age": 60, "symptoms": ["fever"]}\n```'
    cleaned = extract._strip_reasoning_and_fences(raw)
    assert json.loads(cleaned) == {"age": 60, "symptoms": ["fever"]}


# ── STT & TTS helpers ───────────────────────────────────────────────────────


def test_stt_mock_and_safe_failure(monkeypatch):
    """MOCK_STT returns canned data; empty audio or missing key never crashes."""
    monkeypatch.setenv("MOCK_STT", "1")
    res = asyncio.run(stt.transcribe_audio(b"fake", "clip.wav"))
    assert "fever" in res["transcript"].lower()
    assert res["language"] == "en"

    monkeypatch.setenv("MOCK_STT", "0")
    monkeypatch.setenv("SARVAM_API_KEY", "")
    err_res = asyncio.run(stt.transcribe_audio(b"fake", "clip.wav"))
    assert err_res["transcript"] == ""
    assert "error" in err_res


def test_tts_helpers_and_mock_mode(monkeypatch):
    """TTS strips emojis, guards incompatible v4 speaker IDs, and skips in MOCK_TTS."""
    assert tts._to_bcp47("te") == "te-IN"
    assert tts._to_bcp47("hi-IN") == "hi-IN"
    assert tts._clean_text_for_speech("Please visit a doctor. 🙏") == "Please visit a doctor."
    assert tts._pick_compatible_speaker("bulbul:v4-flash", "meera") is None
    assert tts._pick_compatible_speaker("bulbul:v4-flash", "simran_en_customer") == "simran_en_customer"

    monkeypatch.setenv("MOCK_TTS", "1")
    assert asyncio.run(tts.synthesize_speech("Please visit a doctor.", "en")) is None


def test_tts_pick_compatible_speaker_defaults_and_personas():
    """bulbul:v4-flash defaults to language-specific speakers and respects explicit personas."""
    assert (
        tts._pick_compatible_speaker("bulbul:v4-flash", "", "en-IN")
        == "simran_en_therapist"
    )
    assert (
        tts._pick_compatible_speaker("bulbul:v4-flash", "", "hi-IN")
        == "kavya_hi_conversational"
    )
    assert (
        tts._pick_compatible_speaker("bulbul:v4-flash", "", "te-IN")
        == "kavitha_te_conversation"
    )
    assert (
        tts._pick_compatible_speaker("bulbul:v4-flash", "anushka_hi_conversational", "hi-IN")
        == "anushka_hi_conversational"
    )


def test_stt_call_sarvam_stt_passes_unknown_language_for_saaras(monkeypatch):
    """_call_sarvam_stt passes language_code='unknown' (not 'auto') for saaras models."""
    captured = {}

    class FakeSpeechToText:
        def transcribe(self, **kwargs):
            captured.update(kwargs)
            return {"transcript": "test", "language_code": "te-IN"}

    class FakeSarvamAI:
        def __init__(self, api_subscription_key):
            self.api_subscription_key = api_subscription_key
            self.speech_to_text = FakeSpeechToText()

    monkeypatch.setattr("sarvamai.SarvamAI", FakeSarvamAI)
    monkeypatch.setattr(stt, "STT_MODEL", "saaras:v4")

    res = stt._call_sarvam_stt(b"RIFF0000", "clip.wav", "dummy-key")
    assert res["transcript"] == "test"
    assert captured["model"] == "saaras:v4"
    assert captured["language_code"] == "unknown"
    assert captured["language_code"] != "auto"


def test_family_card_localized_hindi_and_telugu():
    """get_family_card returns localized actions/questions, English disclaimer, and disclaimer_local."""
    expected_en_disclaimer = "This is a guide, not a diagnosis. Please see a doctor."

    hi_card = templates.get_family_card(
        "RED",
        5,
        ["unwell for 4 days", "mentioned leftover_pill"],
        [],
        ["fever_vector"],
        "hi",
        extracted={"medicine_mentioned": "leftover_pill", "symptom_days": 4},
    )
    assert len(hi_card["what_to_do"]) == 2
    assert all(any("\u0900" <= ch <= "\u097F" for ch in item) for item in hi_card["what_to_do"])
    assert len(hi_card["doctor_questions"]) == 2
    assert all(any("\u0900" <= ch <= "\u097F" for ch in q) for q in hi_card["doctor_questions"])
    assert hi_card["disclaimer"] == expected_en_disclaimer
    assert "disclaimer_local" in hi_card and any(
        "\u0900" <= ch <= "\u097F" for ch in hi_card["disclaimer_local"]
    )

    te_card = templates.get_family_card(
        "YELLOW",
        3,
        ["2 others sick at home"],
        [],
        ["respiratory"],
        "te",
        extracted={"household_sick_count": 2, "medicine_mentioned": "injection"},
    )
    assert len(te_card["what_to_do"]) == 2
    assert all(any("\u0C00" <= ch <= "\u0C7F" for ch in item) for item in te_card["what_to_do"])
    assert len(te_card["doctor_questions"]) == 2
    assert all(any("\u0C00" <= ch <= "\u0C7F" for ch in q) for q in te_card["doctor_questions"])
    assert te_card["disclaimer"] == expected_en_disclaimer
    assert "disclaimer_local" in te_card and any(
        "\u0C00" <= ch <= "\u0C7F" for ch in te_card["disclaimer_local"]
    )


# ── Custom JSON alert hot-reload ────────────────────────────────────────────


def test_custom_json_alert_hot_reload(tmp_path, monkeypatch):
    """Dropping a new outbreak entry into custom_alerts.json reloads automatically."""
    custom_file = tmp_path / "custom_alerts.json"
    custom_file.write_text(
        json.dumps(
            [
                {
                    "id": "nipah_outbreak",
                    "name": "Nipah Outbreak Alert",
                    "common_conditions": ["Nipah Virus"],
                    "symptom_keywords": ["nipah", "fruit bat exposure"],
                    "danger_symptoms": {
                        "nipah exposure with fever": ["nipah", "fruit bat exposure"]
                    },
                    "moderate_escalations": {},
                    "doctor_questions": [
                        "Has there been contact with fruit bats or a confirmed Nipah patient?",
                        "Should this be evaluated immediately at a government hospital?",
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(health_issues, "_CUSTOM_ALERTS_PATH", custom_file)
    try:
        health_issues.reload_knowledge()
        result = rules.classify(
            {
                "age": 45,
                "symptom_days": 1,
                "household_sick_count": 0,
                "symptoms": ["nipah", "fever"],
                "primary_complaint": "nipah",
                "medicine_mentioned": "none",
                "danger_symptoms": [],
            }
        )
        assert result.level == "RED"
        assert "nipah_outbreak" in result.categories
    finally:
        # Restore default knowledge state after test
        monkeypatch.undo()
        health_issues.reload_knowledge()


# ── Security & Input-Validation Guards ──────────────────────────────────────


def test_stt_sanitize_filename_strips_traversal():
    """Path traversal and unsafe chars are stripped from uploaded audio filenames."""
    assert stt._sanitize_filename("../../etc/passwd\x00.wav") == "passwd_.wav"
    assert "/" not in stt._sanitize_filename("a/b/c.webm")
    assert stt._sanitize_filename("") == "audio.wav"


def test_extraction_numeric_bounds_reject_invalid_values():
    """Out-of-range ages/days fail Pydantic validation instead of slipping into rules."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        extract.HealthExtraction(age=-5)
    with pytest.raises(ValidationError):
        extract.HealthExtraction(symptom_days=99999)
    with pytest.raises(ValidationError):
        extract.HealthExtraction(household_sick_count=-1)


def test_rules_classify_ignores_booleans_and_bad_types():
    """Malformed numeric types in extracted dict never crash classify()."""
    result = rules.classify(
        {
            "age": True,
            "symptom_days": "not-a-number",
            "household_sick_count": -3,
            "symptoms": ["fever"],
            "primary_complaint": "fever",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        }
    )
    assert result.level == "GREEN"
    assert result.score == 0
