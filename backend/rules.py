"""
Pure-Python rules engine for voice health check-in risk classification.

No network calls, no LLM calls – only stdlib + config + health_issues.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from config import RULES_CONFIG
from health_issues import (
    match_attention,
    match_categories,
    match_danger_symptoms,
    match_escalations,
    normalize_text,
)


# ─── Result type ────────────────────────────────────────────────────────────────

@dataclass
class RiskResult:
    """Outcome of the rule-based risk classifier."""
    level: str                          # "GREEN" | "YELLOW" | "RED"
    score: int
    reasons: list[str]    = field(default_factory=list)
    not_stated: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    emergency: bool       = False


# ─── Classifier ─────────────────────────────────────────────────────────────────

# Thresholds are illustrative. Verify against WHO / Indian health guidance and cite the source in the UI.
RULES_THRESHOLD_NOTICE = (
    "Thresholds are illustrative. Verify against WHO / Indian health guidance and cite the source in the UI."
)


def _reason_priority(reason: str) -> int:
    """Order reasons by clinical urgency so top-3 slicing never drops danger signs."""
    lower = reason.lower()
    if lower.startswith("danger symptom:"):
        return 0
    if lower.startswith("mentioned "):
        return 1
    if lower.startswith("clinical warning:"):
        return 2
    if lower.startswith("needs a doctor check"):
        return 3
    if lower.startswith("unwell for "):
        return 4
    if "sick at home" in lower:
        return 5
    if lower.startswith("age "):
        return 6
    return 7

def classify(extracted: dict) -> RiskResult:
    """Score an extraction dict and return a :class:`RiskResult`.

    Parameters
    ----------
    extracted:
        Dict with keys: age, symptom_days, household_sick_count,
        symptoms, primary_complaint, medicine_mentioned, danger_symptoms.
    """
    extracted = extracted or {}
    score: int = 0
    reasons: list[str] = []
    not_stated: list[str] = []
    has_danger: bool = False

    # ── Helpers -----------------------------------------------------------------
    def _val(key: str):
        """Return the value for *key*, tracking None as not-stated."""
        v = extracted.get(key)
        if v is None:
            not_stated.append(key)
        return v

    def _nonneg_int(val) -> int | None:
        """Convert valid non-negative numeric values safely (ignoring booleans)."""
        if val is None or isinstance(val, bool):
            return None
        try:
            num = int(val)
        except (TypeError, ValueError):
            return None
        return num if num >= 0 else None

    # ── Symptom days (how long they have been unwell) --------------------------
    symptom_days = _nonneg_int(_val("symptom_days"))
    if symptom_days is not None:
        threshold = RULES_CONFIG["symptom_days_threshold"]
        if symptom_days >= threshold:
            score += RULES_CONFIG["symptom_days_points"]
            reasons.append(f"unwell for {symptom_days} days (≥{threshold})")

    # ── Household sick count ----------------------------------------------------
    household_sick_count = _nonneg_int(_val("household_sick_count"))
    if household_sick_count is not None:
        threshold = RULES_CONFIG["household_sick_threshold"]
        if household_sick_count >= threshold:
            score += RULES_CONFIG["household_sick_points"]
            reasons.append(
                f"{household_sick_count} others sick at home (≥{threshold})"
            )

    # ── Age ---------------------------------------------------------------------
    age = _nonneg_int(_val("age"))
    if age is not None:
        high_threshold = RULES_CONFIG.get("age_high_threshold", 75)
        threshold = RULES_CONFIG["age_threshold"]
        if age >= high_threshold:
            score += RULES_CONFIG.get("age_high_points", 2)
            reasons.append(f"age {age} (≥{high_threshold})")
        elif age >= threshold:
            score += RULES_CONFIG["age_points"]
            reasons.append(f"age {age} (≥{threshold})")

    # ── Risky medicine ----------------------------------------------------------
    medicine_mentioned = _val("medicine_mentioned")
    if medicine_mentioned is not None:
        risky_list = [m.lower() for m in RULES_CONFIG["risky_medicine"]]
        if str(medicine_mentioned).lower() in risky_list:
            score += RULES_CONFIG["medicine_points"]
            reasons.append(f"mentioned {medicine_mentioned}")

    # ── Danger symptoms ---------------------------------------------------------
    _val("danger_symptoms")
    matched_dangers = match_danger_symptoms(
        extracted,
        extra_danger_list=RULES_CONFIG.get("danger_symptoms"),
    )
    for danger in matched_dangers:
        has_danger = True
        reasons.append(f"danger symptom: {danger}")

    # ── Symptoms & primary complaint (tracked for not_stated + clinical match) -
    _val("symptoms")
    _val("primary_complaint")

    # ── Numeric body temperature (≥103°F → danger symptom) ─────────────────────
    temp_f = extracted.get("temperature_f")
    if temp_f is not None and not isinstance(temp_f, bool):
        try:
            temp_val = float(temp_f)
        except (TypeError, ValueError):
            temp_val = None
        if temp_val is not None and temp_val >= 103.0:
            has_danger = True
            matched_dangers = [*matched_dangers, "high fever above 103"]
            reasons.append(f"danger symptom: high fever ({temp_val:g}°F ≥103°F)")

    # ── Moderate clinical escalations -------------------------------------------
    matched_escalations = match_escalations(extracted)
    escalation_points = RULES_CONFIG.get("escalation_points", 2)
    for esc in matched_escalations:
        score += escalation_points
        reasons.append(f"clinical warning: {esc}")

    # ── Attention floor & category classification --------------------------------
    matched_attention = match_attention(extracted)
    categories = match_categories(extracted)

    # ── Level assignment --------------------------------------------------------
    green_max: int = RULES_CONFIG["green_max"]
    yellow_max: int = RULES_CONFIG["yellow_max"]

    if has_danger or score > yellow_max:
        level = "RED"
    elif score > green_max:
        level = "YELLOW"
    else:
        level = "GREEN"

    if level == "GREEN" and matched_attention:
        level = "YELLOW"
        reasons.append(
            f"needs a doctor check for an elder: {', '.join(matched_attention)}"
        )

    em_set = {normalize_text(e) for e in RULES_CONFIG.get("emergency_dangers", [])}
    emergency = any(normalize_text(d) in em_set for d in matched_dangers)

    # Sort reasons by clinical severity so danger signs always appear first
    reasons.sort(key=_reason_priority)

    return RiskResult(
        level=level,
        score=score,
        reasons=reasons,
        not_stated=not_stated,
        categories=categories,
        emergency=emergency,
    )
