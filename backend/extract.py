"""
Structured health-data extraction from a transcript using Sarvam 105b.

Responsibilities:
  - Accept a plain-text transcript, return a validated extraction dict.
  - The LLM ONLY extracts explicitly stated information — it never classifies
    risk, gives medical advice, or generates user-facing text.
  - On ANY failure path the module returns YELLOW-safe defaults (all None / empty,
    medicine_mentioned="none") so callers never default to GREEN.
  - MOCK_EXTRACT env flag enables multilingual regex extraction for testing.

Safety contract:
  This module ONLY extracts structured data. It NEVER decides risk levels.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError

from config import LLM_MODEL, SARVAM_TIMEOUT_SECONDS, env_flag, get_api_key
from lexicon import (
    MULTILINGUAL_DANGER_MAP,
    MULTILINGUAL_SYMPTOM_MAP,
    SPOKEN_NUMBERS,
    is_negated,
    scan_transcript_safety_net,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Pydantic model — single source of truth for the extraction schema
# ---------------------------------------------------------------------------


class HealthExtraction(BaseModel):
    """Validated extraction of structured health data from a transcript."""

    age: Optional[int] = Field(None, ge=0, le=130, description="Patient age in years")
    symptom_days: Optional[int] = Field(
        None, ge=0, le=3650, description="Number of days the patient has been unwell"
    )
    household_sick_count: Optional[int] = Field(
        None, ge=0, le=100, description="Number of other people sick in the household"
    )
    symptoms: list[str] = Field(
        default_factory=list,
        description="List of symptoms explicitly mentioned (concise English phrases)",
    )
    primary_complaint: Optional[str] = Field(
        None, description="Single main complaint stated by the speaker (concise English phrase)"
    )
    medicine_mentioned: Literal[
        "none", "leftover_pill", "injection", "other_medicine"
    ] = Field(
        "none",
        description=(
            'Medicine category: "none", "leftover_pill", '
            '"injection", or "other_medicine"'
        ),
    )
    danger_symptoms: list[str] = Field(
        default_factory=list,
        description="Danger / emergency symptoms explicitly mentioned (concise English phrases)",
    )
    temperature_f: Optional[float] = Field(
        None, ge=85.0, le=115.0, description="Body temperature in Fahrenheit if stated"
    )
    medicine_requested: bool = Field(
        False, description="True if speaker asks for a tablet/medicine recommendation"
    )
    known_conditions: list[str] = Field(
        default_factory=list,
        description="Chronic conditions or allergies explicitly mentioned (e.g. diabetes, high bp, kidney, liver, ulcer, blood_thinner, asthma, pregnancy, allergy)",
    )


# ---------------------------------------------------------------------------
# Safe defaults — used whenever extraction fails or input is unusable
# ---------------------------------------------------------------------------

SAFE_DEFAULTS: dict = HealthExtraction().model_dump()

# ---------------------------------------------------------------------------
# JSON-Schema for Sarvam response_format (OpenAI-compatible structured output)
# ---------------------------------------------------------------------------

_JSON_SCHEMA_SPEC: dict = {
    "type": "json_schema",
    "json_schema": {
        "name": "health_extraction",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "age": {
                    "type": ["integer", "null"],
                    "description": "Patient age in years, or null if not stated.",
                },
                "symptom_days": {
                    "type": ["integer", "null"],
                    "description": "Number of days unwell, or null if not stated.",
                },
                "household_sick_count": {
                    "type": ["integer", "null"],
                    "description": "Other sick people at home, or null if not stated.",
                },
                "symptoms": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Symptoms explicitly mentioned, translated to concise lowercase English.",
                },
                "primary_complaint": {
                    "type": ["string", "null"],
                    "description": "Main complaint in concise lowercase English, or null if not stated.",
                },
                "medicine_mentioned": {
                    "type": "string",
                    "enum": [
                        "none",
                        "leftover_pill",
                        "injection",
                        "other_medicine",
                    ],
                    "description": "Medicine category mentioned.",
                },
                "danger_symptoms": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Always return [] here; place all stated symptoms in the symptoms array.",
                },
                "temperature_f": {
                    "type": ["number", "null"],
                    "description": "Body temperature in Fahrenheit if stated (convert Celsius to Fahrenheit), or null.",
                },
                "medicine_requested": {
                    "type": "boolean",
                    "description": "True if speaker asks what tablet or medicine to take; otherwise false.",
                },
                "known_conditions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Known chronic conditions or states explicitly mentioned (diabetes, high bp, kidney, liver, ulcer, blood_thinner, asthma, pregnancy, allergy).",
                },
            },
            "required": [
                "age",
                "symptom_days",
                "household_sick_count",
                "symptoms",
                "primary_complaint",
                "medicine_mentioned",
                "danger_symptoms",
                "temperature_f",
                "medicine_requested",
                "known_conditions",
            ],
            "additionalProperties": False,
        },
    },
}

_SYSTEM_PROMPT = (
    "Extract only what the speaker explicitly states about themselves. "
    "If a value is not stated, return null; for lists with none stated, return []. "
    "Do not infer, assume, or include unmentioned symptoms. "
    "Only list symptoms the speaker currently has; if they say they do NOT have a symptom, omit it. "
    "Only extract the speaker's own age and symptoms, not another person's (such as a spouse or child). "
    "Convert spoken numbers in any language to integers. "
    "Convert durations to integer days: 'today' or 'since this morning' = 1, a week = 7, a month = 30. "
    "If a body temperature is stated, convert Celsius to Fahrenheit and set temperature_f (otherwise null). "
    "Set medicine_requested to true if the speaker asks what tablet, pill, or medicine to take; otherwise false. "
    "List any explicitly mentioned conditions or allergies in known_conditions (e.g. diabetes, high bp, kidney, liver, ulcer, blood_thinner, asthma, pregnancy, allergy). "
    "Translate all stated symptoms and primary_complaint into concise lowercase English phrases in the symptoms array, "
    "and always leave danger_symptoms as [] (rules classify risk, not you). "
    "For medicine_mentioned: use 'leftover_pill' if they took/have an old, saved, "
    "leftover, or home/neighbour tablet/pill; 'injection' for any injection/shot; "
    "'other_medicine' only if they already took another medicine; 'none' if they have taken none or are only asking."
)

# ---------------------------------------------------------------------------
# Helpers & Mock mode — shared lexicon regex extraction for offline testing
# ---------------------------------------------------------------------------


def _replace_spoken_numbers(text: str) -> str:
    """Replace common EN/HI/TE spoken number words with digits for regex mock."""
    out = text
    for word, val in SPOKEN_NUMBERS.items():
        out = re.sub(
            rf"(?<!\w){re.escape(word)}(?!\w)",
            str(val),
            out,
            flags=re.IGNORECASE,
        )
    return out


def _mock_extract(transcript: str) -> dict:
    """Best-effort multilingual regex extraction from transcript (testing only)."""
    text = _replace_spoken_numbers(transcript.lower())
    result = HealthExtraction().model_dump()

    # Age (EN / HI / TE) — ignore third-party age like "my wife is 65"
    self_text = re.sub(
        r"(?:my\s+)?(?:wife|husband|son|daughter|mother|father|friend)\s+(?:is\s+)?\d{1,3}(?:\s*(?:years?\s*old|yrs?\s*old|yrs|साल|वर्ष|సంవత్సరాలు|ఏళ్లు))?",
        "",
        text,
    )
    age_match = re.search(
        r"(\d{1,3})\s*(?:years?\s*old|yrs?\s*old|yrs|age|साल|वर्ष|సంవత్సరాలు|ఏళ్లు)",
        self_text,
    )
    if age_match:
        result["age"] = int(age_match.group(1))
    else:
        age_prefix = re.search(r"(?:age|उम्र|వయసు)\s*(?:is|:)?\s*(\d{1,3})", self_text)
        if age_prefix:
            result["age"] = int(age_prefix.group(1))

    # Symptom days (EN / HI / TE) including weeks, months, and "today"
    days_match = re.search(
        r"(?:for|since|past|from)?\s*(\d{1,3})\s*(?:days?|दिन|दिनों|రోజులు|రోజుల)",
        text,
    )
    weeks_match = re.search(
        r"(?:for|since|past)?\s*(\d{1,2})\s*(?:weeks?|हफ्ते|हफ्तों|सप्ताह|వారం|వారాలు)",
        text,
    )
    months_match = re.search(
        r"(?:for|since|past)?\s*(\d{1,2})\s*(?:months?|महीने|महीनों|నెల|నెలలు)",
        text,
    )
    if days_match:
        result["symptom_days"] = int(days_match.group(1))
    elif weeks_match:
        result["symptom_days"] = int(weeks_match.group(1)) * 7
    elif re.search(r"\b(?:a|1)\s*week\b|हफ्ते भर|ఒక వారం|వారం రోజులు", text):
        result["symptom_days"] = 7
    elif months_match:
        result["symptom_days"] = int(months_match.group(1)) * 30
    elif re.search(r"\b(?:a|1)\s*month\b|एक महीना|ఒక నెల", text):
        result["symptom_days"] = 30
    elif re.search(r"\b(?:today|this morning|since morning)\b|आज सुबह|ఈరోజు|ఉదయం నుండి", text):
        result["symptom_days"] = 1

    # Household sick count (EN / HI / TE)
    hh_match = re.search(
        r"(\d{1,2})\s*(?:other\s*)?(?:people|persons?|members?|others?|लोग|मरीज|మంది|గురు)\s*"
        r"(?:in\s*(?:my\s*)?house|at\s*home|also\s*sick|sick|बीमार|ఇంట్లో|అనారోగ్యంతో)?",
        text,
    )
    if hh_match and (
        "house" in text
        or "home" in text
        or "also sick" in text
        or "घर" in text
        or "ఇంట్లో" in text
    ):
        result["household_sick_count"] = int(hh_match.group(1))

    # Symptoms (skip negated phrases)
    found_symptoms: list[str] = []
    for phrase, canonical in MULTILINGUAL_SYMPTOM_MAP:
        if (
            re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text)
            and not is_negated(text, phrase)
            and canonical not in found_symptoms
        ):
            found_symptoms.append(canonical)
    for phrase, canonical in MULTILINGUAL_DANGER_MAP:
        if (
            re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text)
            and not is_negated(text, phrase)
            and canonical not in found_symptoms
        ):
            found_symptoms.append(canonical)
    if found_symptoms:
        result["symptoms"] = found_symptoms
        result["primary_complaint"] = found_symptoms[0]

    # Temperature (°F or °C)
    temp_c = re.search(r"(\d{2}(?:\.\d)?)\s*(?:°?\s*c\b|celsius)", text)
    temp_f = re.search(
        r"(?:(\d{2,3}(?:\.\d)?)\s*(?:°?\s*f\b|fahrenheit|degrees?\s+fever|fever)|temperature\s*(?:is|of)?\s*(\d{2,3}(?:\.\d)?))",
        text,
    )
    if temp_c:
        c_val = float(temp_c.group(1))
        if 34.0 <= c_val <= 45.0:
            result["temperature_f"] = round(c_val * 9.0 / 5.0 + 32.0, 1)
    elif temp_f:
        raw_val = float(temp_f.group(1) or temp_f.group(2))
        if 95.0 <= raw_val <= 112.0:
            result["temperature_f"] = raw_val

    # Medicine intent & chronic conditions from shared lexicon
    net = scan_transcript_safety_net(transcript)
    result["medicine_requested"] = net["medicine_requested"]
    result["known_conditions"] = net["known_conditions"]

    # Medicine already taken
    if any(
        w in text
        for w in (
            "leftover", "neighbour", "old tablet", "previous tablet",
            "पुरानी गोली", "बची हुई गोली", "పాత మాత్ర", "మిగిలిన మాత్ర",
        )
    ):
        result["medicine_mentioned"] = "leftover_pill"
    elif any(w in text for w in ("injection", "इंजेक्शन", "ఇంజెక్షన్", "సూది")):
        result["medicine_mentioned"] = "injection"
    elif not result["medicine_requested"] and any(
        w in text for w in ("medicine", "tablet", "pill", "दवाई", "गोली", "మందు", "మాత్ర")
    ):
        result["medicine_mentioned"] = "other_medicine"

    # Danger symptoms (skip negated phrases)
    matched_danger: list[str] = []
    for phrase, canonical in MULTILINGUAL_DANGER_MAP:
        if (
            re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text)
            and not is_negated(text, phrase)
            and canonical not in matched_danger
        ):
            matched_danger.append(canonical)
    if matched_danger:
        result["danger_symptoms"] = matched_danger

    return result


def _strip_reasoning_and_fences(raw: str) -> str:
    """Strip <think>...</think> reasoning traces or markdown code fences if present."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _call_sarvam_chat(
    transcript: str,
    api_key: str,
    reasoning_effort: str = "medium",
):
    """Synchronous Sarvam SDK chat completion call (run inside worker thread)."""
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=api_key)
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": transcript},
    ]

    kwargs: dict = {
        "model": LLM_MODEL,
        "messages": messages,
        "response_format": _JSON_SCHEMA_SPEC,
        "max_tokens": 2048,
        "temperature": 0,
    }
    if str(LLM_MODEL).startswith("sarvam-105b"):
        kwargs["reasoning_effort"] = reasoning_effort

    # Support both client.chat.completions(...) (native sarvamai SDK) and
    # client.chat.completions.create(...) (OpenAI-style wrapper).
    completions_target = client.chat.completions
    caller = (
        completions_target.create
        if hasattr(completions_target, "create")
        else completions_target
    )
    try:
        return caller(**kwargs)
    except TypeError:
        kwargs.pop("reasoning_effort", None)
        return caller(**kwargs)


def _has_extracted_info(extracted: dict) -> bool:
    """Return True if at least one meaningful health or demographic detail was found."""
    return bool(
        extracted.get("symptoms")
        or extracted.get("danger_symptoms")
        or extracted.get("primary_complaint")
        or extracted.get("age") is not None
        or extracted.get("symptom_days") is not None
        or extracted.get("household_sick_count") is not None
        or extracted.get("temperature_f") is not None
        or extracted.get("medicine_requested") is True
        or extracted.get("medicine_mentioned", "none") != "none"
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def extract_health_data_with_status(
    transcript: str,
) -> tuple[dict, bool, str | None]:
    """Extract structured health data and report whether extraction succeeded.

    Returns
    -------
    tuple[dict, bool, str | None]
        ``(extracted_dict, success, error_reason)``.
        On any failure, ``success`` is False and ``extracted_dict`` is
        :data:`SAFE_DEFAULTS`. Callers must NEVER default to GREEN when
        ``success`` is False.
    """
    if not transcript or not transcript.strip():
        logger.warning("Empty transcript — returning safe defaults")
        return dict(SAFE_DEFAULTS), False, "Empty or silent transcript"

    # Reject completely unintelligible 1-2 character noise
    if len(transcript.strip()) < 3:
        logger.warning("Unusable short transcript — returning safe defaults")
        return dict(SAFE_DEFAULTS), False, "Transcript too short to understand"

    if env_flag("MOCK_EXTRACT"):
        logger.info("MOCK_EXTRACT enabled — using regex extraction")
        extracted = _mock_extract(transcript)
        if not _has_extracted_info(extracted):
            return dict(SAFE_DEFAULTS), False, "No health details recognized in transcript"
        return extracted, True, None

    api_key = get_api_key()
    if not api_key:
        logger.error("SARVAM_API_KEY is not configured — returning safe defaults")
        return dict(SAFE_DEFAULTS), False, "SARVAM_API_KEY is not configured"

    try:
        last_exc: Exception | None = None
        for attempt in range(2):
            effort = "low" if attempt == 0 else "medium"
            response = await asyncio.wait_for(
                asyncio.to_thread(_call_sarvam_chat, transcript, api_key, effort),
                timeout=SARVAM_TIMEOUT_SECONDS,
            )

            raw_content = ""
            if hasattr(response, "choices") and response.choices:
                choice = response.choices[0]
                if hasattr(choice, "message") and hasattr(choice.message, "content"):
                    raw_content = choice.message.content or ""
            elif isinstance(response, dict):
                choices = response.get("choices", [])
                if choices:
                    raw_content = choices[0].get("message", {}).get("content", "")

            if not raw_content:
                logger.error("LLM returned empty content (attempt %d)", attempt + 1)
                last_exc = ValueError("Extraction model returned empty response")
                continue

            try:
                cleaned = _strip_reasoning_and_fences(raw_content)
                parsed = json.loads(cleaned)
                validated = HealthExtraction(**parsed)
                data = validated.model_dump()
                if not _has_extracted_info(data):
                    last_exc = ValueError("No health details recognized in transcript")
                    continue
                return data, True, None
            except (json.JSONDecodeError, ValidationError) as exc:
                logger.warning(
                    "Extraction parse/validation error (attempt %d): %s",
                    attempt + 1,
                    exc,
                )
                last_exc = exc

        if isinstance(last_exc, (json.JSONDecodeError, ValidationError)):
            return dict(SAFE_DEFAULTS), False, "Could not parse clear symptoms — please try again"
        if isinstance(last_exc, ValueError):
            return dict(SAFE_DEFAULTS), False, str(last_exc)
        return dict(SAFE_DEFAULTS), False, "Symptom extraction failed — please try again"

    except asyncio.TimeoutError:
        logger.error("Extraction call timed out after %ss", SARVAM_TIMEOUT_SECONDS)
        return dict(SAFE_DEFAULTS), False, "Symptom extraction timed out — please try again"
    except ImportError:
        logger.error("sarvamai SDK not installed — returning safe defaults")
        return dict(SAFE_DEFAULTS), False, "Symptom extraction service unavailable"
    except Exception as exc:  # noqa: BLE001
        logger.error("Extraction call failed: %s", exc)
        return dict(SAFE_DEFAULTS), False, "Symptom extraction service error — please try again"


async def extract_health_data(transcript: str) -> dict:
    """Use Sarvam 105b to extract structured health data from *transcript*.

    Returns validated extraction dict; on failure returns :data:`SAFE_DEFAULTS`.
    """
    extracted, _ok, _err = await extract_health_data_with_status(transcript)
    return extracted
