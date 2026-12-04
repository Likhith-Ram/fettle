"""
Golden transcript & safety-fix tests covering:
  - RED vs emergency split (108/hospital vs same-day doctor)
  - Severity-sorted reasons (danger signs never dropped by [:3])
  - Honest elder wording (never falsely claims notification was sent)
  - Extraction negation, weeks/months/today durations, third-party age
  - Age 75+ tier, FAMILY_LANGUAGE override, DEMO_MODE hash matching, timeouts
"""
from __future__ import annotations

import asyncio
import hashlib
import os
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
import lexicon
import main
import rules
import stt
import templates


# ─── 1. RED vs Emergency split & severity-sorted reasons ──────────────────────

def test_emergency_flag_and_distinct_messaging():
    """Danger symptom sets emergency=True and triggers hospital/108 messaging, while plain RED does not."""
    plain_red = rules.classify({
        "age": 80,
        "symptom_days": 4,
        "household_sick_count": 0,
        "symptoms": ["fever"],
        "primary_complaint": "fever",
        "medicine_mentioned": "leftover_pill",
        "danger_symptoms": [],
    })
    assert plain_red.level == "RED"
    assert plain_red.emergency is False

    emergency_red = rules.classify({
        "age": 65,
        "symptom_days": 1,
        "household_sick_count": 0,
        "symptoms": ["chest pain spreading to arm"],
        "primary_complaint": "chest pain spreading to arm",
        "medicine_mentioned": "none",
        "danger_symptoms": [],
    })
    assert emergency_red.level == "RED"
    assert emergency_red.emergency is True

    plain_elder = templates.get_elder_suggestion("red", "en")
    assert "everything will be fine" not in plain_elder.lower()
    assert "108" not in plain_elder

    emerg_elder = templates.get_elder_suggestion("emergency", "en")
    assert "108" in emerg_elder
    assert "hospital" in emerg_elder.lower()

    emerg_card = templates.get_family_card(
        "emergency", emergency_red.score, emergency_red.reasons,
        emergency_red.not_stated, emergency_red.categories, "en",
    )
    assert emerg_card["level"] == "RED"
    assert "108" in emerg_card["headline"]
    assert any("108" in step for step in emerg_card["what_to_do"])


def test_reasons_sorted_by_severity_before_top3_slice():
    """80yo with 4 days, 2 sick at home, leftover pill, AND danger symptom must keep danger in top 3."""
    res = rules.classify({
        "age": 80,
        "symptom_days": 4,
        "household_sick_count": 2,
        "symptoms": ["severe chest pain"],
        "primary_complaint": "severe chest pain",
        "medicine_mentioned": "leftover_pill",
        "danger_symptoms": ["severe chest pain"],
    })
    card = templates.get_family_card(
        "emergency", res.score, res.reasons, res.not_stated, res.categories, "en"
    )
    assert any(r.startswith("danger symptom:") for r in card["reasons"])
    assert any(r.startswith("mentioned ") for r in card["reasons"])


def test_age_75_plus_tier():
    """Age 75+ adds +2 (YELLOW) while age 60-74 adds +1 (GREEN)."""
    r65 = rules.classify({"age": 65, "symptom_days": 1, "symptoms": ["fever"]})
    r75 = rules.classify({"age": 75, "symptom_days": 1, "symptoms": ["fever"]})
    assert r65.score == 1 and r65.level == "GREEN"
    assert r75.score == 2 and r75.level == "YELLOW"


# ─── 2. Honest elder wording (never falsely promises notification sent) ───────

def test_elder_wording_honest_about_family_notification():
    """Elder text never falsely states 'I have informed your family' or promises unverified alerts."""
    for tier in ("green", "yellow", "red", "emergency", "crisis"):
        for lang in ("en", "hi", "te"):
            msg = templates.get_elder_suggestion(tier, lang)
            assert "informed your family" not in msg.lower()
            assert "everything will be fine" not in msg.lower()


# ─── 3. Golden transcripts: negation, weeks, third-party age (EN/HI/TE) ───────

GOLDEN_TRANSCRIPTS = [
    # (transcript, expected_level, expected_emergency)
    ("I am 65 years old. I have mild fever since this morning.", "GREEN", False),
    ("I am 62 years old with mild cold for 1 day, no chest pain.", "GREEN", False),
    ("I have fever for a week and I am 64 years old.", "YELLOW", False),
    ("I have cough for 2 weeks.", "YELLOW", False),
    ("I have body ache for a month.", "YELLOW", False),
    ("My wife is 65 years old. I have mild fever for 1 day.", "GREEN", False),
    ("I am 78 years old with mild cough today.", "YELLOW", False),
    ("I have had fever for 4 days and took a leftover tablet.", "RED", False),
    ("I have severe chest pain and sweating.", "RED", True),
    ("I have breathing difficulty since morning.", "RED", True),
    ("I am 60 years old, no fever and no breathing difficulty, just mild headache today.", "GREEN", False),
    ("I have slurred speech and weakness on one side.", "RED", True),
    ("Snake bite on my leg just now.", "RED", True),
    ("Two others at home are sick and I have cough for 3 days.", "RED", False),
    # Hindi golden cases
    ("मेरी उम्र 65 साल है। आज सुबह से हल्का बुखार है।", "GREEN", False),
    ("मुझे हफ्ते भर से बुखार है।", "YELLOW", False),
    ("मेरी उम्र 68 साल है। तीन दिन से बुखार और खांसी है।", "YELLOW", False),
    ("मुझे सांस लेने में तकलीफ हो रही है।", "RED", True),
    ("मेरी उम्र 65 साल है, सीने में दर्द नहीं है, आज सिरदर्द है।", "GREEN", False),
    ("सांप ने काटा है।", "RED", True),
    # Telugu golden cases
    ("నా వయసు 65 సంవత్సరాలు. ఈరోజు తేలికపాటి జ్వరం ఉంది.", "GREEN", False),
    ("వారం రోజులు నుండి జ్వరం ఉంది.", "YELLOW", False),
    ("నా వయసు ఎనభై సంవత్సరాలు, నాలుగు రోజులు జ్వరం, పాత మాత్ర వేసుకున్నాను.", "RED", False),
    ("నాకు ఊపిరి ఆడటం లేదు.", "RED", True),
    ("పాము కరిచింది.", "RED", True),
]


@pytest.mark.parametrize("transcript,expected_level,expected_emergency", GOLDEN_TRANSCRIPTS)
def test_golden_transcripts_mock_pipeline(monkeypatch, transcript, expected_level, expected_emergency):
    """Golden multilingual transcripts produce expected triage level and emergency flag."""
    monkeypatch.setenv("MOCK_EXTRACT", "1")
    extracted, ok, _ = asyncio.run(extract.extract_health_data_with_status(transcript))
    assert ok is True
    res = rules.classify(extracted)
    assert res.level == expected_level, f"For {transcript!r}: got {res}, extracted={extracted}"
    assert res.emergency is expected_emergency, f"For {transcript!r}: emergency={res.emergency}"


# ─── 4. API integration: FAMILY_LANGUAGE, DEMO_MODE hash, timeouts ────────────

def test_family_language_override_in_api():
    """Passing family_language='en' keeps elder_text in Telugu while family_card is English."""
    client = TestClient(main.app)
    resp = client.post(
        "/api/checkin",
        json={"scenario_id": "yellow", "language": "te", "family_language": "en"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "డాక్టర్" in body["elder_text"]
    assert "Schedule a doctor visit" in body["family_card"]["what_to_do"][0]


def test_demo_mode_matches_demo_audio_by_hash(monkeypatch):
    """In DEMO_MODE=1, uploading English.wav returns its matched GREEN scenario & demo_mode=True."""
    monkeypatch.setenv("DEMO_MODE", "1")
    english_wav = BACKEND_DIR.parent / "demo_audio" / "English.wav"
    if not english_wav.exists():
        pytest.skip("demo_audio/English.wav not present")

    client = TestClient(main.app)
    with open(english_wav, "rb") as fh:
        resp = client.post(
            "/api/checkin",
            files={"audio": ("English.wav", fh, "audio/wav")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["demo_mode"] is True
    assert body["risk"]["level"] == "GREEN"
    assert body["language"] == "en"


def test_stt_timeout_routes_to_safe_error(monkeypatch):
    """If Sarvam STT hangs past SARVAM_TIMEOUT_SECONDS, transcribe_audio returns safe error."""
    monkeypatch.delenv("MOCK_STT", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")

    async def _raise_timeout(coro, timeout=None):
        coro.close()
        raise asyncio.TimeoutError()

    with patch("stt.asyncio.wait_for", side_effect=_raise_timeout):
        res = asyncio.run(stt.transcribe_audio(b"fake-wav-bytes", filename="test.wav"))
    assert "error" in res
    assert res["transcript"] == ""


# ─── 5. Red-flag matching, emergency_dangers split, safety net & reload ───────

@pytest.mark.parametrize("symptoms", [
    ["chest pain"],
    ["fall"],
    ["breathlessness"],
    ["trouble breathing"],
    ["dizziness"],
    ["fever", "stiff neck"],
    ["chest pain", "sweating"],
])
def test_red_flags_never_green_for_elder(symptoms):
    """Plain red flags & attention keywords never produce GREEN for elders."""
    r = rules.classify({
        "age": 70,
        "symptoms": symptoms,
        "primary_complaint": symptoms[0],
        "symptom_days": 1,
        "household_sick_count": 0,
        "medicine_mentioned": "none",
        "danger_symptoms": [],
    })
    assert r.level != "GREEN", (symptoms, r)


def test_all_json_danger_aliases_produce_red():
    """Self-consistency: every canonical danger and alias in health_categories.json triggers RED."""
    for cat in health_issues.HEALTH_CATEGORIES:
        for canonical, aliases in cat.danger_symptoms.items():
            for phrase in [canonical, *aliases]:
                r = rules.classify({
                    "age": 30,
                    "symptoms": [phrase],
                    "primary_complaint": phrase,
                    "symptom_days": 1,
                    "household_sick_count": 0,
                    "medicine_mentioned": "none",
                    "danger_symptoms": [],
                })
                assert r.level == "RED", f"{cat.id} danger alias {phrase!r} scored {r.level}"


def test_emergency_dangers_vs_same_day_red():
    """Dog bite / repeated vomiting are same-day RED (emergency=False); stroke/chest pain are emergency=True."""
    dog_bite = rules.classify({"symptoms": ["dog bite"], "primary_complaint": "dog bite"})
    assert dog_bite.level == "RED"
    assert dog_bite.emergency is False

    vomiting = rules.classify({"symptoms": ["repeated vomiting"], "primary_complaint": "repeated vomiting"})
    assert vomiting.level == "RED"
    assert vomiting.emergency is False

    stroke = rules.classify({"symptoms": ["slurred speech"], "primary_complaint": "slurred speech"})
    assert stroke.level == "RED"
    assert stroke.emergency is True


@pytest.mark.parametrize("transcript,expected_level,expected_emergency", [
    ("Chest is paining since morning.", "RED", True),
    ("I fell in the bathroom today.", "YELLOW", False),
    ("I am feeling breathless right now.", "RED", True),
    ("I have fever and can't bend my neck.", "RED", True),
    ("My temperature is 39.5 C with fever.", "RED", False),
    ("I have 104 fever since today morning.", "RED", False),
    ("I feel heat stroke after walking in the sun.", "RED", True),
])
def test_messy_phrasing_and_temperature_golden(monkeypatch, transcript, expected_level, expected_emergency):
    monkeypatch.setenv("MOCK_EXTRACT", "1")
    extracted, ok, _ = asyncio.run(extract.extract_health_data_with_status(transcript))
    assert ok is True
    res = rules.classify(extracted)
    assert res.level == expected_level, (transcript, extracted, res)
    assert res.emergency is expected_emergency, (transcript, extracted, res)


def test_transcript_safety_net_catches_missed_llm_danger(monkeypatch):
    """Even if LLM misses explicit Telugu/Hindi/English chest pain, raw transcript net escalates to RED."""
    monkeypatch.setenv("MOCK_STT", "0")
    monkeypatch.setenv("SARVAM_API_KEY", "fake")
    with patch("main.transcribe_audio", new=AsyncMock(return_value={
        "transcript": "నాకు ఛాతీ నొప్పిగా ఉంది",
        "language": "te",
    })), patch("main.extract_health_data_with_status", new=AsyncMock(return_value=(
        {"age": 65, "symptom_days": 1, "household_sick_count": 0, "symptoms": ["mild discomfort"],
         "primary_complaint": "mild discomfort", "medicine_mentioned": "none", "danger_symptoms": []},
        True,
        None,
    ))), patch("main.synthesize_speech", new=AsyncMock(return_value=None)):
        client = TestClient(main.app)
        resp = client.post(
            "/api/checkin",
            files={"audio": ("te.wav", b"RIFF0000", "audio/wav")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk"]["level"] == "RED"
    assert body["risk"]["emergency"] is True


def test_crisis_speech_handled_supportively():
    """Hopelessness/self-harm speech routes to Tele-MANAS 14416 instead of 'could not hear clearly'."""
    with patch("main.transcribe_audio", new=AsyncMock(return_value={
        "transcript": "I don't want to live anymore, I want to die",
        "language": "en",
    })), patch("main.synthesize_speech", new=AsyncMock(return_value=None)):
        client = TestClient(main.app)
        resp = client.post(
            "/api/checkin",
            files={"audio": ("crisis.wav", b"RIFF0000", "audio/wav")},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk"]["level"] == "RED"
    assert "14416" in body["elder_text"]
    assert "14416" in " ".join(body["family_card"]["what_to_do"])


def test_reload_knowledge_keeps_previous_on_corrupt_json(monkeypatch):
    """Corrupt JSON reload logs and preserves existing taxonomy instead of crashing with 500."""
    before_count = len(health_issues.HEALTH_CATEGORIES)
    assert before_count >= 11
    with patch("health_issues._load_categories_from_json", side_effect=ValueError("bad json")):
        health_issues.reload_knowledge()
    assert len(health_issues.HEALTH_CATEGORIES) == before_count


def test_checkin_security_headers_no_store():
    """Check-in responses must set Cache-Control: no-store and X-Content-Type-Options: nosniff."""
    client = TestClient(main.app)
    resp = client.post("/api/checkin", json={"scenario_id": "green", "language": "en"})
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    assert resp.headers.get("x-content-type-options") == "nosniff"


def test_multiword_negation_in_lexicon():
    """Multi-word English/Hindi/Telugu negation does not false-trigger danger symptoms."""
    assert lexicon.scan_transcript_safety_net("I have neither chest pain nor fever.")["danger_symptoms"] == []
    assert lexicon.scan_transcript_safety_net("నాకు ఛాతీ నొప్పి ఏమీ లేదు")["danger_symptoms"] == []
    assert lexicon.scan_transcript_safety_net("सीने में दर्द बिल्कुल नहीं है")["danger_symptoms"] == []



def test_indic_suffix_negation_and_positive_reassertion_in_lexicon():
    """Telugu suffix negation suppresses danger while repeat positive symptom still triggers."""
    assert lexicon.scan_transcript_safety_net("నాకు ఛాతీ నొప్పిగా లేదు")["danger_symptoms"] == []
    assert "chest pain" in lexicon.scan_transcript_safety_net(
        "I had no chest pain yesterday, now I have chest pain"
    )["danger_symptoms"]
    assert lexicon.scan_transcript_safety_net(
        "Can I take paracetamol for fever?"
    )["medicine_requested"] is True


def test_stt_omitted_language_returns_unknown_and_honors_fallback(monkeypatch):
    """When Sarvam STT omits language_code, transcribe_audio returns 'unknown' and API uses fallback."""
    monkeypatch.delenv("MOCK_STT", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setenv("MOCK_EXTRACT", "1")
    monkeypatch.setenv("MOCK_TTS", "1")

    with patch("stt._call_sarvam_stt", return_value={"transcript": "मेरी उम्र 68 साल है, तीन दिन से बुखार है।"}):
        stt_res = asyncio.run(stt.transcribe_audio(b"RIFF0000", filename="hi.wav"))
    assert stt_res["language"] == "unknown"

    with patch("main.transcribe_audio", new=AsyncMock(return_value=stt_res)):
        client = TestClient(main.app)
        resp = client.post(
            "/api/checkin",
            files={"audio": ("hi.wav", b"RIFF0000", "audio/wav")},
            data={"language": "hi"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["language"] == "hi"
    assert any("\u0900" <= ch <= "\u097F" for ch in body["elder_text"])


def test_extraction_failure_with_safety_net_never_returns_green(monkeypatch):
    """If extraction LLM fails even when safety net matches mild symptoms, never classify GREEN."""
    monkeypatch.setenv("MOCK_TTS", "1")

    with patch("main.transcribe_audio", new=AsyncMock(return_value={
        "transcript": "I have mild fever since yesterday",
        "language": "en",
    })), patch("main.extract_health_data_with_status", new=AsyncMock(return_value=(
        dict(extract.SAFE_DEFAULTS),
        False,
        "Extraction timed out",
    ))):
        client = TestClient(main.app)
        resp = client.post(
            "/api/checkin",
            files={"audio": ("fail.wav", b"RIFF0000", "audio/wav")},
            data={"language": "en"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk"]["level"] == "YELLOW"
    assert "fever_vector" in body["risk"]["categories"]
