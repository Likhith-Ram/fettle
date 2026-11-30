"""
Voice Health Check-In — FastAPI entry point.

Covers all elder/family health domains (fever, respiratory, stomach/liver,
heart/BP, neurological/stroke, diabetes/hydration, urinary, injuries/falls,
skin/allergic, ENT/eye/dental, and bites/poisoning), plus custom JSON alerts.
"""
from __future__ import annotations

import hashlib
import os
import time
from collections import deque
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.datastructures import UploadFile as StarletteUploadFile

from config import ALLOWED_ORIGINS, DEMO_MODE, FAMILY_LANGUAGE, MAX_AUDIO_BYTES, RATE_LIMIT_RPM
from extract import SAFE_DEFAULTS, extract_health_data_with_status
from health_issues import list_all_categories, match_categories
from lexicon import scan_transcript_safety_net
from notify import format_family_notification, notify_family
from rules import classify
from stt import transcribe_audio
from templates import get_elder_suggestion, get_family_card, normalize_language
from tts import synthesize_speech

app = FastAPI(
    title="Voice Health Check-In API",
    version="0.3.0",
    description=(
        "Voice-first health check-in API covering fever, respiratory, "
        "gastrointestinal, cardiac, neurological, metabolic, urinary, trauma, "
        "skin/allergic, ENT/eye/oral, and bite/poisoning domains for Indian elders."
    ),
)

# Restrict CORS to configured frontend/dev origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    if request.url.path.startswith("/api/checkin"):
        response.headers["Cache-Control"] = "no-store"
    return response

_MAX_JSON_BYTES = 16 * 1024
_RATE_WINDOW_SECONDS = 60.0
_RATE_BUCKETS: dict[str, deque[float]] = {}


def _get_rate_limit_rpm() -> int:
    env_val = os.getenv("RATE_LIMIT_RPM")
    if env_val is not None:
        try:
            return max(0, int(env_val))
        except ValueError:
            return RATE_LIMIT_RPM
    return RATE_LIMIT_RPM


def _check_rate_limit(request: Request) -> bool:
    """Return True if request is within per-IP RPM limit, False if throttled."""
    limit = _get_rate_limit_rpm()
    if limit <= 0:
        return True

    client_ip = (
        request.client.host if request.client and request.client.host else "unknown"
    )
    now = time.monotonic()
    cutoff = now - _RATE_WINDOW_SECONDS

    # Prevent unbounded dict growth if many distinct IPs connect
    if len(_RATE_BUCKETS) > 1024 and client_ip not in _RATE_BUCKETS:
        stale = [k for k, q in _RATE_BUCKETS.items() if not q or q[-1] < cutoff]
        for k in stale:
            _RATE_BUCKETS.pop(k, None)
        if len(_RATE_BUCKETS) > 1024:
            _RATE_BUCKETS.clear()

    bucket = _RATE_BUCKETS.setdefault(client_ip, deque())
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


def _is_demo_mode() -> bool:
    """Evaluate DEMO_MODE dynamically so tests can override via env vars."""
    env_val = os.getenv("DEMO_MODE")
    if env_val is not None:
        return env_val.strip().lower() in ("1", "true", "yes")
    return DEMO_MODE


# ── Demo scenarios ───────────────────────────────────────────────────────────

DEMO_SCENARIOS = [
    # ── Core scoring scenarios ──
    {
        "id": "green",
        "group": "core",
        "label": "GREEN – mild, 1 day",
        "description": "65-year-old, unwell 1 day, no medicine",
        "sample_transcript": (
            "I am 65 years old, I have had mild fever for 1 day "
            "and have not taken any medicine."
        ),
        "extracted": {
            "age": 65,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["fever"],
            "primary_complaint": "fever",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "yellow",
        "group": "core",
        "label": "YELLOW – moderate, 3 days",
        "description": "62-year-old, unwell 3 days",
        "sample_transcript": (
            "I am 62 years old. I have had fever and body ache for 3 days "
            "and have not taken any medicine."
        ),
        "extracted": {
            "age": 62,
            "symptom_days": 3,
            "household_sick_count": 0,
            "symptoms": ["fever", "body ache"],
            "primary_complaint": "fever",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "red",
        "group": "core",
        "label": "RED – high risk, leftover tablet",
        "description": "65-year-old, unwell 4 days, took leftover tablet",
        "sample_transcript": (
            "I am 65 years old. I have had fever for 4 days "
            "and took a leftover tablet I had at home."
        ),
        "extracted": {
            "age": 65,
            "symptom_days": 4,
            "household_sick_count": 0,
            "symptoms": ["fever"],
            "primary_complaint": "fever",
            "medicine_mentioned": "leftover_pill",
            "danger_symptoms": [],
        },
    },
    # ── Discrete non-fever health-issue scenarios ──
    {
        "id": "respiratory_cough",
        "group": "health_issues",
        "label": "Respiratory – elder cough & phlegm (4 days)",
        "description": "68-year-old with cough, chest congestion, and phlegm for 4 days",
        "extracted": {
            "age": 68,
            "symptom_days": 4,
            "household_sick_count": 0,
            "symptoms": ["cough", "chest congestion", "phlegm"],
            "primary_complaint": "cough",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "gi_jaundice",
        "group": "health_issues",
        "label": "GI / Liver – stomach pain, vomiting & yellow eyes",
        "description": "64-year-old with stomach pain, vomiting, and yellow eyes for 3 days",
        "extracted": {
            "age": 64,
            "symptom_days": 3,
            "household_sick_count": 0,
            "symptoms": ["stomach pain", "vomiting", "yellow eyes"],
            "primary_complaint": "stomach pain",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "cardiac_chest",
        "group": "health_issues",
        "label": "Cardiac – chest tightness spreading to arm",
        "description": "62-year-old with chest tightness spreading to left arm (instant RED)",
        "extracted": {
            "age": 62,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["chest tightness", "pain spreading to left arm"],
            "primary_complaint": "chest pain",
            "medicine_mentioned": "none",
            "danger_symptoms": ["chest tightness", "chest pain spreading to arm or jaw"],
        },
    },
    {
        "id": "stroke_neuro",
        "group": "health_issues",
        "label": "Neurological – slurred speech & face drooping",
        "description": "70-year-old with sudden slurred speech and face drooping (instant RED)",
        "extracted": {
            "age": 70,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["slurred speech", "face drooping", "weakness"],
            "primary_complaint": "slurred speech",
            "medicine_mentioned": "none",
            "danger_symptoms": ["slurred speech", "face drooping"],
        },
    },
    {
        "id": "diabetic_sugar",
        "group": "health_issues",
        "label": "Metabolic – sweating, shakiness, very low blood sugar",
        "description": "66-year-old with sweating, shakiness, and very low blood sugar (instant RED)",
        "extracted": {
            "age": 66,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["sweating with shakiness", "weakness", "very low blood sugar"],
            "primary_complaint": "blood sugar",
            "medicine_mentioned": "none",
            "danger_symptoms": ["very low blood sugar"],
        },
    },
    {
        "id": "urinary_uti",
        "group": "health_issues",
        "label": "Urinary – burning urination with fever (3 days)",
        "description": "65-year-old with burning urination and fever for 3 days",
        "extracted": {
            "age": 65,
            "symptom_days": 3,
            "household_sick_count": 0,
            "symptoms": ["burning urination", "burning urination with fever", "fever"],
            "primary_complaint": "burning urination",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "bite_emergency",
        "group": "health_issues",
        "label": "Bite Emergency – stray dog bite / snake bite",
        "description": "58-year-old bitten by a stray dog / snake bite emergency (instant RED)",
        "extracted": {
            "age": 58,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["stray dog bite", "wound"],
            "primary_complaint": "dog bite",
            "medicine_mentioned": "none",
            "danger_symptoms": ["dog bite"],
        },
    },
    {
        "id": "mild_cold",
        "group": "health_issues",
        "label": "Respiratory (Mild) – 1-day cold & sore throat",
        "description": "30-year-old with mild cold and sore throat for 1 day (GREEN)",
        "extracted": {
            "age": 30,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["cold", "sore throat"],
            "primary_complaint": "cold",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
]


_DEMO_AUDIO_HASH_MAP: dict[str, dict] = {
    # English.wav: 65yo, 1d mild fever -> GREEN
    "fe04d3f07ea4235c21ff0b53aac01845007bc75f30ba6537c634bb8e30a16c9c": {
        "scenario_id": "green",
        "language": "en",
        "transcript": "I am 65 years old. I have had mild fever since this morning and have not taken any medicine.",
    },
    # Hindi.wav: 68yo, 3d fever & cough -> YELLOW
    "93b683050377e3d6ff0a9a4bdc47b54de525da4dd4ab7474bf6e07361191a2c1": {
        "scenario_id": "yellow",
        "language": "hi",
        "transcript": "मेरी उम्र 68 साल है। मुझे तीन दिन से बुखार और खांसी है।",
    },
    # Telugu.wav: 80yo, 4d fever + leftover pill -> RED
    "1e9c7ecb872ea28a723344f156846a71bd5ddee23df7fa9ed4583d24d6642fdf": {
        "scenario_id": "red",
        "language": "te",
        "transcript": "నా వయసు ఎనభై సంవత్సరాలు. నాలుగు రోజుల నుండి జ్వరం ఉంది. ఇంట్లో ఉన్న పాత మాత్ర వేసుకున్నాను.",
    },
}


class CheckinResponse(BaseModel):
    transcript: Optional[str] = None
    language: Optional[str] = None
    extracted: dict
    risk: dict
    elder_text: Optional[str] = None
    elder_audio: Optional[str] = None
    family_card: Optional[dict] = None
    family_notified: bool = False
    demo_mode: bool = False


# ── Helpers ──────────────────────────────────────────────────────────────────


def _resolve_card_language(elder_lang: str, family_language: str | None) -> str:
    """Use explicit family_language, config FAMILY_LANGUAGE, or fall back to elder_lang."""
    raw = (family_language or os.getenv("FAMILY_LANGUAGE") or FAMILY_LANGUAGE or "").strip()
    return normalize_language(raw) if raw else elder_lang


async def _build_response_from_extracted(
    *,
    transcript: str,
    language: str,
    extracted: dict,
    skip_tts: bool = False,
    elevate_unknown_general: bool = False,
    family_language: str | None = None,
    demo_mode: bool = False,
) -> CheckinResponse:
    """Classify *extracted*, notify family if warranted, and build elder + family outputs."""
    risk = classify(extracted)
    categories = (
        risk.categories
        if hasattr(risk, "categories")
        else match_categories(extracted)
    )
    level = risk.level
    is_emergency = bool(getattr(risk, "emergency", False))
    reasons = list(risk.reasons)

    # For live unrecognized complaints that matched zero known categories or scoring rules,
    # never default to a reassuring GREEN — advise a doctor check-in (YELLOW).
    unclear = False
    if elevate_unknown_general and categories == ["general"] and level == "GREEN":
        level = "YELLOW"
        reasons.append(
            "Symptoms did not match known checklist domains — check with a doctor to be safe"
        )

    tier = "emergency" if is_emergency else level.lower()
    card_lang = _resolve_card_language(language, family_language)

    family_card = get_family_card(
        tier,
        risk.score,
        reasons,
        risk.not_stated,
        categories,
        card_lang,
        extracted=extracted,
        unclear=unclear,
    )

    family_notified = False
    if level in ("YELLOW", "RED") and not demo_mode:
        family_notified = await notify_family(format_family_notification(family_card))

    elder_text = get_elder_suggestion(
        tier,
        language,
        unclear=unclear,
        family_notified=family_notified,
    )
    elder_audio = (
        None
        if skip_tts
        else await synthesize_speech(elder_text, language)
    )

    return CheckinResponse(
        transcript=transcript,
        language=language,
        extracted=extracted,
        risk={
            "level": level,
            "emergency": is_emergency,
            "score": risk.score,
            "reasons": reasons,
            "not_stated": risk.not_stated,
            "categories": categories,
        },
        elder_text=elder_text,
        elder_audio=elder_audio,
        family_card=family_card,
        family_notified=family_notified,
        demo_mode=demo_mode,
    )


async def _build_unclear_yellow_response(
    *,
    transcript: str,
    language: str,
    reason: str,
    skip_tts: bool = False,
    family_language: str | None = None,
    demo_mode: bool = False,
) -> CheckinResponse:
    """Safe fallback response: always YELLOW (never GREEN) on unreadable/failed input."""
    reasons = [reason]
    not_stated = [
        "age",
        "symptom_days",
        "household_sick_count",
        "medicine_mentioned",
        "danger_symptoms",
        "symptoms",
        "primary_complaint",
    ]
    card_lang = _resolve_card_language(language, family_language)
    family_card = get_family_card(
        "YELLOW",
        0,
        reasons,
        not_stated,
        ["general"],
        card_lang,
        unclear=True,
    )
    family_notified = False
    if not demo_mode:
        family_notified = await notify_family(format_family_notification(family_card))

    elder_text = get_elder_suggestion(
        "YELLOW",
        language,
        unclear=True,
        family_notified=family_notified,
    )
    elder_audio = (
        None
        if skip_tts
        else await synthesize_speech(elder_text, language)
    )
    return CheckinResponse(
        transcript=transcript,
        language=language,
        extracted=dict(SAFE_DEFAULTS),
        risk={
            "level": "YELLOW",
            "emergency": False,
            "score": 0,
            "reasons": reasons,
            "not_stated": not_stated,
            "categories": ["general"],
        },
        elder_text=elder_text,
        elder_audio=elder_audio,
        family_card=family_card,
        family_notified=family_notified,
        demo_mode=demo_mode,
    )


async def _build_crisis_response(
    *,
    transcript: str,
    language: str,
    skip_tts: bool = False,
    family_language: str | None = None,
    demo_mode: bool = False,
) -> CheckinResponse:
    """Supportive immediate escalation when self-harm/crisis speech is detected."""
    reasons = ["expressed emotional distress or self-harm risk"]
    card_lang = _resolve_card_language(language, family_language)
    family_card = get_family_card(
        "crisis",
        10,
        reasons,
        [],
        ["general"],
        card_lang,
        unclear=False,
    )
    family_notified = False
    if not demo_mode:
        family_notified = await notify_family(format_family_notification(family_card))

    elder_text = get_elder_suggestion(
        "crisis",
        language,
        unclear=False,
        family_notified=family_notified,
    )
    elder_audio = (
        None
        if skip_tts
        else await synthesize_speech(elder_text, language)
    )
    return CheckinResponse(
        transcript=transcript,
        language=language,
        extracted=dict(SAFE_DEFAULTS),
        risk={
            "level": "RED",
            "emergency": True,
            "score": 10,
            "reasons": reasons,
            "not_stated": [],
            "categories": ["mental_distress"],
        },
        elder_text=elder_text,
        elder_audio=elder_audio,
        family_card=family_card,
        family_notified=family_notified,
        demo_mode=demo_mode,
    )


def _merge_safety_net(extracted: dict, net: dict) -> dict:
    """Union deterministic transcript lexicon hits into *extracted*."""
    merged = dict(extracted)
    syms = list(merged.get("symptoms") or [])
    for s in net.get("symptoms", []):
        if s not in syms:
            syms.append(s)
    merged["symptoms"] = syms

    dangers = list(merged.get("danger_symptoms") or [])
    for d in net.get("danger_symptoms", []):
        if d not in dangers:
            dangers.append(d)
    merged["danger_symptoms"] = dangers

    if not merged.get("primary_complaint"):
        if dangers:
            merged["primary_complaint"] = dangers[0]
        elif syms:
            merged["primary_complaint"] = syms[0]
    return merged


# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {"status": "ok", "service": "health-checkin"}


@app.get("/api/categories")
async def list_categories():
    """Return all discrete disease, infection, and health-issue categories."""
    return list_all_categories()


@app.get("/api/scenarios")
async def list_scenarios():
    """Return core and health-issue demo scenarios for the frontend."""
    return [
        {
            "id": s["id"],
            "label": s["label"],
            "description": s["description"],
            "group": s["group"],
            "primary_complaint": s["extracted"].get("primary_complaint"),
        }
        for s in DEMO_SCENARIOS
    ]


@app.post("/api/checkin", response_model=CheckinResponse)
async def checkin(request: Request):
    """
    Main check-in endpoint.

    Accepts either:
    - application/json body {"scenario_id": "...", "language": "en"|"hi"|"te"}
    - multipart/form-data or form fields (audio file, optional scenario_id, language)
    """
    if not _check_rate_limit(request):
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": "60"},
            content={"error": "Too many check-in requests — please wait a moment and try again"},
        )

    content_type = (request.headers.get("content-type") or "").lower()
    scenario_id: Optional[str] = None
    requested_language: Optional[str] = None
    family_language: Optional[str] = None
    audio: Optional[StarletteUploadFile] = None

    if "application/json" in content_type:
        raw_body = await request.body()
        if len(raw_body) > _MAX_JSON_BYTES:
            return JSONResponse(
                status_code=413,
                content={"error": "JSON payload too large"},
            )
        try:
            import json as _json
            payload = _json.loads(raw_body.decode("utf-8"))
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"error": "Invalid JSON body"},
            )
        if not isinstance(payload, dict):
            return JSONResponse(
                status_code=400,
                content={"error": "JSON body must be an object"},
            )
        raw_id = payload.get("scenario_id")
        if raw_id is not None:
            scenario_id = str(raw_id).strip() or None
        raw_lang = payload.get("language")
        if raw_lang is not None:
            requested_language = str(raw_lang).strip() or None
        raw_fam_lang = payload.get("family_language")
        if raw_fam_lang is not None:
            family_language = str(raw_fam_lang).strip() or None
    elif (
        "multipart/form-data" in content_type
        or "application/x-www-form-urlencoded" in content_type
    ):
        form = await request.form()
        raw_id = form.get("scenario_id")
        if isinstance(raw_id, str):
            scenario_id = raw_id.strip() or None
        raw_lang = form.get("language")
        if isinstance(raw_lang, str):
            requested_language = raw_lang.strip() or None
        raw_fam_lang = form.get("family_language")
        if isinstance(raw_fam_lang, str):
            family_language = raw_fam_lang.strip() or None
        raw_audio = form.get("audio")
        if isinstance(raw_audio, StarletteUploadFile) or (
            raw_audio is not None and hasattr(raw_audio, "read")
        ):
            if getattr(raw_audio, "filename", None) != "":
                audio = raw_audio

    demo_mode = _is_demo_mode()
    fallback_lang = normalize_language(requested_language)

    # ── Scenario shortcut ────────────────────────────────────────────────────
    if scenario_id:
        scenario = next(
            (s for s in DEMO_SCENARIOS if s["id"] == scenario_id), None
        )
        if not scenario:
            return JSONResponse(
                status_code=404,
                content={"error": f"Unknown scenario: {scenario_id}"},
            )
        return await _build_response_from_extracted(
            transcript=(
                scenario.get("sample_transcript")
                or f"[Demo scenario: {scenario['label']}]"
            ),
            language=fallback_lang,
            extracted=scenario["extracted"],
            skip_tts=demo_mode,
            family_language=family_language,
            demo_mode=demo_mode,
        )

    # ── Live audio path (STT -> Extraction -> Rules -> Calm Suggestion + TTS) -
    if audio:
        audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            return JSONResponse(
                status_code=413,
                content={"error": "Audio recording too large (max 10 MB)"},
            )

        if demo_mode:
            audio_hash = hashlib.sha256(audio_bytes).hexdigest()
            matched_demo = _DEMO_AUDIO_HASH_MAP.get(audio_hash)
            if matched_demo:
                cached = next(
                    (s for s in DEMO_SCENARIOS if s["id"] == matched_demo["scenario_id"]),
                    DEMO_SCENARIOS[0],
                )
                return await _build_response_from_extracted(
                    transcript=matched_demo["transcript"],
                    language=matched_demo["language"],
                    extracted=cached["extracted"],
                    skip_tts=True,
                    family_language=family_language,
                    demo_mode=True,
                )
            cached = next(
                (s for s in DEMO_SCENARIOS if s["id"] == "yellow"),
                DEMO_SCENARIOS[0],
            )
            return await _build_response_from_extracted(
                transcript=(
                    cached.get("sample_transcript")
                    or f"[DEMO_MODE cached audio check-in: {cached['label']}]"
                ),
                language=fallback_lang,
                extracted=cached["extracted"],
                skip_tts=True,
                family_language=family_language,
                demo_mode=True,
            )

        filename = getattr(audio, "filename", None) or "recording.webm"

        stt_result = await transcribe_audio(audio_bytes, filename=filename)
        transcript = (stt_result.get("transcript") or "").strip()
        stt_lang = stt_result.get("language")
        response_lang = (
            normalize_language(stt_lang)
            if stt_lang and stt_lang not in ("unknown", "auto")
            else fallback_lang
        )

        if stt_result.get("error") or not transcript or len(transcript) < 3:
            reason = (
                stt_result.get("error")
                or "Recording was silent or unclear — please try again"
            )
            return await _build_unclear_yellow_response(
                transcript=transcript,
                language=response_lang,
                reason=reason,
                skip_tts=demo_mode,
                family_language=family_language,
                demo_mode=demo_mode,
            )

        net = scan_transcript_safety_net(transcript)
        if net.get("crisis_flag"):
            return await _build_crisis_response(
                transcript=transcript,
                language=response_lang,
                skip_tts=demo_mode,
                family_language=family_language,
                demo_mode=demo_mode,
            )

        extracted, ok, err_reason = await extract_health_data_with_status(transcript)
        if not ok:
            if net.get("symptoms") or net.get("danger_symptoms"):
                extracted = _merge_safety_net(dict(SAFE_DEFAULTS), net)
            else:
                return await _build_unclear_yellow_response(
                    transcript=transcript,
                    language=response_lang,
                    reason=err_reason or "Could not extract clear symptoms — please try again",
                    skip_tts=demo_mode,
                    family_language=family_language,
                    demo_mode=demo_mode,
                )
        else:
            extracted = _merge_safety_net(extracted, net)

        return await _build_response_from_extracted(
            transcript=transcript,
            language=response_lang,
            extracted=extracted,
            skip_tts=demo_mode,
            elevate_unknown_general=True,
            family_language=family_language,
            demo_mode=demo_mode,
        )

    return JSONResponse(
        status_code=400,
        content={"error": "Provide either audio file or scenario_id"},
    )
