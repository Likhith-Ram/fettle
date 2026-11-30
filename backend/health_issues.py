"""
Pure-Python taxonomy of discrete diseases, infections, and health issues
relevant to Indian elders and families.

No diagnosis, no drug names, no dosing advice. Categories serve strictly as
triage and symptom domains for safe routing and family doctor questions.
Stdlib only (dataclasses, re, json, pathlib).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


# ─── Data model ────────────────────────────────────────────────────────────────

@dataclass
class HealthCategory:
    """A triage and symptom domain covering related conditions."""

    id: str
    name: str
    common_conditions: list[str]
    symptom_keywords: list[str]
    attention_keywords: list[str] = field(default_factory=list)
    danger_symptoms: dict[str, list[str]] = field(default_factory=dict)
    moderate_escalations: dict[str, list[str]] = field(default_factory=dict)
    doctor_questions: list[str] = field(default_factory=list)


# ─── Knowledge file paths ─────────────────────────────────────────────────────

_KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"
_CATEGORIES_PATH = _KNOWLEDGE_DIR / "health_categories.json"
_CUSTOM_ALERTS_PATH = _KNOWLEDGE_DIR / "custom_alerts.json"


# ─── Loader ────────────────────────────────────────────────────────────────────

def _load_categories_from_json(path: Path) -> list[HealthCategory]:
    """Read and shape-validate a JSON array of category objects."""
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, list):
        raise TypeError(f"{path.name} must contain a JSON array")

    categories: list[HealthCategory] = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise TypeError(f"Category entry in {path.name} must be an object")
        keywords = entry.get("symptom_keywords")
        if keywords is None:
            keywords = entry.get("trigger_keywords", [])
        attention = entry.get("attention_keywords", [])
        dangers = entry.get("danger_symptoms", {})
        escalations = entry.get("moderate_escalations", {})
        common = entry.get("common_conditions", [])
        questions = entry.get("doctor_questions", [])

        if not isinstance(keywords, list) or not isinstance(attention, list):
            raise TypeError(f"Keywords must be lists in {entry.get('id', '?')}")
        if not isinstance(dangers, dict) or not isinstance(escalations, dict):
            raise TypeError(f"dangers/escalations must be dicts in {entry.get('id', '?')}")

        categories.append(
            HealthCategory(
                id=str(entry["id"]),
                name=str(entry["name"]),
                common_conditions=list(common) if isinstance(common, list) else [],
                symptom_keywords=list(keywords),
                attention_keywords=list(attention),
                danger_symptoms=dangers,
                moderate_escalations=escalations,
                doctor_questions=list(questions) if isinstance(questions, list) else [],
            )
        )
    return categories


def _load_custom_alerts(path: Path) -> list[HealthCategory]:
    """Load custom alert categories from JSON, logging and returning [] on error."""
    if not path.exists():
        return []
    try:
        return _load_categories_from_json(path)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        logger.warning("Failed to load custom alerts from %s: %s", path, exc)
        return []


def _build_index(categories: list[HealthCategory]) -> dict[str, HealthCategory]:
    """Return a dict mapping category id → HealthCategory."""
    return {c.id: c for c in categories}


def _extend_category(base_cat: HealthCategory, custom_cat: HealthCategory) -> HealthCategory:
    """Return a new HealthCategory merging custom triggers into an existing base category."""
    merged_dangers = {k: list(v) for k, v in base_cat.danger_symptoms.items()}
    for k, v in custom_cat.danger_symptoms.items():
        if isinstance(v, list):
            merged_dangers.setdefault(k, [])
            for item in v:
                if item not in merged_dangers[k]:
                    merged_dangers[k].append(item)

    merged_esc = {k: list(v) for k, v in base_cat.moderate_escalations.items()}
    for k, v in custom_cat.moderate_escalations.items():
        if isinstance(v, list):
            merged_esc.setdefault(k, [])
            for item in v:
                if item not in merged_esc[k]:
                    merged_esc[k].append(item)

    return HealthCategory(
        id=base_cat.id,
        name=base_cat.name,
        common_conditions=list(dict.fromkeys([*base_cat.common_conditions, *custom_cat.common_conditions])),
        symptom_keywords=list(dict.fromkeys([*base_cat.symptom_keywords, *custom_cat.symptom_keywords])),
        attention_keywords=list(dict.fromkeys([*base_cat.attention_keywords, *custom_cat.attention_keywords])),
        danger_symptoms=merged_dangers,
        moderate_escalations=merged_esc,
        doctor_questions=list(dict.fromkeys([*base_cat.doctor_questions, *custom_cat.doctor_questions])),
    )


def _merge_categories(
    base: list[HealthCategory],
    custom: list[HealthCategory],
) -> list[HealthCategory]:
    """Merge custom alerts into the base list, extending existing categories if IDs match."""
    merged = list(base)
    by_id = {c.id: idx for idx, c in enumerate(merged)}
    for cat in custom:
        if cat.id in by_id:
            logger.info("Custom alert extends existing category %r", cat.id)
            idx = by_id[cat.id]
            merged[idx] = _extend_category(merged[idx], cat)
        else:
            by_id[cat.id] = len(merged)
            merged.append(cat)
    return merged


def _get_knowledge_mtimes() -> tuple[int, int]:
    """Return mtime_ns for base categories and custom alerts files."""
    cat_mtime = _CATEGORIES_PATH.stat().st_mtime_ns if _CATEGORIES_PATH.exists() else 0
    alert_mtime = _CUSTOM_ALERTS_PATH.stat().st_mtime_ns if _CUSTOM_ALERTS_PATH.exists() else 0
    return (cat_mtime, alert_mtime)


# ─── Initial load ──────────────────────────────────────────────────────────────

HEALTH_CATEGORIES: list[HealthCategory] = _merge_categories(
    _load_categories_from_json(_CATEGORIES_PATH),
    _load_custom_alerts(_CUSTOM_ALERTS_PATH),
)

_CATEGORY_BY_ID: dict[str, HealthCategory] = _build_index(HEALTH_CATEGORIES)
_LOADED_MTIMES: tuple[int, int] = _get_knowledge_mtimes()

_GENERAL_DOCTOR_QUESTIONS: list[str] = [
    "What warning signs over the next 24 hours mean we should visit a clinic immediately?",
    "Do their age and existing health conditions mean an early check-up is safer?",
]


# ─── Hot-reload ────────────────────────────────────────────────────────────────

def reload_knowledge() -> None:
    """Re-read the JSON knowledge files safely, keeping previous taxonomy on error."""
    global HEALTH_CATEGORIES, _CATEGORY_BY_ID, _LOADED_MTIMES  # noqa: PLW0603

    try:
        base = _load_categories_from_json(_CATEGORIES_PATH)
        custom = _load_custom_alerts(_CUSTOM_ALERTS_PATH)
    except Exception:
        logger.exception("Knowledge reload failed — keeping previous taxonomy")
        _LOADED_MTIMES = _get_knowledge_mtimes()
        return

    HEALTH_CATEGORIES = _merge_categories(base, custom)
    _CATEGORY_BY_ID = _build_index(HEALTH_CATEGORIES)
    _LOADED_MTIMES = _get_knowledge_mtimes()


def _ensure_fresh_knowledge() -> None:
    """Auto-reload JSON knowledge files if they changed on disk."""
    if _get_knowledge_mtimes() != _LOADED_MTIMES:
        reload_knowledge()


# ─── Matching helpers ──────────────────────────────────────────────────────────

_STOP = {"with", "and", "or", "of", "in", "to", "the", "a", "on", "from", "after"}


def normalize_text(text: str) -> str:
    """Lowercase, normalize curly quotes, and collapse whitespace."""
    if not text:
        return ""
    cleaned = str(text).replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", " ", cleaned.lower()).strip()


def _words(s: str) -> set[str]:
    """Extract normalized word tokens minus stop words."""
    return set(re.findall(r"\w+", normalize_text(s))) - _STOP


def _phrase_matches(phrase: str, text: str) -> bool:
    """Return True if *phrase* matches inside *text* at non-word boundaries."""
    norm_phrase = normalize_text(phrase)
    norm_text = normalize_text(text)
    if not norm_phrase or not norm_text:
        return False

    # Use (?<!\w) / (?!\w) so both single words and multi-word or punctuated
    # phrases match cleanly without matching inside unrelated words.
    pattern = r"(?<!\w)" + re.escape(norm_phrase) + r"(?!\w)"
    return re.search(pattern, norm_text) is not None


def _collect_texts(extracted: dict, keys: tuple[str, ...]) -> list[str]:
    """Collect normalized non-empty strings from selected *extracted* fields."""
    texts: list[str] = []
    for key in keys:
        value = extracted.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            norm = normalize_text(value)
            if norm:
                texts.append(norm)
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                if item is None:
                    continue
                norm = normalize_text(str(item))
                if norm:
                    texts.append(norm)
    return texts


def _any_phrase_matches(phrases: list[str], texts: list[str]) -> str | None:
    """Return the first matching phrase (substring or cross-symptom word set), or None."""
    blob = set().union(*(_words(t) for t in texts)) if texts else set()
    for phrase in phrases:
        norm = normalize_text(phrase)
        if not norm:
            continue
        if any(_phrase_matches(norm, t) for t in texts):
            return norm
        pw = _words(norm)
        if len(pw) >= 2 and pw <= blob:
            return norm
    return None


# ─── Public matching API ───────────────────────────────────────────────────────

def match_categories(extracted: dict) -> list[str]:
    """Return ordered, deduplicated category IDs matching *extracted*.

    Inspects ``primary_complaint``, ``symptoms``, and ``danger_symptoms``.
    Returns ``["general"]`` if no category matches.
    """
    _ensure_fresh_knowledge()
    texts = _collect_texts(extracted, ("primary_complaint", "symptoms", "danger_symptoms"))
    if not texts:
        return ["general"]

    matched: list[str] = []
    for cat in HEALTH_CATEGORIES:
        candidate_phrases: list[str] = [*cat.symptom_keywords, *cat.attention_keywords]
        for canonical, aliases in cat.danger_symptoms.items():
            candidate_phrases.append(canonical)
            candidate_phrases.extend(aliases)
        for canonical, aliases in cat.moderate_escalations.items():
            candidate_phrases.append(canonical)
            candidate_phrases.extend(aliases)

        if _any_phrase_matches(candidate_phrases, texts) is not None:
            if cat.id not in matched:
                matched.append(cat.id)

    return matched if matched else ["general"]


def match_danger_symptoms(
    extracted: dict,
    extra_danger_list: list[str] | None = None,
) -> list[str]:
    """Match danger symptoms across taxonomy categories and *extra_danger_list*.

    Checks ``danger_symptoms``, ``symptoms``, and ``primary_complaint`` against
    all category danger definitions (canonical + aliases) and *extra_danger_list*.
    Returns a deduplicated list of canonical matched danger names in order.
    """
    _ensure_fresh_knowledge()
    texts = _collect_texts(extracted, ("danger_symptoms", "symptoms", "primary_complaint"))
    if not texts:
        return []

    matched: list[str] = []
    seen_canonicals: set[str] = set()
    matched_trigger_phrases: set[str] = set()

    for cat in HEALTH_CATEGORIES:
        for canonical, aliases in cat.danger_symptoms.items():
            phrases = [canonical, *aliases]
            hit = _any_phrase_matches(phrases, texts)
            if hit is not None:
                norm_canonical = normalize_text(canonical)
                matched_trigger_phrases.add(hit)
                if norm_canonical not in seen_canonicals:
                    seen_canonicals.add(norm_canonical)
                    matched.append(canonical)

    if extra_danger_list:
        for danger in extra_danger_list:
            norm_danger = normalize_text(danger)
            if (
                not norm_danger
                or norm_danger in seen_canonicals
                or norm_danger in matched_trigger_phrases
                or any(_phrase_matches(norm_danger, c) for c in seen_canonicals)
            ):
                continue
            if _any_phrase_matches([danger], texts) is not None:
                seen_canonicals.add(norm_danger)
                matched.append(danger)

    return matched


def match_escalations(extracted: dict) -> list[str]:
    """Return deduplicated moderate escalation reasons matching *extracted*.

    Checks ``symptoms`` and ``primary_complaint`` against all category
    ``moderate_escalations``.
    """
    _ensure_fresh_knowledge()
    texts = _collect_texts(extracted, ("symptoms", "primary_complaint"))
    if not texts:
        return []

    matched: list[str] = []
    seen: set[str] = set()

    for cat in HEALTH_CATEGORIES:
        for canonical, aliases in cat.moderate_escalations.items():
            phrases = [canonical, *aliases]
            if _any_phrase_matches(phrases, texts) is not None:
                norm_canonical = normalize_text(canonical)
                if norm_canonical not in seen:
                    seen.add(norm_canonical)
                    matched.append(canonical)

    return matched


def match_attention(extracted: dict) -> list[str]:
    """Return deduplicated elder attention keywords matching *extracted* (forces >= YELLOW)."""
    _ensure_fresh_knowledge()
    texts = _collect_texts(extracted, ("symptoms", "primary_complaint"))
    if not texts:
        return []

    hits: list[str] = []
    for cat in HEALTH_CATEGORIES:
        for kw in cat.attention_keywords:
            if _any_phrase_matches([kw], texts) is not None:
                norm_kw = normalize_text(kw)
                if norm_kw not in hits:
                    hits.append(norm_kw)
    return hits


def list_all_categories() -> list[dict]:
    """Return summary dicts for all registered health categories."""
    _ensure_fresh_knowledge()
    return [
        {
            "id": cat.id,
            "name": cat.name,
            "common_conditions": list(cat.common_conditions),
            "danger_count": len(cat.danger_symptoms),
            "escalation_count": len(cat.moderate_escalations),
        }
        for cat in HEALTH_CATEGORIES
    ]


def get_doctor_questions_for_categories(category_ids: list[str]) -> list[str]:
    """Return deduplicated, non-diagnostic doctor questions for *category_ids*."""
    _ensure_fresh_knowledge()
    questions: list[str] = []
    seen: set[str] = set()

    for cat_id in category_ids:
        cat = _CATEGORY_BY_ID.get(cat_id)
        if cat is None:
            continue
        for q in cat.doctor_questions:
            if q not in seen:
                seen.add(q)
                questions.append(q)

    if not questions:
        return list(_GENERAL_DOCTOR_QUESTIONS)

    return questions
