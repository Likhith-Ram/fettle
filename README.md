# feattle-in

Calm, multilingual voice-first self-health check-in and age-aware daily guidance web application (English, Hindi, and Telugu).

**feattle-in** helps users describe how they feel in plain speech (up to 60 seconds), avoid unsafe leftover pills or unverified medicines, understand next steps suited to their age and symptoms, and share a clear care summary without alarmist red/yellow/green UI clutter.

## Core Design Principles

1. **Deterministic safety logic (never AI-decided):**
   - Sarvam STT (`saaras:v4`) transcribes spoken audio, and Sarvam LLM (`sarvam-105b`) only extracts structured facts (age, symptoms, duration, household illness, existing conditions, medicine mentions/requests).
   - Pure-Python rules ([rules.py](backend/rules.py), [health_issues.py](backend/health_issues.py), [lexicon.py](backend/lexicon.py), [medicine_guidance.py](backend/medicine_guidance.py)) handle age weighting (`60+` and `75+`), danger-sign overrides, crisis helpline routing (Tele-MANAS `14416`), and safe OTC guidance.
2. **Safe medicine guidance without prescribing:**
   - Covers 11 clinical domains defined in [medicine_guidance.json](backend/knowledge/medicine_guidance.json) in English, Hindi, and Telugu.
   - Blocks OTC suggestions automatically on urgent/emergency signs, high fever (`>= 103 F`), leftover pills/injections, drug allergies, or pregnancy, and warns against interacting drugs (for example, NSAIDs in ulcers/kidney/BP history or paracetamol in liver/jaundice history).
   - Never diagnoses or prescribes antibiotics, antivirals, steroids, or fixed milligram doses.
3. **Calm voice & family handoff:**
   - Browser microphone capture is capped at **60 seconds (1 minute)** with a live countdown ring.
   - Guidance is spoken back via Sarvam TTS (`bulbul:v4-flash`) and paired with a plain-text WhatsApp/SMS summary card and doctor questions.

## Repository Structure

```
Health-checkin/
├── backend/
│   ├── knowledge/
│   │   ├── custom_alerts.json       # Custom warning phrases & clinician overrides
│   │   ├── health_categories.json   # 11 health domains, symptom cues & doctor questions
│   │   └── medicine_guidance.json   # Localized safe OTC & avoid-medicine rules (en/hi/te)
│   ├── tests/
│   │   ├── test_api.py
│   │   ├── test_medicine_guidance.py
│   │   ├── test_pipeline.py
│   │   ├── test_rules.py
│   │   └── test_safety_and_golden.py
│   ├── config.py                    # Tunable rules, timeouts, env helpers & language normalizer
│   ├── extract.py                   # Structured Sarvam 105b extraction + regex mock fallback
│   ├── health_issues.py             # 11-domain matcher & severe/moderate warning rules
│   ├── lexicon.py                   # EN/HI/TE symptom/medicine regex & crisis safety net
│   ├── main.py                      # FastAPI routes, rate limiter & security middleware
│   ├── medicine_guidance.py         # Deterministic OTC & safety contraindication engine
│   ├── rules.py                     # Age-weighted scoring & danger-sign escalation
│   ├── scenarios.py                 # Built-in check-in scenarios & demo audio hash map
│   ├── stt.py                       # Sarvam saaras:v4 speech-to-text client
│   ├── templates.py                 # Calm localized guidance & shareable family summary templates
│   ├── tts.py                       # Sarvam bulbul:v4-flash text-to-speech client
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── app.js                       # Recorder (60s cap), API client, localized rendering & clipboard copy
│   ├── index.html                   # Semantic accessible shell
│   ├── nginx.conf                   # Production reverse proxy (/api/ -> backend:8000)
│   ├── styles.css                   # Warm Paper / Deep Forest Sage palette & layout styles
│   └── Dockerfile
├── demo_audio/                      # Sample EN/HI/TE audio recordings
├── docker-compose.yml
├── .env.example
├── HANDOFF.md
└── README.md
```

## Quick Start

### 1. Docker Compose (recommended)

```bash
cp .env.example .env
# Add your SARVAM_API_KEY in .env (or set DEMO_MODE=1 for deterministic offline scenarios)
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`

### 2. Local Development & Tests

```bash
# Backend tests (no external API calls needed)
cd Health-checkin/backend
pip install -r requirements.txt
pytest tests -v

# Start backend server
uvicorn main:app --host 127.0.0.1 --port 8000

# Serve static frontend in another terminal
python -m http.server 5173 --bind 127.0.0.1 --directory ../frontend
```

## API Overview

- `GET /` — Health check (`{"status": "ok", "service": "health-checkin"}`)
- `GET /api/categories` — Supported health domains
- `GET /api/scenarios` — Built-in sample scenarios
- `POST /api/checkin` — Accepts multipart audio upload (`.wav`/`.webm`/`.ogg`/`.mp3`, max 10 MB) or JSON `{"scenario_id": "...", "language": "en|hi|te"}`; returns transcript, extracted clinical JSON, guidance, medicine guidance, doctor questions, shareable summary, and optional base64 WAV audio.

---

*Guidance only, pending clinician review — not a medical diagnosis or prescription.*
