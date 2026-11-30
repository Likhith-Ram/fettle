"""
Family notification helper (Telegram Bot API).

Sends a concise summary built from ``family_card`` for YELLOW, RED, and
emergency check-ins when ``FAMILY_TG_TOKEN`` and ``FAMILY_TG_CHAT_ID`` are
configured. Returns ``False`` safely if unconfigured or on any network error.
"""
from __future__ import annotations

import logging
import os

import httpx

from config import ELDER_NAME

logger = logging.getLogger(__name__)


def format_family_notification(family_card: dict, elder_name: str | None = None) -> str:
    """Format a concise alert message from a generated *family_card*."""
    name = (elder_name or os.getenv("ELDER_NAME") or ELDER_NAME or "Elder").strip()
    headline = family_card.get("headline") or "Health check-in update"
    level = family_card.get("level") or "YELLOW"
    reasons = family_card.get("reasons") or []
    what_to_do = family_card.get("what_to_do") or []
    questions = family_card.get("doctor_questions") or []
    disclaimer = family_card.get("disclaimer") or "This is a guide, not a diagnosis. Please see a doctor."

    lines: list[str] = [
        f"Update on {name} [{level}]: {headline}",
    ]
    if reasons:
        lines.append("")
        lines.append("Key signals:")
        for r in reasons[:3]:
            lines.append(f"- {r}")
    if what_to_do:
        lines.append("")
        lines.append("What to do:")
        for step in what_to_do:
            lines.append(f"- {step}")
    if questions:
        lines.append("")
        lines.append("Questions for the doctor:")
        for idx, q in enumerate(questions[:2], start=1):
            lines.append(f"{idx}. {q}")

    lines.append("")
    lines.append(disclaimer)
    return "\n".join(lines)


async def notify_family(text: str) -> bool:
    """Send *text* to the configured Telegram chat. Returns True on HTTP 200."""
    token = (os.getenv("FAMILY_TG_TOKEN") or "").strip()
    chat_id = (os.getenv("FAMILY_TG_CHAT_ID") or "").strip()
    if not token or not chat_id or not text:
        return False
    if any(ch in token for ch in ("/", "?", "#", "\r", "\n", " ")):
        logger.warning("Invalid FAMILY_TG_TOKEN format")
        return False

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text},
            )
        if resp.status_code == 200:
            return True
        logger.warning("Telegram notify failed with status %s", resp.status_code)
        return False
    except Exception as exc:
        # Never log raw exception message: httpx embeds the full bot<token> URL.
        logger.warning("Telegram notify failed (%s)", type(exc).__name__)
        return False
