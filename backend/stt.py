"""
Speech-to-Text module using Sarvam Saaras v4.

Responsibilities:
  - Accept raw audio bytes, return {"transcript": str, "language": str}.
  - Auto-detect language (Saaras v4 handles this natively).
  - Never crash — all errors are caught and returned as safe fallback dicts.
  - MOCK_STT env flag enables offline testing without API calls.

This module ONLY transcribes. It never classifies, advises, or decides risk.
"""
from __future__ import annotations

import asyncio
import io
import logging
import os
import re
from pathlib import Path

from config import SARVAM_API_KEY, SARVAM_TIMEOUT_SECONDS, STT_MODE, STT_MODEL

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Safe fallback — returned on any error so callers never crash
# ---------------------------------------------------------------------------
_SAFE_FALLBACK: dict = {
    "transcript": "",
    "language": "unknown",
}


def _safe_error(error_msg: str) -> dict:
    """Return a fallback dict with an ``error`` key attached."""
    logger.error("STT error: %s", error_msg)
    return {**_SAFE_FALLBACK, "error": error_msg}


def _is_mock_stt() -> bool:
    """Return True when MOCK_STT is enabled via environment variable."""
    return os.getenv("MOCK_STT", "").strip().lower() in ("1", "true", "yes")


def _get_api_key() -> str:
    """Return the configured Sarvam API key."""
    if "SARVAM_API_KEY" in os.environ:
        return os.environ["SARVAM_API_KEY"]
    return SARVAM_API_KEY


def _normalize_lang_code(raw_code: str | None) -> str:
    """Convert BCP-47 tags like 'te-IN' or 'hi-IN' to short codes ('te', 'hi', 'en')."""
    if not raw_code:
        return "unknown"
    cleaned = str(raw_code).strip().lower().replace("_", "-")
    if cleaned in ("auto", "unknown", "none"):
        return cleaned
    short = cleaned.split("-", 1)[0]
    return short or "unknown"


_MOCK_RESPONSE: dict = {
    "transcript": (
        "I am 65 years old. I have had fever for 3 days. "
        "Two people in my house are also sick. "
        "I took a leftover tablet from my neighbour."
    ),
    "language": "en",
    "language_code": "en-IN",
}


def _sanitize_filename(filename: str | None) -> str:
    """Strip directory components and unsafe characters from uploaded filenames."""
    base = Path(filename or "audio.wav").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return (cleaned[:64] or "audio.wav") if cleaned else "audio.wav"


def _call_sarvam_stt(audio_bytes: bytes, filename: str, api_key: str):
    """Synchronous Sarvam SDK STT invocation (run inside worker thread)."""
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=api_key)
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = _sanitize_filename(filename)

    kwargs: dict = {
        "file": audio_file,
        "model": STT_MODEL,
    }
    if STT_MODEL.startswith("saaras"):
        kwargs["mode"] = STT_MODE
        kwargs["language_code"] = "unknown"

    try:
        try:
            return client.speech_to_text.transcribe(**kwargs)
        except TypeError:
            # Older SDK versions may not accept mode or language_code="unknown"
            audio_file.seek(0)
            return client.speech_to_text.transcribe(
                file=audio_file,
                model=STT_MODEL,
            )
    except AttributeError:
        # Fallback: legacy SDK naming (.convert instead of .transcribe)
        logger.warning("speech_to_text.transcribe() not found; trying .convert()")
        audio_file.seek(0)
        return client.speech_to_text.convert(
            file=audio_file,
            model=STT_MODEL,
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "audio.wav",
) -> dict:
    """Transcribe audio using Sarvam Saaras v4.

    Parameters
    ----------
    audio_bytes:
        Raw audio file content (WAV, MP3, WebM, OGG, FLAC, etc.).
    filename:
        Original filename — helps the SDK set the correct MIME type.

    Returns
    -------
    dict
        ``{"transcript": str, "language": str, "language_code": str}`` on success.
        ``{"transcript": "", "language": "unknown", "error": str}`` on failure.
    """
    if _is_mock_stt():
        logger.info("MOCK_STT enabled — returning canned transcript")
        return _MOCK_RESPONSE.copy()

    if not audio_bytes:
        return _safe_error("No audio data provided")

    api_key = _get_api_key()
    if not api_key:
        return _safe_error("SARVAM_API_KEY is not configured")

    try:
        response = await asyncio.wait_for(
            asyncio.to_thread(_call_sarvam_stt, audio_bytes, filename, api_key),
            timeout=SARVAM_TIMEOUT_SECONDS,
        )
        if response is None:
            return _safe_error("STT API returned None")

        transcript = ""
        if hasattr(response, "transcript"):
            transcript = response.transcript or ""
        elif isinstance(response, dict):
            transcript = response.get("transcript", "")
        else:
            transcript = str(response)

        raw_lang: str | None = None
        if isinstance(response, dict):
            raw_lang = (
                response.get("language_code")
                or response.get("language")
                or response.get("lang")
            )
        else:
            for attr in ("language_code", "language", "lang"):
                if hasattr(response, attr):
                    val = getattr(response, attr)
                    if val:
                        raw_lang = val
                        break

        short_lang = _normalize_lang_code(raw_lang)
        return {
            "transcript": transcript.strip(),
            "language": short_lang if short_lang != "unknown" else "en",
            "language_code": raw_lang or "auto",
        }

    except asyncio.TimeoutError:
        return _safe_error(f"Speech recognition timed out after {SARVAM_TIMEOUT_SECONDS}s")
    except ImportError:
        return _safe_error("Speech recognition module unavailable")
    except Exception as exc:  # noqa: BLE001
        logger.error("STT provider error: %s", exc)
        return _safe_error("Speech recognition failed — please try again")
