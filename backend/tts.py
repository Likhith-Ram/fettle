"""
Text-to-Speech module using Sarvam Bulbul v4-flash (configurable).

Responsibilities:
  - Accept calm suggestion text + language, return a base64-encoded audio string.
  - On ANY failure, return None — the frontend falls back safely without crashing.
  - MOCK_TTS env flag skips TTS entirely (returns None).

This module ONLY synthesises speech. It never classifies, advises, or decides
risk. The text it receives has already been generated from pre-written templates.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re

from config import SARVAM_API_KEY, SARVAM_TIMEOUT_SECONDS, TTS_MODEL, TTS_SPEAKER

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Language-code mapping: short code -> Sarvam BCP-47 code
# ---------------------------------------------------------------------------

_LANG_MAP: dict[str, str] = {
    "en": "en-IN",
    "hi": "hi-IN",
    "te": "te-IN",
}

_V4_DEFAULT_SPEAKERS: dict[str, str] = {
    "en-IN": "simran_en_therapist",
    "hi-IN": "kavya_hi_conversational",
    "te-IN": "kavitha_te_conversation",
}


def _to_bcp47(language: str | None) -> str:
    """Normalize 'en'/'hi'/'te' or 'te-IN' to Sarvam BCP-47 language code."""
    if not language:
        return "en-IN"
    cleaned = str(language).strip().replace("_", "-")
    short = cleaned.lower().split("-", 1)[0]
    return _LANG_MAP.get(short, "en-IN")


def _clean_text_for_speech(text: str) -> str:
    """Remove emojis/extra symbols so TTS reads calmly and naturally."""
    # Strip common emoji ranges while preserving Latin, Devanagari, Telugu scripts & punctuation
    no_emoji = re.sub(r"[\U00010000-\U0010ffff]", "", text)
    return re.sub(r"\s+", " ", no_emoji).strip()


def _is_mock_tts() -> bool:
    """Return True when MOCK_TTS is enabled via environment variable."""
    return os.getenv("MOCK_TTS", "").strip().lower() in ("1", "true", "yes")


def _get_api_key() -> str:
    """Return the configured Sarvam API key."""
    if "SARVAM_API_KEY" in os.environ:
        return os.environ["SARVAM_API_KEY"]
    return SARVAM_API_KEY


def _pick_compatible_speaker(
    model: str,
    speaker: str,
    language_code: str | None = None,
) -> str | None:
    """Return a compatible speaker for *model* and *language_code*, or None for API default."""
    sp = (speaker or "").strip()
    if sp:
        # Bulbul v4 Flash requires <name>_<lang>_<style> persona IDs; bare v1/v3 names (e.g. 'meera') 400.
        if model.startswith("bulbul:v4") and "_" not in sp:
            logger.warning(
                "Ignoring legacy speaker %r for %s; using model default", sp, model
            )
            if language_code is None:
                return None
        else:
            return sp

    if model.startswith("bulbul:v4"):
        norm_lang = _to_bcp47(language_code) if language_code else "en-IN"
        return _V4_DEFAULT_SPEAKERS.get(norm_lang, _V4_DEFAULT_SPEAKERS["en-IN"])
    return None


def _invoke_tts_sdk(
    client,
    *,
    text: str,
    language_code: str,
    model: str,
    speaker: str | None,
):
    """Call Sarvam text_to_speech.convert handling SDK parameter naming variations."""
    kwargs: dict = {
        "text": text,
        "language_code": language_code,
        "model": model,
        "pace": 0.9,  # slightly slower for elderly listeners
    }
    if speaker:
        kwargs["speaker"] = speaker

    try:
        return client.text_to_speech.convert(**kwargs)
    except TypeError:
        # sarvamai <= 0.1.28 used target_language_code instead of language_code
        kwargs.pop("language_code", None)
        kwargs["target_language_code"] = language_code
        return client.text_to_speech.convert(**kwargs)


def _call_sarvam_tts(text: str, language_code: str, api_key: str):
    """Synchronous Sarvam TTS call with safe speaker fallback."""
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=api_key)
    speaker = _pick_compatible_speaker(TTS_MODEL, TTS_SPEAKER, language_code)

    try:
        return _invoke_tts_sdk(
            client,
            text=text,
            language_code=language_code,
            model=TTS_MODEL,
            speaker=speaker,
        )
    except Exception as exc:
        # If explicit speaker was rejected (e.g. HTTP 400 invalid speaker), retry with default
        if speaker:
            logger.warning(
                "TTS call with speaker=%r failed (%s); retrying with model default",
                speaker,
                exc,
            )
            return _invoke_tts_sdk(
                client,
                text=text,
                language_code=language_code,
                model=TTS_MODEL,
                speaker=None,
            )
        raise


def _extract_audio_b64(response) -> str | None:
    """Extract first base64 audio string from SDK response or dict."""
    if hasattr(response, "audios") and response.audios:
        return response.audios[0]
    if hasattr(response, "audio") and response.audio:
        return response.audio
    if isinstance(response, dict):
        audios = response.get("audios")
        if audios and isinstance(audios, list):
            return audios[0]
        return response.get("audio")

    for attr_name in dir(response):
        if attr_name.startswith("_"):
            continue
        val = getattr(response, attr_name, None)
        if isinstance(val, str) and len(val) > 100:
            return val
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def synthesize_speech(
    text: str,
    language: str = "en",
) -> str | None:
    """Convert *text* to speech using Sarvam Bulbul TTS.

    Parameters
    ----------
    text:
        The calm suggestion text to speak aloud.
    language:
        Short language code (``"en"``, ``"hi"``, ``"te"``) or BCP-47 code.

    Returns
    -------
    str | None
        Base64-encoded WAV audio on success, or ``None`` on failure.
    """
    if _is_mock_tts():
        logger.info("MOCK_TTS enabled — skipping TTS, returning None")
        return None

    speech_text = _clean_text_for_speech(text or "")
    if not speech_text:
        logger.warning("Empty text — skipping TTS")
        return None

    api_key = _get_api_key()
    if not api_key:
        logger.error("SARVAM_API_KEY is not configured — skipping TTS")
        return None

    language_code = _to_bcp47(language)

    try:
        response = await asyncio.wait_for(
            asyncio.to_thread(_call_sarvam_tts, speech_text, language_code, api_key),
            timeout=SARVAM_TIMEOUT_SECONDS,
        )
        if response is None:
            logger.error("TTS API returned None")
            return None

        audio_b64 = _extract_audio_b64(response)
        if not audio_b64:
            logger.error("Could not find base64 audio in TTS response")
            return None
        return audio_b64

    except asyncio.TimeoutError:
        logger.error("TTS call timed out after %ss — falling back to browser speech", SARVAM_TIMEOUT_SECONDS)
        return None
    except ImportError:
        logger.error("sarvamai SDK not installed — skipping TTS")
        return None
    except Exception as exc:  # noqa: BLE001
        logger.error("TTS call failed: %s", exc)
        return None
