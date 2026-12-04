"""
Central configuration and shared environment/language helpers for the feattle-in backend.
All tuneable constants live here so they can be changed without touching logic.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (or backend/) when running locally outside Docker.
_BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(_BACKEND_DIR.parent / ".env", override=False)
load_dotenv(_BACKEND_DIR / ".env", override=False)

# ── Sarvam AI ────────────────────────────────────────────────────────────────
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "")

# STT
STT_MODEL = os.getenv("STT_MODEL", "saaras:v4")
STT_MODE = "transcribe"  # transcribe | translate | verbatim | translit | codemix

# LLM (extraction only – never risk classification)
LLM_MODEL = os.getenv("LLM_MODEL", "sarvam-105b")

# TTS – bulbul:v4-flash chosen for lower latency + better Telugu naturalness
TTS_MODEL = os.getenv("TTS_MODEL", "bulbul:v4-flash")
# Note: bulbul:v4-flash uses persona IDs like "simran_en_customer" (empty = model default)
TTS_SPEAKER = os.getenv("TTS_SPEAKER", "")

# ── Rules Engine Thresholds ──────────────────────────────────────────────────
# Thresholds are illustrative. Verify against WHO / Indian health guidance and cite the source in the UI.
RULES_CONFIG = {
    "symptom_days_threshold": 3,     # >= this many days unwell: +2
    "symptom_days_points": 2,

    "household_sick_threshold": 2,   # >= this many sick at home: +2
    "household_sick_points": 2,

    "age_threshold": 60,             # >= this age: +1
    "age_points": 1,
    "age_high_threshold": 75,        # >= this age: +2 (replaces age_points)
    "age_high_points": 2,

    "risky_medicine": ["leftover_pill", "injection"],  # +2 each
    "medicine_points": 2,

    "escalation_points": 2,          # +2 per matched moderate clinical warning from health_issues.py

    # Full domain-organized danger signs across all 11 health domains live in
    # health_issues.py; extra custom danger phrases added here are also checked
    # as instant RED.
    "danger_symptoms": ["bleeding"],

    # Subset of danger signs requiring immediate hospital / 108 care (emergency tier)
    "emergency_dangers": [
        "severe chest pain", "chest tightness", "chest pain spreading to arm or jaw", "chest pain",
        "heart palpitations with fainting", "irregular heartbeat with dizziness",
        "breathing difficulty", "breathlessness", "bluish lips or face", "choking",
        "seizure", "unconsciousness", "unable to wake up", "confusion", "fainting",
        "slurred speech", "face drooping", "numbness on one side", "weakness on one side",
        "sudden severe headache", "sudden vision loss", "sudden inability to walk",
        "very low blood sugar", "sweating and shaking with confusion", "fruity breath with confusion",
        "fever with stiff neck", "snake bite", "scorpion sting", "swallowed poison or chemical",
        "swelling of face or throat", "tongue swelling", "difficulty breathing after food or medicine",
        "blood in vomit", "black tarry stool", "fall with head injury", "heavy bleeding from wound",
        "bleeding that won't stop", "severe burn", "bone visible through skin", "heat stroke",
    ],

    # Score bands
    "green_max": 1,   # 0-1
    "yellow_max": 3,  # 2-3
    # 4+ or any danger symptom → RED
}

# ── App & Security ───────────────────────────────────────────────────────────
SUPPORTED_LANGUAGES = {"en", "hi", "te"}


def env_flag(name: str, default: bool = False) -> bool:
    """Return boolean truthiness of an environment flag."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes")


def get_api_key() -> str:
    """Return live SARVAM_API_KEY from environment or loaded config default."""
    if "SARVAM_API_KEY" in os.environ:
        return os.environ["SARVAM_API_KEY"]
    return SARVAM_API_KEY


def normalize_language(language: str | None) -> str:
    """Normalize language codes like 'te-IN' or 'hi_IN' to 'en', 'hi', or 'te'."""
    if not language:
        return "en"
    short = str(language).strip().lower().replace("_", "-").split("-", 1)[0]
    return short if short in SUPPORTED_LANGUAGES else "en"


DEMO_MODE = env_flag("DEMO_MODE", False)
SARVAM_TIMEOUT_SECONDS = float(os.getenv("SARVAM_TIMEOUT_SECONDS", "30"))
FAMILY_LANGUAGE = os.getenv("FAMILY_LANGUAGE", "").strip().lower()  # "" = match elder language

# Comma-separated allowed CORS origins (defaults cover Docker, Vite, and local dev)
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
]

for _vercel_host in (
    os.getenv("VERCEL_URL", ""),
    os.getenv("VERCEL_PROJECT_PRODUCTION_URL", ""),
):
    _host = _vercel_host.strip()
    if _host:
        _origin = f"https://{_host}"
        if _origin not in ALLOWED_ORIGINS:
            ALLOWED_ORIGINS.append(_origin)

MAX_AUDIO_BYTES = int(os.getenv("MAX_AUDIO_BYTES", str(10 * 1024 * 1024)))  # 10 MB
RATE_LIMIT_RPM = int(os.getenv("RATE_LIMIT_RPM", "60"))  # per client IP on /api/checkin
