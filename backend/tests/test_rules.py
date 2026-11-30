"""
Tests for the pure-Python rules engine (rules.classify).

Each test builds an extraction dict, calls classify(), and asserts
the expected RiskResult fields (level, score, reasons, not_stated).
"""

import sys
from pathlib import Path

import pytest

# Ensure the backend package is importable when running from the tests/ dir.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rules import classify


# ── Helpers ──────────────────────────────────────────────────────────────────

def _make_extracted(
    *,
    age=None,
    symptom_days=None,
    household_sick_count=None,
    symptoms=None,
    primary_complaint=None,
    medicine_mentioned="none",
    danger_symptoms=None,
) -> dict:
    """Build a well-formed extraction dict with sensible defaults."""
    return {
        "age": age,
        "symptom_days": symptom_days,
        "household_sick_count": household_sick_count,
        "symptoms": symptoms or [],
        "primary_complaint": primary_complaint,
        "medicine_mentioned": medicine_mentioned,
        "danger_symptoms": danger_symptoms or [],
    }


# ══════════════════════════════════════════════════════════════════════════════
#  CORE SCENARIOS (original demo cases, generalized)
# ══════════════════════════════════════════════════════════════════════════════

def test_green_scenario():
    """Low-risk: only the age rule fires (+1) → GREEN."""
    extracted = _make_extracted(
        age=65, symptom_days=1, household_sick_count=0,
        symptoms=["fever"], primary_complaint="fever",
        medicine_mentioned="none", danger_symptoms=[],
    )
    result = classify(extracted)
    assert result.score == 1
    assert result.level == "GREEN"
    assert result.not_stated == []


def test_yellow_scenario():
    """Moderate-risk: age + prolonged symptoms → YELLOW (score 3)."""
    extracted = _make_extracted(
        age=62, symptom_days=3, household_sick_count=0,
        symptoms=["fever", "body ache"], primary_complaint="fever",
    )
    result = classify(extracted)
    assert result.score == 3
    assert result.level == "YELLOW"


def test_red_scenario():
    """High-risk: age + prolonged + risky medicine → RED (score 5)."""
    extracted = _make_extracted(
        age=65, symptom_days=4, household_sick_count=0,
        symptoms=["fever"], primary_complaint="fever",
        medicine_mentioned="leftover_pill",
    )
    result = classify(extracted)
    assert result.score == 5
    assert result.level == "RED"


def test_null_fields_safe():
    """All nulls → score 0, GREEN, fields tracked in not_stated."""
    extracted = _make_extracted()
    result = classify(extracted)
    assert result.score == 0
    assert result.level == "GREEN"
    assert "age" in result.not_stated
    assert "symptom_days" in result.not_stated
    assert "household_sick_count" in result.not_stated
    assert "primary_complaint" in result.not_stated


# ══════════════════════════════════════════════════════════════════════════════
#  DANGER SYMPTOM CATEGORIES — each must trigger instant RED
# ══════════════════════════════════════════════════════════════════════════════

def test_danger_respiratory():
    """Breathing difficulty → instant RED."""
    result = classify(_make_extracted(
        age=30, symptom_days=1, primary_complaint="cough",
        danger_symptoms=["breathing difficulty"],
    ))
    assert result.level == "RED"
    assert "danger symptom: breathing difficulty" in result.reasons


def test_danger_stroke_signs():
    """Stroke symptoms (slurred speech + face drooping) → instant RED."""
    result = classify(_make_extracted(
        age=68, symptom_days=1, primary_complaint="headache",
        danger_symptoms=["slurred speech", "face drooping"],
    ))
    assert result.level == "RED"
    assert "danger symptom: slurred speech" in result.reasons
    assert "danger symptom: face drooping" in result.reasons


def test_danger_cardiac():
    """Chest pain spreading to arm or jaw → instant RED."""
    result = classify(_make_extracted(
        age=55, symptom_days=1, primary_complaint="chest pain",
        danger_symptoms=["chest pain spreading to arm or jaw"],
    ))
    assert result.level == "RED"
    assert "danger symptom: chest pain spreading to arm or jaw" in result.reasons


def test_danger_gi_bleeding():
    """Blood in vomit → instant RED."""
    result = classify(_make_extracted(
        age=60, symptom_days=2, primary_complaint="stomach pain",
        danger_symptoms=["blood in vomit"],
    ))
    assert result.level == "RED"


def test_danger_diabetic_emergency():
    """Very low blood sugar → instant RED."""
    result = classify(_make_extracted(
        age=70, symptom_days=1, primary_complaint="weakness",
        danger_symptoms=["very low blood sugar"],
    ))
    assert result.level == "RED"
    assert "danger symptom: very low blood sugar" in result.reasons


def test_danger_fall_head_injury():
    """Fall with head injury → instant RED."""
    result = classify(_make_extracted(
        age=75, symptom_days=1, primary_complaint="fall",
        danger_symptoms=["fall with head injury"],
    ))
    assert result.level == "RED"


def test_danger_snake_bite():
    """Snake bite → instant RED."""
    result = classify(_make_extracted(
        age=50, symptom_days=1, primary_complaint="bite",
        danger_symptoms=["snake bite"],
    ))
    assert result.level == "RED"


def test_danger_anaphylaxis():
    """Swelling of face/throat after food → instant RED."""
    result = classify(_make_extracted(
        age=45, symptom_days=1, primary_complaint="allergic reaction",
        danger_symptoms=["swelling of face or throat", "difficulty breathing after food or medicine"],
    ))
    assert result.level == "RED"
    assert "danger symptom: swelling of face or throat" in result.reasons


def test_danger_urological():
    """Blood in urine → instant RED."""
    result = classify(_make_extracted(
        age=65, symptom_days=3, primary_complaint="urination problem",
        danger_symptoms=["blood in urine"],
    ))
    assert result.level == "RED"


def test_danger_fever_with_stiff_neck():
    """Fever with stiff neck (meningitis sign) → instant RED."""
    result = classify(_make_extracted(
        age=40, symptom_days=2, primary_complaint="fever",
        danger_symptoms=["fever with stiff neck"],
    ))
    assert result.level == "RED"


def test_danger_multiple_symptoms():
    """Multiple danger symptoms → still RED, all listed in reasons."""
    result = classify(_make_extracted(
        age=55, symptom_days=2, primary_complaint="vomiting",
        danger_symptoms=["repeated vomiting", "severe chest pain", "confusion"],
    ))
    assert result.level == "RED"
    assert "danger symptom: repeated vomiting" in result.reasons
    assert "danger symptom: severe chest pain" in result.reasons
    assert "danger symptom: confusion" in result.reasons


# ══════════════════════════════════════════════════════════════════════════════
#  NON-FEVER HEALTH ISSUES — scoring (not danger) path
# ══════════════════════════════════════════════════════════════════════════════

def test_stomach_issue_red():
    """Stomach pain 4 days + elderly + injection → RED (score 5)."""
    result = classify(_make_extracted(
        age=70, symptom_days=4, household_sick_count=0,
        symptoms=["stomach pain", "nausea"], primary_complaint="stomach pain",
        medicine_mentioned="injection",
    ))
    assert result.score == 5
    assert result.level == "RED"


def test_cough_green():
    """Young person, 1-day cough → GREEN (score 0)."""
    result = classify(_make_extracted(
        age=35, symptom_days=1, household_sick_count=0,
        symptoms=["cough", "sore throat"], primary_complaint="cough",
    ))
    assert result.score == 0
    assert result.level == "GREEN"


def test_household_spread_yellow():
    """Elderly + household members sick → YELLOW (score 3)."""
    result = classify(_make_extracted(
        age=68, symptom_days=1, household_sick_count=3,
        symptoms=["cold", "runny nose"], primary_complaint="cold",
    ))
    assert result.score == 3
    assert result.level == "YELLOW"


def test_headache_prolonged_yellow():
    """Elderly + headache for 3 days → YELLOW (score 3)."""
    result = classify(_make_extracted(
        age=63, symptom_days=3,
        symptoms=["headache", "tiredness"], primary_complaint="headache",
    ))
    assert result.score == 3
    assert result.level == "YELLOW"


def test_joint_pain_with_leftover_pill():
    """Joint pain + elderly + leftover pill → YELLOW-to-RED boundary."""
    result = classify(_make_extracted(
        age=65, symptom_days=2, household_sick_count=0,
        symptoms=["knee pain", "swelling"], primary_complaint="joint pain",
        medicine_mentioned="leftover_pill",
    ))
    # age +1, medicine +2 = score 3 → YELLOW
    assert result.score == 3
    assert result.level == "YELLOW"


def test_skin_rash_green():
    """Young, 1-day rash, no danger → GREEN."""
    result = classify(_make_extracted(
        age=28, symptom_days=1,
        symptoms=["rash", "itching"], primary_complaint="skin rash",
    ))
    assert result.score == 0
    assert result.level == "GREEN"


def test_injection_for_back_pain():
    """Elderly + back pain + injection mention → YELLOW (score 3)."""
    result = classify(_make_extracted(
        age=72, symptom_days=1,
        symptoms=["back pain"], primary_complaint="back pain",
        medicine_mentioned="injection",
    ))
    # age +1, medicine +2 = score 3 → YELLOW
    assert result.score == 3
    assert result.level == "YELLOW"


def test_case_insensitive_danger():
    """Danger symptom matching is case-insensitive."""
    result = classify(_make_extracted(
        age=30, symptom_days=1, primary_complaint="fall",
        danger_symptoms=["FALL WITH HEAD INJURY"],
    ))
    assert result.level == "RED"


# ══════════════════════════════════════════════════════════════════════════════
#  CATEGORY CLASSIFICATION
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize(
    ("symptoms", "primary_complaint", "expected_category"),
    [
        (["fever", "chills"], "fever", "fever_vector"),
        (["cough", "phlegm"], "cough", "respiratory"),
        (["stomach pain", "acidity"], "stomach pain", "gastrointestinal"),
        (["palpitations", "chest heaviness"], "chest pain", "cardiac"),
        (["dizziness", "tingling"], "headache", "neurological"),
        (["blood sugar", "excessive thirst"], "diabetes", "metabolic_endocrine"),
        (["burning urination", "cloudy urine"], "urination", "urinary_renal"),
        (["knee pain", "back pain"], "joint pain", "musculoskeletal_trauma"),
        (["rash", "hives"], "skin rash", "skin_allergic"),
        (["ear pain", "toothache"], "earache", "ent_eye_oral"),
        (["scorpion", "sting"], "bite", "bites_toxic"),
    ],
)
def test_categories_populated_accurately(symptoms, primary_complaint, expected_category):
    """All 11 health categories are detected accurately from symptoms/complaint."""
    result = classify(_make_extracted(
        age=40,
        symptom_days=1,
        symptoms=symptoms,
        primary_complaint=primary_complaint,
    ))
    assert expected_category in result.categories


def test_categories_general_fallback():
    """Empty or unrecognized symptoms fall back to ['general']."""
    empty_result = classify(_make_extracted())
    assert empty_result.categories == ["general"]

    unknown_result = classify(_make_extracted(
        age=35,
        symptom_days=1,
        symptoms=["tiredness", "mild discomfort"],
        primary_complaint="feeling unwell",
    ))
    assert unknown_result.categories == ["general"]


def test_multiple_categories_detected():
    """Combined complaints populate all matching categories without duplicates."""
    result = classify(_make_extracted(
        age=62,
        symptom_days=2,
        symptoms=["fever", "cough", "stomach pain"],
        primary_complaint="fever",
    ))
    assert "fever_vector" in result.categories
    assert "respiratory" in result.categories
    assert "gastrointestinal" in result.categories
    assert len(result.categories) == len(set(result.categories))


# ══════════════════════════════════════════════════════════════════════════════
#  ALIAS / PHRASE DANGER MATCHING IN SYMPTOMS & PRIMARY COMPLAINT
# ══════════════════════════════════════════════════════════════════════════════

def test_danger_alias_in_symptoms_triggers_red():
    """Danger aliases in `symptoms` (even with empty `danger_symptoms`) trigger RED."""
    result = classify(_make_extracted(
        age=32,
        symptom_days=1,
        symptoms=["shortness of breath"],
        primary_complaint="cough",
        danger_symptoms=[],
    ))
    assert result.level == "RED"
    assert "danger symptom: breathing difficulty" in result.reasons
    assert "respiratory" in result.categories


def test_danger_alias_in_primary_complaint_triggers_red():
    """Danger aliases in `primary_complaint` trigger instant RED."""
    result = classify(_make_extracted(
        age=28,
        symptom_days=1,
        symptoms=["pain at ankle"],
        primary_complaint="snakebite",
        danger_symptoms=[],
    ))
    assert result.level == "RED"
    assert "danger symptom: snake bite" in result.reasons
    assert "bites_toxic" in result.categories


def test_danger_aliases_across_domains():
    """Additional phrase aliases in symptoms/primary_complaint resolve to canonical dangers."""
    gi_result = classify(_make_extracted(
        age=40, symptom_days=1, symptoms=["vomiting blood"], primary_complaint="stomach pain",
    ))
    assert gi_result.level == "RED"
    assert "danger symptom: blood in vomit" in gi_result.reasons

    neuro_result = classify(_make_extracted(
        age=65, symptom_days=1, symptoms=[], primary_complaint="trouble speaking",
    ))
    assert neuro_result.level == "RED"
    assert "danger symptom: slurred speech" in neuro_result.reasons

    sugar_result = classify(_make_extracted(
        age=55, symptom_days=1, symptoms=["sugar dropped low"], primary_complaint="weakness",
    ))
    assert sugar_result.level == "RED"
    assert "danger symptom: very low blood sugar" in sugar_result.reasons

    extra_result = classify(_make_extracted(
        age=30, symptom_days=1, symptoms=["bleeding"], primary_complaint="wound",
    ))
    assert extra_result.level == "RED"
    assert "danger symptom: bleeding" in extra_result.reasons


# ══════════════════════════════════════════════════════════════════════════════
#  MODERATE CLINICAL ESCALATIONS
# ══════════════════════════════════════════════════════════════════════════════

def test_moderate_escalation_jaundice():
    """Yellow eyes adds escalation points (+2) and clinical warning reason."""
    result = classify(_make_extracted(
        age=35,
        symptom_days=1,
        symptoms=["yellow eyes"],
        primary_complaint="stomach pain",
    ))
    assert result.score == 2
    assert result.level == "YELLOW"
    assert "clinical warning: yellow eyes or skin (jaundice)" in result.reasons
    assert "gastrointestinal" in result.categories


def test_moderate_escalation_burning_urination_with_fever():
    """Burning urination with fever adds escalation points (+2) and clinical warning."""
    result = classify(_make_extracted(
        age=40,
        symptom_days=1,
        symptoms=["burning urination with fever"],
        primary_complaint="burning urination",
    ))
    assert result.score == 2
    assert result.level == "YELLOW"
    assert "clinical warning: burning urination with fever or back pain" in result.reasons
    assert "urinary_renal" in result.categories


def test_moderate_escalation_deduplicated_and_stacks_to_red():
    """Duplicate aliases for one escalation count once; stacking with age/days reaches RED."""
    result = classify(_make_extracted(
        age=64,
        symptom_days=3,
        symptoms=["yellow eyes", "jaundice"],
        primary_complaint="stomach pain",
    ))
    # age (+1) + symptom_days (+2) + jaundice escalation (+2) = 5 → RED
    assert result.score == 5
    assert result.level == "RED"
    assert result.reasons.count("clinical warning: yellow eyes or skin (jaundice)") == 1


# ══════════════════════════════════════════════════════════════════════════════
#  FALSE-POSITIVE SUBSTRING PROTECTION
# ══════════════════════════════════════════════════════════════════════════════

def test_no_false_positive_substring_matches():
    """Unrelated words containing keyword/danger substrings must not trigger matches."""
    result = classify(_make_extracted(
        age=30,
        symptom_days=1,
        symptoms=[
            "waterfall",
            "gasoline",
            "scold",
            "sugarcane",
            "haircut",
            "crash",
            "outfits",
            "benefits",
        ],
        primary_complaint="mild discomfort",
    ))
    assert result.level == "GREEN"
    assert result.score == 0
    assert result.reasons == []
    assert result.categories == ["general"]
