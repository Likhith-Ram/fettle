"""
Deterministic, safety-first OTC & medicine guidance across all 11 health domains.

Safety rules:
  - Never diagnoses or prescribes antibiotics, antivirals, steroids, or fixed mg doses.
  - Pure-Python rules + JSON taxonomy (`knowledge/medicine_guidance.json`), never LLM-generated drugs.
  - Automatically blocks OTC tablet suggestions on RED/emergency tiers, high fever (>=103°F),
    leftover pills/injections, pregnancy/drug allergies, or blocked symptoms within a domain.
  - Filters hepatotoxic options (e.g. paracetamol) if liver disease or jaundice is present,
    and reinforces NSAID/decongestant cautions for elders, kidney/ulcer/BP/diabetes history.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from config import normalize_language
from health_issues import normalize_text

logger = logging.getLogger(__name__)

_GUIDANCE_PATH = Path(__file__).parent / "knowledge" / "medicine_guidance.json"


def _load_guidance() -> dict:
    with open(_GUIDANCE_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    domains = data.get("domains", {})
    if not isinstance(domains, dict):
        raise TypeError("medicine_guidance.json 'domains' must be an object")
    return domains


_DOMAINS: dict = _load_guidance()
_LOADED_MTIME: int = _GUIDANCE_PATH.stat().st_mtime_ns if _GUIDANCE_PATH.exists() else 0


def _ensure_fresh() -> None:
    global _DOMAINS, _LOADED_MTIME  # noqa: PLW0603
    mtime = _GUIDANCE_PATH.stat().st_mtime_ns if _GUIDANCE_PATH.exists() else 0
    if mtime == _LOADED_MTIME:
        return
    try:
        _DOMAINS = _load_guidance()
    except Exception:
        logger.exception("Failed to reload medicine_guidance.json — keeping previous data")
    finally:
        _LOADED_MTIME = mtime


_CONDITION_CAUTIONS: dict[str, dict[str, str]] = {
    "liver": {
        "en": "With liver history or yellowing eyes, let a doctor confirm every tablet before use (skip paracetamol self-use).",
        "hi": "लिवर की समस्या या पीलिया होने पर कोई भी गोली लेने से पहले डॉक्टर से जरूर पूछें (पेरासिटामोल खुद न लें)।",
        "te": "లివర్ సమస్య లేదా పచ్చకామెర్లు ఉన్నప్పుడు ఏ మాత్ర అయినా డాక్టర్ సలహా తర్వాతే తీసుకోండి (పారాసెటమాల్ స్వయంగా వాడకండి).",
    },
    "kidney": {
        "en": "With kidney history, avoid painkiller tablets (NSAIDs) and verify any medicine with a doctor or pharmacist.",
        "hi": "किडनी की समस्या में दर्द निवारक गोलियों से बचें और हर दवा डॉक्टर या फार्मासिस्ट से पूछकर ही लें।",
        "te": "కిడ్నీ సమస్య ఉన్నప్పుడు నొప్పి మాత్రలకు దూరంగా ఉండి, ఏ మందైనా డాక్టర్ లేదా ఫార్మసిస్ట్‌ని అడిగి తీసుకోండి.",
    },
    "ulcer": {
        "en": "With stomach ulcer history, avoid oral NSAID painkillers unless prescribed alongside stomach protection.",
        "hi": "पेट के अल्सर में बिना डॉक्टर की सलाह के दर्द निवारक गोलियां न लें।",
        "te": "కడుపులో అల్సర్ ఉంటే డాక్టర్ సలహా లేకుండా నొప్పి మాత్రలు వేసుకోకండి.",
    },
    "blood_thinner": {
        "en": "On blood thinners, check with your doctor before adding any pain relief pill due to bleeding risk.",
        "hi": "खून पतला करने की दवा चलने पर दर्द की कोई भी गोली लेने से पहले डॉक्टर से जरूर पूछें।",
        "te": "రక్తం పల్చబడే మందులు వాడుతున్నప్పుడు ఏ నొప్పి మాత్ర వేసుకునే ముందైనా డాక్టర్‌ని తప్పనిసరిగా అడగండి.",
    },
    "diabetes": {
        "en": "Check for sugar-free syrups/lozenges and keep checking blood sugar regularly.",
        "hi": "शुगर-फ्री सिरप या लॉज़ेंज ही पूछें और शुगर की जांच नियमित करते रहें।",
        "te": "షుగర్-ఫ్రీ సిరప్ లేదా లోజెంజ్ గురించి అడగండి మరియు షుగర్ స్థాయిని గమనిస్తూ ఉండండి.",
    },
    "high bp": {
        "en": "With high BP, avoid decongestant cold tablets that can raise blood pressure.",
        "hi": "हाई बीपी में सर्दी-जुकाम की डीकन्जेस्टेंट गोलियों से बचें, ये बीपी बढ़ा सकती हैं।",
        "te": "హై బీపీ ఉన్నప్పుడు బీపీ పెంచే జలుబు డీకంజెస్టెంట్ మాత్రలకు దూరంగా ఉండండి.",
    },
    "elder_75": {
        "en": "At age 75+, confirm every OTC option and dose with a doctor or pharmacist alongside regular daily pills.",
        "hi": "75+ उम्र में नियमित दवाओं के साथ टकराव से बचने के लिए हर आम दवा डॉक्टर या फार्मासिस्ट से पूछकर लें।",
        "te": "75 ఏళ్లు పైబడినప్పుడు రోజూ వాడే మందులతో సరిపోతుందో లేదో డాక్టర్ లేదా ఫार्माసిస్ట్‌ని అడిగి నిర్ధారించుకోండి.",
    },
    "pregnancy": {
        "en": "During pregnancy, check every tablet directly with your doctor or obstetrician before taking it.",
        "hi": "गर्भावस्था में कोई भी गोली लेने से पहले सीधे अपने डॉक्टर से सलाह लें।",
        "te": "గర్భధారణ సమయంలో ఏ మాత్ర తీసుకునే ముందైనా నేరుగా డాక్టర్ సలహా తీసుకోండి.",
    },
    "allergy": {
        "en": "Because of medicine allergy history, verify every ingredient with a doctor or pharmacist before use.",
        "hi": "दवा से एलर्जी के कारण कोई भी दवा लेने से पहले डॉक्टर या फार्मासिस्ट से सामग्री जरूर जांचें।",
        "te": "మందుల అలర్జీ చరిత్ర ఉన్నందున ఏదైనా తీసుకునే ముందు డాక్టర్ లేదా ఫार्మసిస్ట్‌తో నిర్ధారించుకోండి.",
    },
}

_PHARMACIST_CHECK: dict[str, str] = {
    "en": "Before taking any OTC option, confirm your age, allergies, and regular BP/diabetes/kidney/liver medicines with a pharmacist or doctor.",
    "hi": "कोई भी आम दवा लेने से पहले अपनी उम्र, एलर्जी और रोज़ की बीपी/शुगर/किडनी/लिवर की दवाओं के बारे में फार्मासिस्ट या डॉक्टर को बताएं।",
    "te": "ఏ సాధారణ మందైనా తీసుకునే ముందు మీ వయసు, అలర్జీలు మరియు రోజూ వాడే బీపీ/షుగర్/కిడ్నీ/లివర్ మందుల గురించి ఫార్మసిస్ట్ లేదా డాక్టర్‌కు చెప్పండి.",
}

_BLOCKED_AVOID: dict[str, str] = {
    "en": "Let us check with a doctor before taking any tablet, painkiller, antibiotic, or leftover pill on your own.",
    "hi": "डॉक्टर की जांच से पहले अपने आप कोई भी गोली, दर्द निवारक, एंटीबायोटिक या पुरानी दवा न लें।",
    "te": "డాక్టర్ పరీక్షించే ముందు స్వయంగా ఏ మాత్ర, నొప్పి మందు, యాంటీబయోటిక్ లేదా పాత మందు తీసుకోకండి.",
}

_SPOKEN_BLOCKED: dict[str, str] = {
    "en": "Please check with a doctor before taking any tablet on your own.",
    "hi": "कृपया कोई भी गोली अपने आप लेने से पहले डॉक्टर से सलाह लें।",
    "te": "దయచేసి సొంతంగా ఏ మాత్ర వేసుకునే ముందైనా డాక్టర్‌ని అడగండి.",
}

_SPOKEN_CHECK_PHARMACIST_SUFFIX: dict[str, str] = {
    "en": "Please confirm with a pharmacist or doctor before taking it alongside regular medicines.",
    "hi": "नियमित दवाओं के साथ इसे लेने से पहले कृपया फार्मासिस्ट या डॉक्टर से जांच कर लें।",
    "te": "రోజూ వాడే మందులతో పాటు తీసుకునే ముందు దయచేసి ఫార్మసిస్ట్ లేదా డాక్టర్‌తో నిర్ధారించుకోండి.",
}

_PARACETAMOL_TERMS = ("paracetamol", "पेरासिटामोल", "పారాసెటమాల్")


def _parse_age(val) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = int(val)
        return num if num >= 0 else None
    except (TypeError, ValueError):
        return None


def _parse_temp(val) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def get_medicine_guidance(
    level: str,
    emergency: bool,
    categories: list[str],
    extracted: dict | None,
    language: str = "en",
) -> dict:
    """Return deterministic, localized OTC guidance & cautions for *categories* and *extracted*."""
    _ensure_fresh()
    lang = normalize_language(language)
    ext = extracted or {}

    med_requested = bool(ext.get("medicine_requested", False))
    med_mentioned = str(ext.get("medicine_mentioned") or "none").lower()
    raw_conditions = [normalize_text(c) for c in (ext.get("known_conditions") or []) if c]
    raw_symptoms = " ".join(
        normalize_text(str(x))
        for x in ([ext.get("primary_complaint")] + list(ext.get("symptoms") or []) + list(ext.get("danger_symptoms") or []))
        if x
    )
    age = _parse_age(ext.get("age"))
    temp_f = _parse_temp(ext.get("temperature_f"))

    has_liver = any(k in c for c in raw_conditions for k in ("liver", "jaundice")) or (
        "yellow eyes" in raw_symptoms or "jaundice" in raw_symptoms
    )
    has_pregnancy = any("pregnan" in c for c in raw_conditions)
    has_allergy = any("allerg" in c for c in raw_conditions)

    hard_block = (
        str(level).upper() == "RED"
        or bool(emergency)
        or (temp_f is not None and temp_f >= 103.0)
        or med_mentioned in ("leftover_pill", "injection")
        or has_pregnancy
        or has_allergy
    )

    cats = categories if categories else ["general"]
    safe_options: list[str] = []
    avoid: list[str] = []
    otc_allowed = not hard_block

    for cat_id in cats:
        rule = _DOMAINS.get(cat_id) or _DOMAINS.get("general", {})
        if not rule.get("allow_otc", False):
            otc_allowed = False
        for blocker in rule.get("block_if_symptoms", []):
            if normalize_text(blocker) in raw_symptoms:
                otc_allowed = False
                break

        for item in rule.get("avoid", {}).get(lang, []):
            if item not in avoid:
                avoid.append(item)

        if otc_allowed:
            for opt in rule.get("safe_options", {}).get(lang, []):
                if has_liver and any(p in opt.lower() for p in _PARACETAMOL_TERMS):
                    continue
                if opt not in safe_options:
                    safe_options.append(opt)

    if not otc_allowed:
        safe_options = []
        blocked_msg = _BLOCKED_AVOID.get(lang, _BLOCKED_AVOID["en"])
        if blocked_msg not in avoid:
            avoid.insert(0, blocked_msg)

    # Add tailored condition & age 75+ cautions
    if has_liver:
        avoid.append(_CONDITION_CAUTIONS["liver"][lang])
    if any("kidney" in c for c in raw_conditions):
        avoid.append(_CONDITION_CAUTIONS["kidney"][lang])
    if any("ulcer" in c for c in raw_conditions):
        avoid.append(_CONDITION_CAUTIONS["ulcer"][lang])
    if any("blood_thinner" in c or "thinner" in c for c in raw_conditions):
        avoid.append(_CONDITION_CAUTIONS["blood_thinner"][lang])
    if any("diab" in c or "sugar" in c for c in raw_conditions):
        avoid.append(_CONDITION_CAUTIONS["diabetes"][lang])
    if any("bp" in c or "pressure" in c for c in raw_conditions):
        avoid.append(_CONDITION_CAUTIONS["high bp"][lang])
    if has_pregnancy:
        avoid.append(_CONDITION_CAUTIONS["pregnancy"][lang])
    if has_allergy:
        avoid.append(_CONDITION_CAUTIONS["allergy"][lang])
    if age is not None and age >= 75:
        avoid.append(_CONDITION_CAUTIONS["elder_75"][lang])

    # Deduplicate keeping priority order
    dedup_avoid = list(dict.fromkeys(avoid))[:3]
    dedup_safe = list(dict.fromkeys(safe_options))[:2]

    if otc_allowed and dedup_safe:
        spoken_note = f"{dedup_safe[0]} {_SPOKEN_CHECK_PHARMACIST_SUFFIX[lang]}"
    else:
        spoken_note = _SPOKEN_BLOCKED[lang]

    return {
        "medicine_requested": med_requested,
        "otc_allowed": otc_allowed and bool(dedup_safe),
        "safe_options": dedup_safe,
        "avoid": dedup_avoid,
        "pharmacist_check": _PHARMACIST_CHECK[lang],
        "spoken_note": spoken_note,
    }
