"""Built-in demo scenarios and deterministic audio fixture hashes for feattle-in."""
from __future__ import annotations


DEMO_SCENARIOS = [
    # ── Core scoring scenarios ──
    {
        "id": "green",
        "group": "core",
        "label": "GREEN – mild, 1 day",
        "description": "65-year-old, unwell 1 day, no medicine",
        "sample_transcript": (
            "I am 65 years old, I have had mild fever for 1 day "
            "and have not taken any medicine."
        ),
        "extracted": {
            "age": 65,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["fever"],
            "primary_complaint": "fever",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "yellow",
        "group": "core",
        "label": "YELLOW – moderate, 3 days",
        "description": "62-year-old, unwell 3 days",
        "sample_transcript": (
            "I am 62 years old. I have had fever and body ache for 3 days "
            "and have not taken any medicine."
        ),
        "extracted": {
            "age": 62,
            "symptom_days": 3,
            "household_sick_count": 0,
            "symptoms": ["fever", "body ache"],
            "primary_complaint": "fever",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "red",
        "group": "core",
        "label": "RED – high risk, leftover tablet",
        "description": "65-year-old, unwell 4 days, took leftover tablet",
        "sample_transcript": (
            "I am 65 years old. I have had fever for 4 days "
            "and took a leftover tablet I had at home."
        ),
        "extracted": {
            "age": 65,
            "symptom_days": 4,
            "household_sick_count": 0,
            "symptoms": ["fever"],
            "primary_complaint": "fever",
            "medicine_mentioned": "leftover_pill",
            "danger_symptoms": [],
        },
    },
    # ── Discrete non-fever health-issue scenarios ──
    {
        "id": "respiratory_cough",
        "group": "health_issues",
        "label": "Respiratory – elder cough & phlegm (4 days)",
        "description": "68-year-old with cough, chest congestion, and phlegm for 4 days",
        "extracted": {
            "age": 68,
            "symptom_days": 4,
            "household_sick_count": 0,
            "symptoms": ["cough", "chest congestion", "phlegm"],
            "primary_complaint": "cough",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "gi_jaundice",
        "group": "health_issues",
        "label": "GI / Liver – stomach pain, vomiting & yellow eyes",
        "description": "64-year-old with stomach pain, vomiting, and yellow eyes for 3 days",
        "extracted": {
            "age": 64,
            "symptom_days": 3,
            "household_sick_count": 0,
            "symptoms": ["stomach pain", "vomiting", "yellow eyes"],
            "primary_complaint": "stomach pain",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "cardiac_chest",
        "group": "health_issues",
        "label": "Cardiac – chest tightness spreading to arm",
        "description": "62-year-old with chest tightness spreading to left arm (instant RED)",
        "extracted": {
            "age": 62,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["chest tightness", "pain spreading to left arm"],
            "primary_complaint": "chest pain",
            "medicine_mentioned": "none",
            "danger_symptoms": ["chest tightness", "chest pain spreading to arm or jaw"],
        },
    },
    {
        "id": "stroke_neuro",
        "group": "health_issues",
        "label": "Neurological – slurred speech & face drooping",
        "description": "70-year-old with sudden slurred speech and face drooping (instant RED)",
        "extracted": {
            "age": 70,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["slurred speech", "face drooping", "weakness"],
            "primary_complaint": "slurred speech",
            "medicine_mentioned": "none",
            "danger_symptoms": ["slurred speech", "face drooping"],
        },
    },
    {
        "id": "diabetic_sugar",
        "group": "health_issues",
        "label": "Metabolic – sweating, shakiness, very low blood sugar",
        "description": "66-year-old with sweating, shakiness, and very low blood sugar (instant RED)",
        "extracted": {
            "age": 66,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["sweating with shakiness", "weakness", "very low blood sugar"],
            "primary_complaint": "blood sugar",
            "medicine_mentioned": "none",
            "danger_symptoms": ["very low blood sugar"],
        },
    },
    {
        "id": "urinary_uti",
        "group": "health_issues",
        "label": "Urinary – burning urination with fever (3 days)",
        "description": "65-year-old with burning urination and fever for 3 days",
        "extracted": {
            "age": 65,
            "symptom_days": 3,
            "household_sick_count": 0,
            "symptoms": ["burning urination", "burning urination with fever", "fever"],
            "primary_complaint": "burning urination",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
    {
        "id": "bite_emergency",
        "group": "health_issues",
        "label": "Bite Emergency – stray dog bite / snake bite",
        "description": "58-year-old bitten by a stray dog / snake bite emergency (instant RED)",
        "extracted": {
            "age": 58,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["stray dog bite", "wound"],
            "primary_complaint": "dog bite",
            "medicine_mentioned": "none",
            "danger_symptoms": ["dog bite"],
        },
    },
    {
        "id": "mild_cold",
        "group": "health_issues",
        "label": "Respiratory (Mild) – 1-day cold & sore throat",
        "description": "30-year-old with mild cold and sore throat for 1 day (GREEN)",
        "extracted": {
            "age": 30,
            "symptom_days": 1,
            "household_sick_count": 0,
            "symptoms": ["cold", "sore throat"],
            "primary_complaint": "cold",
            "medicine_mentioned": "none",
            "danger_symptoms": [],
        },
    },
]


DEMO_AUDIO_HASH_MAP: dict[str, dict] = {
    # English.wav: 65yo, 1d mild fever -> GREEN
    "fe04d3f07ea4235c21ff0b53aac01845007bc75f30ba6537c634bb8e30a16c9c": {
        "scenario_id": "green",
        "language": "en",
        "transcript": "I am 65 years old. I have had mild fever since this morning and have not taken any medicine.",
    },
    # Hindi.wav: 68yo, 3d fever & cough -> YELLOW
    "93b683050377e3d6ff0a9a4bdc47b54de525da4dd4ab7474bf6e07361191a2c1": {
        "scenario_id": "yellow",
        "language": "hi",
        "transcript": "मेरी उम्र 68 साल है। मुझे तीन दिन से बुखार और खांसी है।",
    },
    # Telugu.wav: 80yo, 4d fever + leftover pill -> RED
    "1e9c7ecb872ea28a723344f156846a71bd5ddee23df7fa9ed4583d24d6642fdf": {
        "scenario_id": "red",
        "language": "te",
        "transcript": "నా వయసు ఎనభై సంవత్సరాలు. నాలుగు రోజుల నుండి జ్వరం ఉంది. ఇంట్లో ఉన్న పాత మాత్ర వేసుకున్నాను.",
    },
}
