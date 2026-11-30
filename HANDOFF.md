# HANDOFF — feattle-in

> **Last updated:** 2026-11-30
> **Repository:** `Health-checkin/` (GitHub remote: `Likhith-Ram/fettle`, branch `main`)
> **Primary stack:** FastAPI + Sarvam AI (`saaras:v4`, `sarvam-105b`, `bulbul:v4-flash`) + Static HTML/CSS/JS + Nginx/Docker

---

## 1. Product Idea & Non-Negotiable Principles

**feattle-in** is a calm, voice-first **self-health check-in and age-aware guiding app** (English, Hindi, Telugu):

1. **Self-health guidance tailored to age and symptoms — not an alarm board.**
   - Users state how they feel and their age in plain speech (up to **60 seconds**).
   - **No traffic-light alarms** (`Red`, `Yellow`, `Green`, `Blue` badges/alerts or Telegram notifications) in the UI — guidance focuses gently on how soon to rest vs seek care based on age (`60+`, `75+`), symptom duration, and warning signs.
2. **Avoid unsafe pills and self-medication mistakes.**
   - Detects leftover pills/injections or specific medicine queries (`medicine_requested`, `medicine_mentioned`).
   - Deterministic, localized **Safe OTC & Medicine Guidance** (`backend/medicine_guidance.py` + `backend/knowledge/medicine_guidance.json`) offers gentle comfort-care options where safe across all 11 domains, explicitly states what to avoid (for example, NSAIDs with ulcers/kidney/BP history, paracetamol with liver/jaundice history), and blocks OTC suggestions whenever urgent/emergency signs, high fever (`>= 103°F`), allergies, pregnancy, or leftover/injectable medications are present.
   - **Never** diagnoses, prescribes, or outputs antibiotics, antivirals, steroids, or milligram dosages.
3. **LLM is extractor-only; Python rules stay deterministic.**
   - `sarvam-105b` extracts structured JSON facts (`age`, `symptoms`, `symptom_days`, `household_sick`, `medicine_mentioned`, `medicine_requested`, `danger_symptoms`, `known_conditions`).
   - Pure-Python rules (`rules.py`, `health_issues.py`, `lexicon.py`, `medicine_guidance.py`, `templates.py`) classify risk/urgency, apply multilingual danger-sign safety nets + Tele-MANAS (`14416`) crisis routing, and render verified guidance in `en`, `hi`, or `te`.

---

## 2. Clean Architecture & File Map

### Backend (`Health-checkin/backend/`)

| File | Responsibility |
| --- | --- |
| `main.py` | FastAPI app (`title="feattle-in API"`), security headers middleware, per-IP rate limiting, `/`, `/api/categories`, `/api/scenarios`, `/api/checkin` |
| `config.py` | Tunable rule thresholds (`RULES_CONFIG`, `emergency_dangers`), Sarvam model config (`SARVAM_TIMEOUT_SECONDS = 30`), shared `env_flag`, `get_api_key`, and `normalize_language` helpers |
| `scenarios.py` | Built-in `DEMO_SCENARIOS` and `DEMO_AUDIO_HASH_MAP` (separated cleanly from API handlers) |
| `stt.py` | Sarvam `saaras:v4` Speech-to-Text async wrapper (`MOCK_STT` support, safe fallback dict) |
| `extract.py` | Structured extraction via `sarvam-105b` (`temperature=0`) + `MOCK_EXTRACT` regex fallback; safe defaults so failures never classify low urgency |
| `lexicon.py` | Multilingual (`en`, `hi`, `te`) regex maps (`MULTILINGUAL_SYMPTOM_MAP`, `MULTILINGUAL_DANGER_MAP`, `MEDICINE_REQUEST_RE`), Indic negation handling, crisis detection |
| `health_issues.py` | Loads `health_categories.json` & `custom_alerts.json`; cross-symptom severe/moderate rule evaluator & domain-matched doctor questions |
| `rules.py` | Deterministic score (`0–1` routine, `2–3` prompt care, `4+`/danger urgent/emergency) with `60+` and `75+` age weights |
| `medicine_guidance.py` | Deterministic OTC safety engine filtering contraindications by tier, age, conditions, allergies, pregnancy, and fever |
| `templates.py` | Calm, non-alarmist localized suggestions, medicine note formatting, and plain-text WhatsApp/family summary card (`en`/`hi`/`te`) |
| `tts.py` | Sarvam `bulbul:v4-flash` TTS returning optional base64 WAV (`MOCK_TTS` safe bypass) |
| `knowledge/*.json` | Curated domain definitions (`health_categories.json`), OTC/avoid rules (`medicine_guidance.json`), and clinician overrides (`custom_alerts.json`) |
| `tests/*.py` | Offline unit & integration suites (`test_api.py`, `test_rules.py`, `test_pipeline.py`, `test_medicine_guidance.py`, `test_safety_and_golden.py`) |

### Frontend (`Health-checkin/frontend/`)

| File | Responsibility |
| --- | --- |
| `index.html` | Semantic accessible HTML shell linking `styles.css` and `app.js` |
| `styles.css` | Editorial Warm Paper (`#f7f3ec` / `#161513`) & Deep Forest Sage (`#1f5c3a` / `#2b734a`) design tokens, `4px` spacing scale, high-contrast focus/reduced-motion rules |
| `app.js` | MediaRecorder capped at `MAX_RECORD_SECONDS = 60` (`1:00` countdown), audio playback, scenario runner, localized medicine/care rendering, WhatsApp clipboard copy |
| `nginx.conf` | Nginx static serving + `/api/` reverse proxy to `backend:8000` (`10m` max body) |

---

## 3. Environment & Running Locally

Copy `.env.example` to `.env` (never commit `.env` — it is ignored by `.gitignore`) and set `SARVAM_API_KEY`, or use `DEMO_MODE=1` for zero-network demos.

```bash
# Run full automated test suite (no API key required)
.\.venv\Scripts\python.exe -m pytest Health-checkin/backend/tests -v

# Start Docker stack (frontend :3000, backend :8000)
cd Health-checkin && docker compose up --build
```

Local dev servers:
- Backend: `uvicorn main:app --host 127.0.0.1 --port 8000` (inside `Health-checkin/backend`)
- Frontend: `python -m http.server 5173 --bind 127.0.0.1 --directory Health-checkin/frontend`

---

## 4. Verification Snapshot

- **Automated tests:** `189 passed, 1 warning in 12.96s` (`.\.venv\Scripts\python.exe -m pytest Health-checkin/backend/tests -q`, run after final backend refactor splitting `scenarios.py` and consolidating `config.py` helpers).
- **Secrets check:** `.env` remains gitignored and untracked.
