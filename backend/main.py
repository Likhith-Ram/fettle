"""
feattle-in — FastAPI entry point.

Self-health check-in and age-aware guidance across all health domains (fever,
respiratory, stomach/liver, heart/BP, neurological/stroke, diabetes/hydration,
urinary, injuries/falls, skin/allergic, ENT/eye/dental, and bites/poisoning).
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

from config import (
    ALLOWED_ORIGINS,
    DEMO_MODE,
    FAMILY_LANGUAGE,
    MAX_AUDIO_BYTES,
    RATE_LIMIT_RPM,
    SUPPORTED_LANGUAGES,
    env_flag,
    normalize_language,
)
from extract import SAFE_DEFAULTS, extract_health_data_with_status
from health_issues import list_all_categories, match_categories
from lexicon import scan_transcript_safety_net
from medicine_guidance import get_medicine_guidance
from rules import classify
from scenarios import DEMO_AUDIO_HASH_MAP, DEMO_SCENARIOS
from stt import transcribe_audio
from templates import get_elder_suggestion, get_family_card
from tts import synthesize_speech

app = FastAPI(
    title="feattle-in API",
    version="0.3.0",
    description=(
        "Voice-first self-health check-in API covering fever, respiratory, "
        "gastrointestinal, cardiac, neurological, metabolic, urinary, trauma, "
        "skin/allergic, ENT/eye/oral, and bite/poisoning domains."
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


class CheckinResponse(BaseModel):
    transcript: Optional[str] = None
    language: Optional[str] = None
    extracted: dict
    risk: dict
    elder_text: Optional[str] = None
    elder_audio: Optional[str] = None
    family_card: Optional[dict] = None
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
    force_min_yellow: bool = False,
    family_language: str | None = None,
    demo_mode: bool = False,
) -> CheckinResponse:
    """Classify *extracted* and build calm elder response + family card."""
    risk = classify(extracted)
    categories = (
        risk.categories
        if hasattr(risk, "categories")
        else match_categories(extracted)
    )
    level = risk.level
    is_emergency = bool(getattr(risk, "emergency", False))
    reasons = list(risk.reasons)

    # For live unrecognized complaints or failed LLM extraction, never default
    # to a reassuring GREEN — advise a doctor check-in (YELLOW).
    unclear = False
    if elevate_unknown_general and categories == ["general"] and level == "GREEN":
        level = "YELLOW"
        reasons.append(
            "Symptoms did not match known checklist domains — check with a doctor to be safe"
        )
    elif force_min_yellow and level == "GREEN":
        level = "YELLOW"
        reasons.append(
            "Incomplete symptom details extracted — check with a doctor to be safe"
        )

    tier = "emergency" if is_emergency else level.lower()
    card_lang = _resolve_card_language(language, family_language)

    card_med_guidance = get_medicine_guidance(
        level, is_emergency, categories, extracted, card_lang
    )
    spoken_med_note: str | None = None
    if bool(extracted.get("medicine_requested")) and not unclear:
        if card_lang == language:
            spoken_med_note = card_med_guidance.get("spoken_note")
        else:
            spoken_med_note = get_medicine_guidance(
                level, is_emergency, categories, extracted, language
            ).get("spoken_note")

    family_card = get_family_card(
        tier,
        risk.score,
        reasons,
        risk.not_stated,
        categories,
        card_lang,
        extracted=extracted,
        unclear=unclear,
        medicine_guidance=card_med_guidance,
    )

    elder_text = get_elder_suggestion(
        tier,
        language,
        unclear=unclear,
        medicine_spoken_note=spoken_med_note,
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
    elder_text = get_elder_suggestion(
        "YELLOW",
        language,
        unclear=True,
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
    elder_text = get_elder_suggestion(
        "crisis",
        language,
        unclear=False,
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

    conditions = list(merged.get("known_conditions") or [])
    for c in net.get("known_conditions", []):
        if c not in conditions:
            conditions.append(c)
    merged["known_conditions"] = conditions

    merged["medicine_requested"] = bool(
        merged.get("medicine_requested") or net.get("medicine_requested")
    )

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

    demo_mode = env_flag("DEMO_MODE", DEMO_MODE)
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
            matched_demo = DEMO_AUDIO_HASH_MAP.get(audio_hash)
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
        stt_short = (
            str(stt_lang).strip().lower().replace("_", "-").split("-", 1)[0]
            if stt_lang
            else ""
        )
        response_lang = (
            stt_short
            if stt_short in SUPPORTED_LANGUAGES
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
            if net.get("symptoms") or net.get("danger_symptoms") or net.get("medicine_requested"):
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
            force_min_yellow=not ok,
            family_language=family_language,
            demo_mode=demo_mode,
        )

    return JSONResponse(
        status_code=400,
        content={"error": "Provide either audio file or scenario_id"},
    )
