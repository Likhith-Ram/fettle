"""
Integration tests for the FastAPI endpoints in main.py.
All tests run offline without external Sarvam network calls.
"""

import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure the backend package is importable when running from the tests/ dir.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main  # noqa: E402

client = TestClient(main.app)

EXPECTED_CATEGORY_IDS = {
    "fever_vector",
    "respiratory",
    "gastrointestinal",
    "cardiac",
    "neurological",
    "metabolic_endocrine",
    "urinary_renal",
    "musculoskeletal_trauma",
    "skin_allergic",
    "ent_eye_oral",
    "bites_toxic",
}

FORBIDDEN_ELDER_WORDS = {
    "red", "yellow", "green", "warning", "alert", "danger",
    "emergency", "critical", "severe", "alarming",
}


@pytest.fixture(autouse=True)
def _no_network_tts(monkeypatch):
    """Ensure API tests never make live network calls to Sarvam TTS."""
    monkeypatch.setenv("MOCK_TTS", "1")
    monkeypatch.setenv("DEMO_MODE", "0")
    main._RATE_BUCKETS.clear()


def _assert_calm_elder_text(text: str) -> None:
    assert text
    assert "!" not in text
    lower = text.lower()
    for word in FORBIDDEN_ELDER_WORDS:
        assert re.search(rf"\b{re.escape(word)}\b", lower) is None


def test_root_returns_200_ok():
    """GET / returns 200 and service status ok."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "health-checkin"}


def test_get_categories_returns_all_11_categories():
    """GET /api/categories returns all 11 discrete health categories."""
    response = client.get("/api/categories")
    assert response.status_code == 200
    categories = response.json()
    assert isinstance(categories, list)
    assert len(categories) == 11

    returned_ids = {item["id"] for item in categories}
    assert returned_ids == EXPECTED_CATEGORY_IDS
    for item in categories:
        assert item["name"]
        assert isinstance(item["common_conditions"], list)
        assert item["danger_count"] >= 1
        assert "escalation_count" in item


def test_get_scenarios_returns_core_and_health_issue_scenarios():
    """GET /api/scenarios includes both core and non-fever health_issues scenarios."""
    response = client.get("/api/scenarios")
    assert response.status_code == 200
    scenarios = response.json()
    assert isinstance(scenarios, list)

    groups = {s["group"] for s in scenarios}
    ids = {s["id"] for s in scenarios}
    assert "core" in groups
    assert "health_issues" in groups
    assert {"green", "yellow", "red"}.issubset(ids)
    assert {
        "respiratory_cough",
        "gi_jaundice",
        "cardiac_chest",
        "stroke_neuro",
        "diabetic_sugar",
        "urinary_uti",
        "bite_emergency",
        "mild_cold",
    }.issubset(ids)


def test_checkin_json_core_and_health_issue_scenarios():
    """POST /api/checkin accepts JSON payloads and returns calm elder text + family card."""
    green_resp = client.post("/api/checkin", json={"scenario_id": "green"})
    assert green_resp.status_code == 200
    green_body = green_resp.json()
    assert green_body["risk"]["level"] == "GREEN"
    assert green_body["risk"]["score"] == 1
    assert "fever_vector" in green_body["risk"]["categories"]
    _assert_calm_elder_text(green_body["elder_text"])
    assert len(green_body["family_card"]["doctor_questions"]) == 2
    assert (
        green_body["family_card"]["disclaimer"]
        == "This is a guide, not a diagnosis. Please see a doctor."
    )

    cardiac_resp = client.post("/api/checkin", json={"scenario_id": "cardiac_chest"})
    assert cardiac_resp.status_code == 200
    cardiac_body = cardiac_resp.json()
    assert cardiac_body["risk"]["level"] == "RED"
    assert "cardiac" in cardiac_body["risk"]["categories"]
    assert any("danger symptom:" in r for r in cardiac_body["risk"]["reasons"])
    _assert_calm_elder_text(cardiac_body["elder_text"])

    mild_resp = client.post("/api/checkin", json={"scenario_id": "mild_cold"})
    assert mild_resp.status_code == 200
    mild_body = mild_resp.json()
    assert mild_body["risk"]["level"] == "GREEN"
    assert "respiratory" in mild_body["risk"]["categories"]


def test_checkin_formdata_red_and_gi_jaundice():
    """POST /api/checkin accepts FormData payloads for core and health-issue scenarios."""
    red_resp = client.post("/api/checkin", data={"scenario_id": "red", "language": "te"})
    assert red_resp.status_code == 200
    red_body = red_resp.json()
    assert red_body["language"] == "te"
    assert red_body["risk"]["level"] == "RED"
    assert red_body["risk"]["score"] == 5
    assert "fever_vector" in red_body["risk"]["categories"]
    _assert_calm_elder_text(red_body["elder_text"])
    assert len(red_body["family_card"]["doctor_questions"]) == 2

    gi_resp = client.post("/api/checkin", data={"scenario_id": "gi_jaundice"})
    assert gi_resp.status_code == 200
    gi_body = gi_resp.json()
    assert gi_body["risk"]["level"] == "RED"
    assert "gastrointestinal" in gi_body["risk"]["categories"]
    assert (
        "clinical warning: yellow eyes or skin (jaundice)"
        in gi_body["risk"]["reasons"]
    )


def test_checkin_audio_mock_pipeline(monkeypatch):
    """POST /api/checkin processes uploaded audio cleanly through STT -> Extract -> Rules -> Reply."""
    monkeypatch.setenv("MOCK_STT", "1")
    monkeypatch.setenv("MOCK_EXTRACT", "1")
    monkeypatch.setenv("MOCK_TTS", "1")

    resp = client.post(
        "/api/checkin",
        files={"audio": ("sample.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
        data={"language": "en"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "fever" in body["transcript"].lower()
    # Canned mock STT has age 65 (+1), 3 days (+2), 2 household (+2), leftover (+2) -> score 7 -> RED
    assert body["risk"]["level"] == "RED"
    assert body["risk"]["score"] == 7
    assert "fever_vector" in body["risk"]["categories"]
    _assert_calm_elder_text(body["elder_text"])
    assert len(body["family_card"]["doctor_questions"]) == 2


def test_checkin_audio_failure_returns_yellow_never_green(monkeypatch):
    """Unusable STT or extraction failure must ALWAYS return YELLOW, never GREEN."""
    monkeypatch.setenv("MOCK_STT", "0")
    monkeypatch.setenv("SARVAM_API_KEY", "")  # triggers safe STT failure

    resp = client.post(
        "/api/checkin",
        files={"audio": ("bad.wav", b"dummy", "audio/wav")},
        data={"language": "hi"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk"]["level"] == "YELLOW"
    assert body["language"] == "hi"
    _assert_calm_elder_text(body["elder_text"])
    assert body["family_card"]["level"] == "YELLOW"


def test_checkin_unrecognized_unknown_issue_returns_yellow(monkeypatch):
    """Unknown complaint that matches zero taxonomy domains never returns false GREEN."""

    async def fake_stt(audio_bytes: bytes, filename: str = "audio.wav"):
        return {
            "transcript": "I have strange spots from a brand new mystery bug",
            "language": "en",
        }

    async def fake_extract(transcript: str):
        return (
            {
                "age": 40,
                "symptom_days": 1,
                "household_sick_count": 0,
                "symptoms": ["mysterious purple aura"],
                "primary_complaint": "unknown illness",
                "medicine_mentioned": "none",
                "danger_symptoms": [],
            },
            True,
            None,
        )

    monkeypatch.setattr(main, "transcribe_audio", fake_stt)
    monkeypatch.setattr(main, "extract_health_data_with_status", fake_extract)

    resp = client.post(
        "/api/checkin",
        files={"audio": ("mystery.webm", b"1234", "audio/webm")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk"]["categories"] == ["general"]
    assert body["risk"]["level"] == "YELLOW"
    _assert_calm_elder_text(body["elder_text"])


def test_checkin_demo_mode_avoids_network_on_audio(monkeypatch):
    """When DEMO_MODE=1, uploaded audio returns a cached response without hitting Sarvam."""
    monkeypatch.setenv("DEMO_MODE", "1")
    resp = client.post(
        "/api/checkin",
        files={"audio": ("demo.webm", b"abc", "audio/webm")},
        data={"language": "te"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["elder_audio"] is None
    assert body["language"] == "te"
    assert body["risk"]["level"] in {"GREEN", "YELLOW", "RED"}
    _assert_calm_elder_text(body["elder_text"])


def test_checkin_unknown_scenario_returns_404():
    """POST /api/checkin returns 404 when scenario_id does not exist."""
    json_resp = client.post("/api/checkin", json={"scenario_id": "does_not_exist"})
    assert json_resp.status_code == 404
    assert "error" in json_resp.json()

    form_resp = client.post("/api/checkin", data={"scenario_id": "does_not_exist"})
    assert form_resp.status_code == 404
    assert "error" in form_resp.json()


def test_checkin_empty_request_returns_400():
    """POST /api/checkin returns 400 when neither audio nor scenario_id is provided."""
    empty_resp = client.post("/api/checkin")
    assert empty_resp.status_code == 400
    assert "error" in empty_resp.json()

    empty_json_resp = client.post("/api/checkin", json={})
    assert empty_json_resp.status_code == 400
    assert "error" in empty_json_resp.json()


def test_checkin_oversized_audio_returns_413(monkeypatch):
    """Uploading audio larger than MAX_AUDIO_BYTES returns 413 cleanly."""
    monkeypatch.setattr(main, "MAX_AUDIO_BYTES", 64)
    resp = client.post(
        "/api/checkin",
        files={"audio": ("big.webm", b"x" * 100, "audio/webm")},
    )
    assert resp.status_code == 413
    assert "too large" in resp.json()["error"].lower()


def test_checkin_oversized_json_returns_413(monkeypatch):
    """Oversized JSON payload is rejected before parsing with 413."""
    monkeypatch.setattr(main, "_MAX_JSON_BYTES", 32)
    resp = client.post(
        "/api/checkin",
        json={"scenario_id": "green", "extra": "a" * 100},
    )
    assert resp.status_code == 413


def test_checkin_rate_limit_returns_429(monkeypatch):
    """Requests exceeding RATE_LIMIT_RPM receive 429 with Retry-After."""
    monkeypatch.setenv("RATE_LIMIT_RPM", "2")
    assert client.post("/api/checkin", json={"scenario_id": "green"}).status_code == 200
    assert client.post("/api/checkin", json={"scenario_id": "green"}).status_code == 200
    limited = client.post("/api/checkin", json={"scenario_id": "green"})
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After") == "60"
