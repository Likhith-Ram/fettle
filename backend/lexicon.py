"""
Shared multilingual symptom, danger, number, and crisis lexicons.

Used by both ``extract.py`` (offline mock / fallback parsing) and ``main.py``
(post-LLM deterministic safety net on the raw STT transcript so LLM omissions
never hide explicit chest pain, breathlessness, or self-harm phrases).
"""
from __future__ import annotations

import re

SPOKEN_NUMBERS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    # Hindi spoken numbers
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
    "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "साठ": 60, "पैंसठ": 65, "सत्तर": 70,
    # Telugu spoken numbers
    "ఒక": 1, "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5,
    "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10,
}

# Multilingual phrase -> canonical lowercase English symptom
MULTILINGUAL_SYMPTOM_MAP: list[tuple[str, str]] = [
    # English symptoms
    ("fever", "fever"),
    ("cough", "cough"),
    ("cold", "cold"),
    ("headache", "headache"),
    ("body ache", "body ache"),
    ("vomiting", "vomiting"),
    ("diarrhea", "diarrhea"),
    ("loose motion", "loose motion"),
    ("stomach pain", "stomach pain"),
    ("chest pain", "chest pain"),
    ("chest is paining", "chest pain"),
    ("chest tightness", "chest tightness"),
    ("breathlessness", "breathlessness"),
    ("feeling breathless", "breathlessness"),
    ("shortness of breath", "shortness of breath"),
    ("trouble breathing", "trouble breathing"),
    ("dizziness", "dizziness"),
    ("giddiness", "giddiness"),
    ("weakness", "weakness"),
    ("sore throat", "sore throat"),
    ("phlegm", "phlegm"),
    ("burning urination", "burning urination"),
    ("joint pain", "joint pain"),
    ("rash", "rash"),
    ("bleeding", "bleeding"),
    ("swelling", "swelling"),
    ("nausea", "nausea"),
    ("yellow eyes", "yellow eyes"),
    ("fall", "fall"),
    ("fell", "fell"),
    ("stiff neck", "stiff neck"),
    ("can't bend my neck", "cannot bend neck"),
    ("cannot bend my neck", "cannot bend neck"),
    ("heat stroke", "heat stroke"),
    ("sunstroke", "sunstroke"),
    # Hindi symptoms
    ("बुखार", "fever"),
    ("खांसी", "cough"),
    ("खाँसी", "cough"),
    ("सर्दी", "cold"),
    ("जुकाम", "cold"),
    ("सिरदर्द", "headache"),
    ("सिर दर्द", "headache"),
    ("बदन दर्द", "body ache"),
    ("उल्टी", "vomiting"),
    ("दस्त", "diarrhea"),
    ("पेट दर्द", "stomach pain"),
    ("सीने में दर्द", "chest pain"),
    ("छाती में दर्द", "chest pain"),
    ("सांस लेने में तकलीफ", "breathing difficulty"),
    ("सांस फूलना", "breathlessness"),
    ("चक्कर", "dizziness"),
    ("कमजोरी", "weakness"),
    ("गले में दर्द", "sore throat"),
    ("पीलिया", "yellow eyes"),
    ("पेशाब में जलन", "burning urination"),
    ("खून", "bleeding"),
    ("गिर गया", "fall"),
    ("गिर गई", "fall"),
    # Telugu symptoms
    ("జ్వరం", "fever"),
    ("దగ్గు", "cough"),
    ("జలుబు", "cold"),
    ("తలనొప్పి", "headache"),
    ("ఒళ్ళు నొప్పులు", "body ache"),
    ("వాంతులు", "vomiting"),
    ("విరేచనాలు", "diarrhea"),
    ("కడుపు నొప్పి", "stomach pain"),
    ("ఛాతీ నొప్పి", "chest pain"),
    ("రొమ్ము నొప్పి", "chest pain"),
    ("శ్వాస తీసుకోవడం కష్టం", "breathing difficulty"),
    ("ఊపిరి ఆడటం లేదు", "breathing difficulty"),
    ("ఊపిరి అందడం లేదు", "breathlessness"),
    ("దమ్ము", "breathlessness"),
    ("తలతిరగడం", "dizziness"),
    ("నీరసం", "weakness"),
    ("గొంతు నొప్పి", "sore throat"),
    ("మూత్రంలో మంట", "burning urination"),
    ("రక్తం", "bleeding"),
    ("పడిపోయాను", "fall"),
]

MULTILINGUAL_DANGER_MAP: list[tuple[str, str]] = [
    ("bleeding", "bleeding"),
    ("severe chest pain", "severe chest pain"),
    ("chest pain", "chest pain"),
    ("chest is paining", "chest pain"),
    ("unconscious", "unconscious"),
    ("seizure", "seizure"),
    ("chest tightness", "chest tightness"),
    ("breathlessness", "breathlessness"),
    ("feeling breathless", "breathlessness"),
    ("trouble breathing", "trouble breathing"),
    ("breathing difficulty", "breathing difficulty"),
    ("cannot breathe", "breathing difficulty"),
    ("slurred speech", "slurred speech"),
    ("face drooping", "face drooping"),
    ("confusion", "confusion"),
    ("snake bite", "snake bite"),
    ("dog bite", "dog bite"),
    ("very high fever", "very high fever"),
    ("blood in vomit", "blood in vomit"),
    ("blood in stool", "blood in stool"),
    ("repeated vomiting", "repeated vomiting"),
    ("heat stroke", "heat stroke"),
    ("sunstroke", "sunstroke"),
    # Hindi danger terms
    ("बेहोश", "unconscious"),
    ("दौरे", "seizure"),
    ("सीने में दर्द", "chest pain"),
    ("छाती में दर्द", "chest pain"),
    ("सांस लेने में तकलीफ", "breathing difficulty"),
    ("सांस लेने में कठिनाई", "breathing difficulty"),
    ("सांस फूलना", "breathlessness"),
    ("बहुत तेज बुखार", "very high fever"),
    ("सीने में जकड़न", "chest tightness"),
    ("सांप ने काटा", "snake bite"),
    # Telugu danger terms
    ("స్పృహ తప్పింది", "unconscious"),
    ("ఫిట్స్", "seizure"),
    ("ఛాతీ నొప్పి", "chest pain"),
    ("రొమ్ము నొప్పి", "chest pain"),
    ("శ్వాస తీసుకోవడం కష్టం", "breathing difficulty"),
    ("ఊపిరి ఆడటం లేదు", "breathing difficulty"),
    ("ఊపిరి అందడం లేదు", "breathlessness"),
    ("దమ్ము", "breathlessness"),
    ("పాము కరిచింది", "snake bite"),
    ("కుక్క కరిచింది", "dog bite"),
]

CRISIS_PHRASES: tuple[str, ...] = (
    "want to die",
    "do not want to live",
    "don't want to live",
    "no reason to live",
    "kill myself",
    "end my life",
    "ending my life",
    "better off dead",
    "commit suicide",
    "suicide",
    # Hindi
    "मरना चाहता",
    "मरना चाहती",
    "जीना नहीं चाहता",
    "जीना नहीं चाहती",
    "खुद को नुकसान",
    # Telugu
    "చనిపోవాలని ఉంది",
    "బతకాలని లేదు",
    "నాకు బతకడం ఇష్టం లేదు",
)


def is_negated(text: str, phrase: str) -> bool:
    """Return True if *phrase* appears in a negated clause in *text*."""
    norm = text.lower().replace("\u2019", "'").replace("\u2018", "'")
    escaped = re.escape(phrase.lower())
    en_neg = re.search(
        rf"(?:no|not|neither|nor|without|never|don't have|do not have|denied|denies)\s+(?:\w+\s+){{0,2}}{escaped}",
        norm,
    )
    hi_neg = re.search(rf"{escaped}(?:\s+\S+){{0,2}}\s*(?:नहीं|ना|न)(?=\s|$|[.,!?।\u0964])", norm)
    te_neg = re.search(rf"{escaped}(?:\s+\S+){{0,2}}\s*(?:లేదు|కాదు)(?=\s|$|[.,!?।\u0964])", norm)
    return bool(en_neg or hi_neg or te_neg)


def _phrase_in_text(phrase: str, norm_text: str) -> bool:
    escaped = re.escape(phrase.lower())
    if phrase.isascii():
        return re.search(rf"(?<!\w){escaped}(?!\w)", norm_text) is not None
    # Agglutinative Indic scripts attach suffixes (e.g. Telugu 'నొప్పిగా', 'జ్వరంతో')
    return re.search(rf"(?<!\w){escaped}", norm_text) is not None


def scan_transcript_safety_net(transcript: str) -> dict:
    """Strictly scan raw *transcript* for missed symptoms, danger signs, and crisis cues."""
    norm = (transcript or "").lower().replace("\u2019", "'").replace("\u2018", "'").strip()
    if not norm:
        return {"symptoms": [], "danger_symptoms": [], "crisis_flag": False}

    symptoms: list[str] = []
    for phrase, canonical in MULTILINGUAL_SYMPTOM_MAP:
        if _phrase_in_text(phrase, norm) and not is_negated(norm, phrase):
            if canonical not in symptoms:
                symptoms.append(canonical)

    dangers: list[str] = []
    for phrase, canonical in MULTILINGUAL_DANGER_MAP:
        if _phrase_in_text(phrase, norm) and not is_negated(norm, phrase):
            if canonical not in dangers:
                dangers.append(canonical)

    crisis_flag = any(_phrase_in_text(p, norm) for p in CRISIS_PHRASES)
    return {
        "symptoms": symptoms,
        "danger_symptoms": dangers,
        "crisis_flag": crisis_flag,
    }
