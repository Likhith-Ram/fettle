"""
Calm suggestion templates for the Voice Health Check-In system.

CRITICAL UX RULE: The elder NEVER sees RED/YELLOW/GREEN. They only get calm,
short suggestions. The internal risk level maps to a "suggestion tone" but the
elder never knows the internal level.

FORBIDDEN WORDS in elder text:
  RED, YELLOW, GREEN, WARNING, ALERT, DANGER, EMERGENCY, CRITICAL, SEVERE, ALARMING
No exclamation marks. Always end with reassurance. Never say "don't" — say
"let's ask the doctor first" instead.
"""
from __future__ import annotations

import re

from health_issues import get_doctor_questions_for_categories

# ─── Language normalization ────────────────────────────────────────────────────

_SUPPORTED_LANGS = {"en", "hi", "te"}


def normalize_language(language: str | None) -> str:
    """Normalize language codes like 'te-IN' or 'hi-IN' to 'en', 'hi', or 'te'."""
    if not language:
        return "en"
    code = str(language).strip().lower().replace("_", "-")
    short = code.split("-", 1)[0]
    return short if short in _SUPPORTED_LANGS else "en"


# ─── Elder suggestion templates (max 2-3 sentences, calm, simple) ──────────────

_ELDER_SUGGESTIONS: dict[str, dict[str, str]] = {
    "green": {
        "en": (
            "This sounds mild. Take some rest and drink warm water. "
            "If you still feel unwell tomorrow, please see a doctor. \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "hi": (
            "\u092F\u0939 \u0939\u0932\u094D\u0915\u093E \u0932\u0917 \u0930\u0939\u093E \u0939\u0948\u0964 "
            "\u0925\u094B\u0921\u093C\u093E \u0906\u0930\u093E\u092E \u0915\u0930\u0947\u0902 \u0914\u0930 \u0917\u0930\u092E \u092A\u093E\u0928\u0940 \u092A\u0940\u090F\u0902\u0964 "
            "\u0905\u0917\u0930 \u0915\u0932 \u092D\u0940 \u0924\u092C\u0940\u092F\u0924 \u0920\u0940\u0915 \u0928 \u0932\u0917\u0947 \u0924\u094B \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092E\u093F\u0932\u0947\u0902\u0964 \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "te": (
            "\u0C07\u0C26\u0C3F \u0C24\u0C15\u0C4D\u0C15\u0C41\u0C35 \u0C38\u0C2E\u0C38\u0C4D\u0C2F\u0C32\u0C3E \u0C09\u0C02\u0C26\u0C3F. "
            "\u0C15\u0C4A\u0C02\u0C1A\u0C46\u0C02 \u0C35\u0C3F\u0C36\u0C4D\u0C30\u0C3E\u0C02\u0C24\u0C3F \u0C24\u0C40\u0C38\u0C41\u0C15\u0C4B\u0C02\u0C21\u0C3F, \u0C35\u0C46\u0C1A\u0C4D\u0C1A\u0C28\u0C3F \u0C28\u0C40\u0C33\u0C4D\u0C33\u0C41 \u0C24\u0C3E\u0C17\u0C02\u0C21\u0C3F. "
            "\u0C30\u0C47\u0C2A\u0C41 \u0C15\u0C42\u0C21\u0C3E \u0C2C\u0C3E\u0C17\u0C41\u0C02\u0C21\u0C15\u0C2A\u0C4B\u0C24\u0C47 \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C1A\u0C42\u0C21\u0C02\u0C21\u0C3F. \U0001F64F"
        ),
    },
    "yellow": {
        "en": (
            "It is good to visit a doctor in a day or two. "
            "Let us ask the doctor before taking any old tablets. \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "hi": (
            "\u090F\u0915-\u0926\u094B \u0926\u093F\u0928 \u092E\u0947\u0902 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092E\u093F\u0932\u0928\u093E \u0905\u091A\u094D\u091B\u093E \u0930\u0939\u0947\u0917\u093E\u0964 "
            "\u0915\u094B\u0908 \u092D\u0940 \u092A\u0941\u0930\u093E\u0928\u0940 \u0926\u0935\u093E\u0908 \u0932\u0947\u0928\u0947 \u0938\u0947 \u092A\u0939\u0932\u0947 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092A\u0942\u091B\u0947\u0902\u0964 \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "te": (
            "\u0C12\u0C15\u0C1F\u0C3F \u0C30\u0C46\u0C02\u0C21\u0C41 \u0C30\u0C4B\u0C1C\u0C41\u0C32\u0C4D\u0C32\u0C4B \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C1A\u0C42\u0C21\u0C1F\u0C02 \u0C2E\u0C02\u0C1A\u0C3F\u0C26\u0C3F. "
            "\u0C2A\u0C3E\u0C24 \u0C2E\u0C3E\u0C24\u0C4D\u0C30\u0C32\u0C41 \u0C35\u0C47\u0C38\u0C41\u0C15\u0C4B\u0C15\u0C41\u0C02\u0C21\u0C3E \u0C2E\u0C41\u0C02\u0C26\u0C41 \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C05\u0C21\u0C17\u0C02\u0C21\u0C3F. \U0001F64F"
        ),
    },
    "red": {
        "en": (
            "Please see a doctor today, and rest comfortably until then. "
            "Let us ask the doctor before taking any tablet or injection. \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "hi": (
            "\u0915\u0943\u092A\u092F\u093E \u0906\u091C \u0939\u0940 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092E\u093F\u0932\u0947\u0902 \u0914\u0930 \u0924\u092C \u0924\u0915 \u0906\u0930\u093E\u092E \u0938\u0947 \u092C\u0948\u0920\u0947\u0902\u0964 "
            "\u0915\u094B\u0908 \u092D\u0940 \u0917\u094B\u0932\u0940 \u092F\u093E \u0907\u0902\u091C\u0947\u0915\u094D\u0936\u0928 \u0932\u0947\u0928\u0947 \u0938\u0947 \u092A\u0939\u0932\u0947 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092A\u0942\u091B\u0947\u0902\u0964 \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "te": (
            "\u0C26\u0C2F\u0C1A\u0C47\u0C38\u0C3F \u0C08\u0C30\u0C4B\u0C1C\u0C47 \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C1A\u0C42\u0C21\u0C02\u0C21\u0C3F, \u0C05\u0C02\u0C24\u0C35\u0C30\u0C15\u0C41 \u0C2A\u0C4D\u0C30\u0C36\u0C3E\u0C02\u0C24\u0C02\u0C17\u0C3E \u0C35\u0C3F\u0C36\u0C4D\u0C30\u0C3E\u0C02\u0C24\u0C3F \u0C24\u0C40\u0C38\u0C41\u0C15\u0C4B\u0C02\u0C21\u0C3F. "
            "\u0C0F \u0C2E\u0C3E\u0C24\u0C4D\u0C30 \u0C32\u0C47\u0C26\u0C3E \u0C07\u0C02\u0C1C\u0C46\u0C15\u0C4D\u0C37\u0C28\u0C4D \u0C2E\u0C41\u0C02\u0C26\u0C41 \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C05\u0C21\u0C17\u0C02\u0C21\u0C3F. \U0001F64F"
        ),
    },
    "emergency": {
        "en": (
            "Please sit down and stay calm. "
            "Ask someone near you to take you to the hospital now, or call 108. \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "hi": (
            "\u0915\u0943\u092A\u092F\u093E \u0906\u0930\u093E\u092E \u0938\u0947 \u092C\u0948\u0920 \u091C\u093E\u090F\u0902 \u0914\u0930 \u0936\u093E\u0902\u0924 \u0930\u0939\u0947\u0902\u0964 "
            "\u0905\u092A\u0928\u0947 \u092A\u093E\u0938 \u0915\u093F\u0938\u0940 \u0938\u0947 \u0905\u092D\u0940 \u0905\u0938\u094D\u092A\u0924\u093E\u0932 \u0932\u0947 \u091C\u093E\u0928\u0947 \u0915\u094B \u0915\u0939\u0947\u0902, \u092F\u093E 108 \u092A\u0930 \u0915\u0949\u0932 \u0915\u0930\u0947\u0902\u0964 \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "te": (
            "\u0C26\u0C2F\u0C1A\u0C47\u0C38\u0C3F \u0C15\u0C42\u0C30\u0C4D\u0C1A\u0C4A\u0C28\u0C3F \u0C2A\u0C4D\u0C30\u0C36\u0C3E\u0C02\u0C24\u0C02\u0C17\u0C3E \u0C09\u0C02\u0C21\u0C02\u0C21\u0C3F. "
            "\u0C2E\u0C40 \u0C26\u0C17\u0C4D\u0C17\u0C30\u0C32\u0C4B \u0C09\u0C28\u0C4D\u0C28\u0C35\u0C3E\u0C30\u0C3F\u0C28\u0C3F \u0C35\u0C46\u0C02\u0C1F\u0C28\u0C47 \u0C06\u0C38\u0C41\u0C2A\u0C24\u0C4D\u0C30\u0C3F\u0C15\u0C3F \u0C24\u0C40\u0C38\u0C41\u0C15\u0C46\u0C33\u0C4D\u0C33\u0C2E\u0C28\u0C3F \u0C1A\u0C46\u0C2A\u0C4D\u0C2A\u0C02\u0C21\u0C3F, \u0C32\u0C47\u0C26\u0C3E 108 \u0C15\u0C3F \u0C2B\u0C4B\u0C28\u0C4D \u0C1A\u0C47\u0C2F\u0C02\u0C21\u0C3F. \U0001F64F"
        ),
    },
    "crisis": {
        "en": (
            "You are not alone, and people care about you. "
            "Please sit with someone near you and call Tele-MANAS at 14416 or 108 to talk right now. \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "hi": (
            "\u0906\u092A \u0905\u0915\u0947\u0932\u0947 \u0928\u0939\u0940\u0902 \u0939\u0948\u0902, \u0939\u092E \u0906\u092A\u0915\u0940 \u092A\u0930\u0935\u093E\u0939 \u0915\u0930\u0924\u0947 \u0939\u0948\u0902\u0964 "
            "\u0915\u0943\u092A\u092F\u093E \u0905\u092A\u0928\u0947 \u092A\u093E\u0938 \u0915\u093F\u0938\u0940 \u0915\u0947 \u0938\u093E\u0925 \u092C\u0948\u0920\u0947\u0902 \u0914\u0930 \u0905\u092D\u0940 14416 \u092F\u093E 108 \u092A\u0930 \u092C\u093E\u0924 \u0915\u0930\u0947\u0902\u0964 \U0001F64F"
        ),
        # NEEDS NATIVE REVIEW
        "te": (
            "\u0C2E\u0C40\u0C30\u0C41 \u0C12\u0C02\u0C1F\u0C30\u0C3F\u0C17\u0C3E \u0C32\u0C47\u0C30\u0C41, \u0C2E\u0C40 \u0C15\u0C4B\u0C38\u0C02 \u0C2E\u0C40 \u0C35\u0C3E\u0C30\u0C41 \u0C09\u0C28\u0C4D\u0C28\u0C3E\u0C30\u0C41. "
            "\u0C26\u0C2F\u0C1A\u0C47\u0C38\u0C3F \u0C26\u0C17\u0C4D\u0C17\u0C30\u0C32\u0C4B \u0C09\u0C28\u0C4D\u0C28\u0C35\u0C3E\u0C30\u0C3F\u0C24\u0C4B \u0C09\u0C02\u0C21\u0C3F \u0C35\u0C46\u0C02\u0C1F\u0C28\u0C47 14416 \u0C32\u0C47\u0C26\u0C3E 108 \u0C15\u0C3F \u0C2B\u0C4B\u0C28\u0C4D \u0C1A\u0C47\u0C2F\u0C02\u0C21\u0C3F. \U0001F64F"
        ),
    },
}

_FAMILY_NOTIFIED_SUFFIX: dict[str, str] = {
    "en": "I have informed your family.",
    "hi": "\u092E\u0948\u0902\u0928\u0947 \u0906\u092A\u0915\u0947 \u092A\u0930\u093F\u0935\u093E\u0930 \u0915\u094B \u092C\u0924\u093E \u0926\u093F\u092F\u093E \u0939\u0948\u0964",  # NEEDS NATIVE REVIEW
    "te": "\u0C28\u0C47\u0C28\u0C41 \u0C2E\u0C40 \u0C15\u0C41\u0C1F\u0C41\u0C02\u0C2C\u0C3E\u0C28\u0C3F\u0C15\u0C3F \u0C24\u0C46\u0C32\u0C3F\u0C2F\u0C1C\u0C47\u0C36\u0C3E\u0C28\u0C41.",  # NEEDS NATIVE REVIEW
}

_UNCLEAR_ELDER_SUGGESTIONS: dict[str, str] = {
    "en": (
        "I could not hear clearly. Please tap the mic and try again slowly, "
        "or ask your family to help you check with a doctor. \U0001F64F"
    ),
    # NEEDS NATIVE REVIEW
    "hi": (
        "\u092E\u0948\u0902 \u0938\u093E\u092B \u0928\u0939\u0940\u0902 \u0938\u0941\u0928 \u092A\u093E\u092F\u093E\u0964 "
        "\u0915\u0943\u092A\u092F\u093E \u092B\u093F\u0930 \u0938\u0947 \u0927\u0940\u0930\u0947 \u092C\u094B\u0932\u0947\u0902, "
        "\u092F\u093E \u0905\u092A\u0928\u0947 \u092A\u0930\u093F\u0935\u093E\u0930 \u0915\u0940 \u092E\u0926\u0926 \u0938\u0947 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u091C\u093E\u0902\u091A \u0915\u0930\u093E\u090F\u0902\u0964 \U0001F64F"
    ),
    # NEEDS NATIVE REVIEW
    "te": (
        "\u0C28\u0C3E\u0C15\u0C41 \u0C38\u0C4D\u0C2A\u0C37\u0C4D\u0C1F\u0C02\u0C17\u0C3E \u0C35\u0C3F\u0C28\u0C2C\u0C21\u0C32\u0C47\u0C26\u0C41. "
        "\u0C26\u0C2F\u0C1A\u0C47\u0C38\u0C3F \u0C2E\u0C33\u0C4D\u0C33\u0C40 \u0C28\u0C46\u0C2E\u0C4D\u0C2E\u0C26\u0C3F\u0C17\u0C3E \u0C1A\u0C46\u0C2A\u0C4D\u0C2A\u0C02\u0C21\u0C3F, "
        "\u0C32\u0C47\u0C26\u0C3E \u0C2E\u0C40 \u0C15\u0C41\u0C1F\u0C41\u0C02\u0C2C\u0C02 \u0C38\u0C39\u0C3E\u0C2F\u0C02\u0C24\u0C4B \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C38\u0C02\u0C2A\u0C4D\u0C30\u0C26\u0C3F\u0C02\u0C1A\u0C02\u0C21\u0C3F. \U0001F64F"
    ),
}


# ─── Family card headlines ─────────────────────────────────────────────────────

_FAMILY_HEADLINES: dict[str, dict[str, str]] = {
    "green": {
        "en": "Low concern — likely mild symptoms",
        "hi": "\u0915\u092E \u091A\u093F\u0902\u0924\u093E — \u0938\u0902\u092D\u0935\u0924\u0903 \u0939\u0932\u094D\u0915\u0947 \u0932\u0915\u094D\u0937\u0923",  # NEEDS NATIVE REVIEW
        "te": "\u0C24\u0C15\u0C4D\u0C15\u0C41\u0C35 \u0C06\u0C02\u0C26\u0C4B\u0C33\u0C28 — \u0C38\u0C4D\u0C35\u0C32\u0C4D\u0C2A \u0C32\u0C15\u0C4D\u0C37\u0C23\u0C3E\u0C32\u0C41",  # NEEDS NATIVE REVIEW
    },
    "yellow": {
        "en": "Moderate concern — doctor visit recommended soon",
        "hi": "\u092E\u0927\u094D\u092F\u092E \u091A\u093F\u0902\u0924\u093E — \u091C\u0932\u094D\u0926\u0940 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092E\u093F\u0932\u0947\u0902",  # NEEDS NATIVE REVIEW
        "te": "\u0C2E\u0C27\u0C4D\u0C2F\u0C38\u0C4D\u0C25 \u0C06\u0C02\u0C26\u0C4B\u0C33\u0C28 — \u0C24\u0C4D\u0C35\u0C30\u0C32\u0C4B \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C1A\u0C42\u0C21\u0C02\u0C21\u0C3F",  # NEEDS NATIVE REVIEW
    },
    "red": {
        "en": "High concern — please see a doctor today",
        "hi": "\u0905\u0927\u093F\u0915 \u091A\u093F\u0902\u0924\u093E — \u0906\u091C \u0939\u0940 \u0921\u0949\u0915\u094D\u091F\u0930 \u0938\u0947 \u092E\u093F\u0932\u0947\u0902",  # NEEDS NATIVE REVIEW
        "te": "\u0C0E\u0C15\u0C4D\u0C15\u0C41\u0C35 \u0C06\u0C02\u0C26\u0C4B\u0C33\u0C28 — \u0C08\u0C30\u0C4B\u0C1C\u0C47 \u0C21\u0C3E\u0C15\u0C4D\u0C1F\u0C30\u0C4D\u200C\u0C28\u0C3F \u0C1A\u0C42\u0C21\u0C02\u0C21\u0C3F",  # NEEDS NATIVE REVIEW
    },
    "emergency": {
        "en": "Urgent — go to hospital now / call 108",
        "hi": "\u0924\u0924\u094D\u0915\u093E\u0932 — \u0905\u092D\u0940 \u0905\u0938\u094D\u092A\u0924\u093E\u0932 \u091C\u093E\u090F\u0902 / 108 \u092A\u0930 \u0915\u0949\u0932 \u0915\u0930\u0947\u0902",  # NEEDS NATIVE REVIEW
        "te": "\u0C24\u0C15\u0C4D\u0C37\u0C23\u0C2E\u0C47 — \u0C35\u0C46\u0C02\u0C1F\u0C28\u0C47 \u0C06\u0C38\u0C41\u0C2A\u0C24\u0C4D\u0C30\u0C3F\u0C15\u0C3F \u0C35\u0C46\u0C33\u0C4D\u0C33\u0C02\u0C21\u0C3F / 108 \u0C15\u0C3F \u0C2B\u0C4B\u0C28\u0C4D \u0C1A\u0C47\u0C2F\u0C02\u0C21\u0C3F",  # NEEDS NATIVE REVIEW
    },
    "crisis": {
        "en": "Urgent emotional distress — call them and connect with Tele-MANAS (14416) now",
        "hi": "\u0924\u0924\u094D\u0915\u093E\u0932 \u092E\u093E\u0928\u0938\u093F\u0915 \u0938\u0939\u093E\u092F\u0924\u093E — \u0905\u092D\u0940 \u092C\u093E\u0924 \u0915\u0930\u0947\u0902 \u0914\u0930 \u091F\u0947\u0932\u0940-\u092E\u093E\u0928\u0938 (14416) \u0938\u0947 \u091C\u0941\u0921\u093C\u0947\u0902",  # NEEDS NATIVE REVIEW
        "te": "\u0C24\u0C15\u0C4D\u0C37\u0C23 \u0C2E\u0C3E\u0C28\u0C38\u0C3F\u0C15 \u0C38\u0C39\u0C3E\u0C2F\u0C02 — \u0C35\u0C46\u0C02\u0C1F\u0C28\u0C47 \u0C2E\u0C3E\u0C1F\u0C4D\u0C32\u0C3E\u0C21\u0C02\u0C21\u0C3F / Tele-MANAS (14416)",  # NEEDS NATIVE REVIEW
    },
}

_UNCLEAR_HEADLINES: dict[str, str] = {
    "en": "Needs retry or check-in — recording was unclear or unrecognized",
    "hi": "\u0926\u094B\u092C\u093E\u0930\u093E \u091C\u093E\u0902\u091A \u0915\u0930\u0947\u0902 — \u0906\u0935\u093E\u091C\u093C \u0938\u093E\u092B \u0928\u0939\u0940\u0902 \u0925\u0940 \u092F\u093E \u0932\u0915\u094D\u0937\u0923 \u0905\u0932\u0917 \u0925\u0947",  # NEEDS NATIVE REVIEW
    "te": "\u0C2E\u0C33\u0C4D\u0C33\u0C40 \u0C2A\u0C4D\u0C30\u0C2F\u0C24\u0C4D\u0C28\u0C3F\u0C02\u0C1A\u0C02\u0C21\u0C3F — \u0C2E\u0C3E\u0C1F \u0C38\u0C4D\u0C2A\u0C37\u0C4D\u0C1F\u0C02\u0C17\u0C3E \u0C35\u0C3F\u0C28\u0C2C\u0C21\u0C32\u0C47\u0C26\u0C41",  # NEEDS NATIVE REVIEW
}


# ─── What-to-do actions ────────────────────────────────────────────────────────

_WHAT_TO_DO: dict[str, dict[str, list[str]]] = {
    "green": {
        "en": [
            "Monitor symptoms at home for 24 hours.",
            "Ensure they drink warm fluids and rest well.",
        ],
        # NEEDS NATIVE REVIEW
        "hi": [
            "24 घंटे तक घर पर लक्षणों पर नज़र रखें।",
            "सुनिश्चित करें कि वे गुनगुना पानी पिएं और अच्छी तरह आराम करें।",
        ],
        # NEEDS NATIVE REVIEW
        "te": [
            "24 గంటల పాటు ఇంట్లోనే లక్షణాలను గమనించండి.",
            "వెచ్చని నీరు త్రాగేలా మరియు బాగా విశ్రాంతి తీసుకునేలా చూడండి.",
        ],
    },
    "yellow": {
        "en": [
            "Schedule a doctor visit within 1-2 days.",
            "Ask the doctor before giving any leftover tablets or home medicines.",
        ],
        # NEEDS NATIVE REVIEW
        "hi": [
            "1-2 दिनों के भीतर डॉक्टर से मिलने का समय तय करें।",
            "कोई भी पुरानी गोली या घरेलू दवा देने से पहले डॉक्टर से पूछें।",
        ],
        # NEEDS NATIVE REVIEW
        "te": [
            "1-2 రోజుల్లో డాక్టర్‌ను కలిసేలా ఏర్పాటు చేయండి.",
            "పాత మాత్రలు లేదా ఇంటి మందులు ఇచ్చే ముందు డాక్టర్‌ని అడగండి.",
        ],
    },
    "red": {
        "en": [
            "Visit a doctor or clinic today.",
            "If symptoms worsen before the visit, go to the nearest hospital.",
        ],
        # NEEDS NATIVE REVIEW
        "hi": [
            "आज ही डॉक्टर या क्लिनिक जाकर दिखाएं।",
            "यदि डॉक्टर से मिलने से पहले लक्षण बढ़ें, तो नजदीकी अस्पताल जाएं।",
        ],
        # NEEDS NATIVE REVIEW
        "te": [
            "ఈరోజే డాక్టర్‌ను లేదా క్లినిక్‌ను సందర్శించండి.",
            "డాక్టర్‌ను కలిసేలోపు లక్షణాలు ఎక్కువైతే దగ్గరలోని ఆసుపత్రికి వెళ్ళండి.",
        ],
    },
    "emergency": {
        "en": [
            "Call them right now. If they do not answer or sound confused, call 108 or send someone immediately.",
            "Take them to the nearest hospital now. Do not wait for a clinic slot, and give no medicine unless 108 or a doctor says so.",
        ],
        # NEEDS NATIVE REVIEW
        "hi": [
            "उन्हें अभी कॉल करें। यदि वे जवाब न दें या घबराए लगें, तो तुरंत 108 पर कॉल करें या किसी को भेजें।",
            "उन्हें अभी नजदीकी अस्पताल ले जाएं। क्लिनिक के समय का इंतज़ार न करें, और 108 या डॉक्टर के कहे बिना कोई दवा न दें।",
        ],
        # NEEDS NATIVE REVIEW
        "te": [
            "వారికి వెంటనే ఫోన్ చేయండి. సమాధానం ఇవ్వకపోతే లేదా అయోమయంగా ఉంటే, వెంటనే 108 కి కాల్ చేయండి లేదా ఎవరినైనా పంపండి.",
            "వారిని వెంటనే దగ్గరలోని ఆసుపత్రికి తీసుకెళ్ళండి. క్లినిక్ సమయం కోసం వేచి ఉండకండి, 108 లేదా డాక్టర్ చెప్పే వరకు ఏ మందు ఇవ్వకండి.",
        ],
    },
    "crisis": {
        "en": [
            "Call them immediately and ensure someone stays with them in person.",
            "Contact India's free 24x7 mental health helpline Tele-MANAS at 14416 (or 108 if in immediate danger).",
        ],
        # NEEDS NATIVE REVIEW
        "hi": [
            "उन्हें तुरंत कॉल करें और सुनिश्चित करें कि कोई उनके पास रहे।",
            "भारत की 24x7 मुफ्त मानसिक स्वास्थ्य हेल्पलाइन टेली-मानस (14416) या 108 पर संपर्क करें।",
        ],
        # NEEDS NATIVE REVIEW
        "te": [
            "వారికి వెంటనే ఫోన్ చేసి ఎవరైనా దగ్గర ఉండేలా చూడండి.",
            "24x7 ఉచిత మానసిక ఆరోగ్య హెల్ప్‌లైన్ Tele-MANAS (14416) లేదా 108 ను సంప్రదించండి.",
        ],
    },
}

_UNCLEAR_WHAT_TO_DO: dict[str, list[str]] = {
    "en": [
        "Help them record a clear 10-15 second check-in, or call them to ask how they feel.",
        "If they seem unwell or mention unusual symptoms, arrange a doctor check-up to be safe.",
    ],
    # NEEDS NATIVE REVIEW
    "hi": [
        "10-15 सेकंड की साफ आवाज़ रिकॉर्ड करने में उनकी मदद करें, या कॉल करके उनका हाल पूछें।",
        "यदि वे अस्वस्थ लगें या असामान्य लक्षण बताएं, तो सुरक्षा के लिए डॉक्टर से जांच कराएं।",
    ],
    # NEEDS NATIVE REVIEW
    "te": [
        "10-15 సెకన్ల స్పష్టమైన వాయిస్ రికార్డ్ చేయడంలో సహాయం చేయండి, లేదా ఫోన్ చేసి ఎలా ఉన్నారో అడగండి.",
        "వారు అనారోగ్యంగా కనిపిస్తే లేదా కొత్త లక్షణాలు చెబితే, జాగ్రత్తగా డాక్టర్‌తో పరీక్ష చేయించండి.",
    ],
}


# ─── Doctor question pool ─────────────────────────────────────────────────────

_DOCTOR_QUESTION_POOL: dict[str, str] = {
    "medicine": (
        "Is it safe to take this leftover tablet for this problem, "
        "and which medicine, if any, is right?"
    ),
    "injection": (
        "Is an injection really needed, or is there an oral option? "
        "What is it for?"
    ),
    "tests": (
        "After several days of feeling unwell, should we do a blood test "
        "to find the cause?"
    ),
    "household": (
        "Since others at home are also sick, could this be spreading? "
        "What should we watch for?"
    ),
    "general": (
        "What warning signs over the next 24 hours mean we should visit "
        "a clinic immediately?"
    ),
}

_DOCTOR_QUESTION_POOL_I18N: dict[str, dict[str, str]] = {
    # NEEDS NATIVE REVIEW
    "hi": {
        "medicine": (
            "क्या इस समस्या के लिए यह पुरानी गोली लेना सुरक्षित है, "
            "और यदि ज़रूरत हो तो कौन सी दवा सही रहेगी?"
        ),
        "injection": (
            "क्या वास्तव में इंजेक्शन की ज़रूरत है, या खाने की दवा का विकल्प है? "
            "यह किसलिए है?"
        ),
        "tests": (
            "कई दिनों से तबीयत ठीक न होने पर, क्या कारण जानने के लिए "
            "खून की जांच करानी चाहिए?"
        ),
        "household": (
            "चूंकि घर में अन्य लोग भी बीमार हैं, क्या यह फैल सकता है? "
            "हमें किन बातों पर ध्यान देना चाहिए?"
        ),
        "general": (
            "अगले 24 घंटों में ऐसे कौन से लक्षण दिखने पर हमें तुरंत "
            "क्लिनिक जाना चाहिए?"
        ),
        "age_meds": (
            "क्या उनकी उम्र या नियमित दवाओं के कारण आज की जांच में "
            "किसी विशेष बदलाव की ज़रूरत है?"
        ),
    },
    # NEEDS NATIVE REVIEW
    "te": {
        "medicine": (
            "ఈ సమస్యకు ఈ పాత మాత్ర వేసుకోవడం సురక్షితమేనా, "
            "అవసరమైతే ఏ మందు సరైనది?"
        ),
        "injection": (
            "నిజంగా ఇంజెక్షన్ అవసరమా, లేక నోటి ద్వారా తీసుకునే మందు ఉందా? "
            "ఇది దేని కోసం?"
        ),
        "tests": (
            "చాలా రోజులుగా బాగాలేకపోవడం వల్ల కారణం తెలుసుకోవడానికి "
            "రక్త పరీక్ష చేయించాలా?"
        ),
        "household": (
            "ఇంట్లో ఇతరులు కూడా అనారోగ్యంతో ఉన్నందున ఇది వ్యాపించే అవకాశం ఉందా? "
            "మనం ఏమి గమనించాలి?"
        ),
        "general": (
            "రాబోయే 24 గంటల్లో ఎలాంటి లక్షణాలు కనిపిస్తే వెంటనే "
            "క్లినిక్‌కు వెళ్ళాలి?"
        ),
        "age_meds": (
            "వారి వయసు లేదా రోజూ వాడే మందుల వల్ల ఈరోజు చేయాల్సిన "
            "పరీక్షల్లో ఏమైనా మార్పు ఉంటుందా?"
        ),
    },
}

# Map category IDs to relevant pool keys for smarter question picking
_CATEGORY_QUESTION_HINTS: dict[str, list[str]] = {
    "fever_vector": ["tests", "medicine"],
    "respiratory": ["tests", "household"],
    "gastrointestinal": ["medicine", "tests"],
    "cardiac": ["tests", "injection"],
    "neurological": ["tests", "general"],
    "metabolic_endocrine": ["tests", "medicine"],
    "urinary_renal": ["tests", "medicine"],
    "musculoskeletal_trauma": ["injection", "general"],
    "skin_allergic": ["medicine", "general"],
    "ent_eye_oral": ["medicine", "general"],
    "bites_toxic": ["injection", "general"],
}

_DISCLAIMER = "This is a guide, not a diagnosis. Please see a doctor."
_DISCLAIMER_LOCAL: dict[str, str] = {
    # NEEDS NATIVE REVIEW
    "hi": "यह केवल एक मार्गदर्शन है, चिकित्सीय निदान नहीं। कृपया डॉक्टर को दिखाएं।",
    # NEEDS NATIVE REVIEW
    "te": "ఇది కేవలం మార్గదర్శకం మాత్రమే, వైద్య నిర్ధారణ కాదు. దయచేసి డాక్టర్‌ను సంప్రదించండి.",
}


# ─── Forbidden word guard ─────────────────────────────────────────────────────

_FORBIDDEN_WORDS = {
    "red", "yellow", "green", "warning", "alert", "danger",
    "emergency", "critical", "severe", "alarming",
}


def _sanitize_elder_text(text: str) -> str:
    """Remove forbidden words and exclamation marks from elder-facing text."""
    sanitized = text.replace("!", ".")
    for word in _FORBIDDEN_WORDS:
        sanitized = re.sub(
            rf"\b{re.escape(word)}\b", "", sanitized, flags=re.IGNORECASE
        )
    sanitized = re.sub(r"  +", " ", sanitized).strip()
    return sanitized


# ─── Public API ────────────────────────────────────────────────────────────────

def get_elder_suggestion(
    level: str,
    language: str = "en",
    *,
    unclear: bool = False,
    family_notified: bool = False,
) -> str:
    """Return calm spoken suggestion text for the elder. Max 2 tips.

    Parameters
    ----------
    level : str
        Internal risk level: ``"green"``, ``"yellow"``, ``"red"``, or ``"emergency"``.
    language : str
        Language code: ``"en"``, ``"hi"``, ``"te"`` (or BCP-47 like ``"te-IN"``).
    unclear : bool
        When True, returns the calm "please try again" suggestion.
    family_notified : bool
        When True, appends a calm line confirming the family was informed.
    """
    lang = normalize_language(language)
    if unclear:
        text = _UNCLEAR_ELDER_SUGGESTIONS.get(lang, _UNCLEAR_ELDER_SUGGESTIONS["en"])
    else:
        lvl = level.lower().strip()
        suggestions = _ELDER_SUGGESTIONS.get(lvl, _ELDER_SUGGESTIONS["yellow"])
        text = suggestions.get(lang, suggestions["en"])

    if family_notified:
        suffix = _FAMILY_NOTIFIED_SUFFIX.get(lang, _FAMILY_NOTIFIED_SUFFIX["en"])
        if "\U0001F64F" in text:
            text = text.replace("\U0001F64F", f"{suffix} \U0001F64F")
        else:
            text = f"{text} {suffix}"

    return _sanitize_elder_text(text)


def _pick_doctor_questions(
    categories: list[str],
    extracted: dict | None = None,
    language: str = "en",
) -> list[str]:
    """Pick exactly 2 doctor questions from triggers and matched categories."""
    lang = normalize_language(language)
    pool = _DOCTOR_QUESTION_POOL_I18N.get(lang, _DOCTOR_QUESTION_POOL)
    questions: list[str] = []
    seen: set[str] = set()

    def _add(q: str) -> None:
        if q and q not in seen and len(questions) < 2:
            seen.add(q)
            questions.append(q)

    # 1. Trigger-specific questions from extracted facts
    if extracted:
        med = str(extracted.get("medicine_mentioned") or "").lower()
        hh_count = extracted.get("household_sick_count")
        days = extracted.get("symptom_days")

        if med == "leftover_pill":
            _add(pool["medicine"])
        elif med == "injection":
            _add(pool["injection"])

        if isinstance(hh_count, int) and hh_count >= 2:
            _add(pool["household"])

        if isinstance(days, int) and days >= 3:
            _add(pool["tests"])

    # 2. Category-specific questions from health_issues (English JSON taxonomy)
    if lang == "en":
        for q in get_doctor_questions_for_categories(categories):
            _add(q)

    # 3. Hint-based pool fallback (works across en, hi, te)
    for cat_id in categories:
        if len(questions) >= 2:
            break
        for key in _CATEGORY_QUESTION_HINTS.get(cat_id, ["general"]):
            _add(pool.get(key, ""))

    # 4. General fallback
    _add(pool["general"])
    _add(
        pool.get(
            "age_meds",
            "Could their age or regular medicines change what check-up is needed today?",
        )
    )

    return questions[:2]


def get_family_card(
    level: str,
    score: int,
    reasons: list[str],
    not_stated: list[str],
    categories: list[str],
    language: str = "en",
    *,
    extracted: dict | None = None,
    unclear: bool = False,
) -> dict:
    """Return family card dict for the adult family member."""
    lvl = level.lower().strip()
    lang = normalize_language(language)

    if unclear:
        headline = _UNCLEAR_HEADLINES.get(lang, _UNCLEAR_HEADLINES["en"])
        actions = list(_UNCLEAR_WHAT_TO_DO.get(lang, _UNCLEAR_WHAT_TO_DO["en"]))
    else:
        headlines = _FAMILY_HEADLINES.get(lvl, _FAMILY_HEADLINES["yellow"])
        headline = headlines.get(lang, headlines["en"])
        actions_by_lang = _WHAT_TO_DO.get(lvl, _WHAT_TO_DO["yellow"])
        actions = list(actions_by_lang.get(lang, actions_by_lang["en"]))

    display_reasons = reasons[:3] if reasons else ["No specific escalation factors triggered."]
    doctor_questions = _pick_doctor_questions(
        categories, extracted=extracted, language=lang
    )

    card_level = "RED" if lvl in ("emergency", "crisis") else lvl.upper()
    card = {
        "headline": headline,
        "level": card_level,
        "score": score,
        "reasons": display_reasons,
        "what_to_do": actions,
        "doctor_questions": doctor_questions,
        "not_stated": not_stated,
        "disclaimer": _DISCLAIMER,
    }
    if lang in _DISCLAIMER_LOCAL:
        card["disclaimer_local"] = _DISCLAIMER_LOCAL[lang]
    return card
