# feattle-in

> **Calm, voice-first self-health check-in and age-aware triage guidance across English, Hindi (`हिन्दी`), and Telugu (`తెలుగు`).**  
> Repository: [`Likhith-Ram/fettle`](https://github.com/Likhith-Ram/fettle) · Service ID: `health-checkin`

**feattle-in** enables older adults and families to describe symptoms naturally in speech (capped at **60 seconds**), receive calm spoken guidance in their language, avoid unsafe self-medication (leftover tablets, unverified injections, or conflicting OTC drugs), and generate a structured, copyable clinic summary with targeted doctor questions—without alarmist red/yellow/green UI theater.

---

## System Architecture

feattle-in separates **speech/fact extraction (AI)** from **clinical triage & guidance (deterministic Python)** so an LLM never makes risk decisions, invents diagnoses, or prescribes drugs.

```text
Browser (MediaRecorder ≤ 60s, WebM/MP4/OGG)
  │
  ▼  POST /api/checkin  (per-IP rate limit, 10 MB cap, Cache-Control: no-store)
FastAPI Backend
  ├─► 1. Speech-to-Text      Sarvam `saaras:v4` (auto-detect en/hi/te; UI language fallback)
  ├─► 2. Safety-Net Lexicon  Deterministic EN/HI/TE regex (clause-scoped & Indic-suffix negation + crisis `14416`)
  ├─► 3. Fact Extraction     Sarvam `sarvam-105b` (`response_format: json_schema`, `temperature=0`, extractor-only)
  ├─► 4. Risk Classifier     Pure-Python rules (`RULES_CONFIG` + 11 clinical domains + `YELLOW` fail-safe floor)
  ├─► 5. OTC Safety Engine   Deterministic contraindication filter (`medicine_guidance.json`, zero doses/Rx drugs)
  └─► 6. Voice & Summary     Sarvam `bulbul:v4-flash` TTS (base64 WAV) + localized elder script & clinic card
```

### Core Engineering Guarantees

- **Strict LLM Boundary:** `sarvam-105b` only normalizes spoken utterances into a validated Pydantic schema (`HealthExtraction`). Urgency tiers, danger overrides, and elder/clinic text come exclusively from pure-Python rules and reviewed templates.
- **Fail-Safe Default (`NEVER GREEN on Failure`):** Unusable/silent audio, STT timeouts, or failed LLM extraction—even when a deterministic safety net rescues partial symptoms—automatically enforce a minimum `YELLOW` (*doctor check recommended*) floor rather than false reassurance.
- **Deterministic OTC Guardrails (No Prescribing):** When a user asks which tablet to take (`medicine_requested`), `medicine_guidance.py` evaluates urgency, temperature (`≥ 103°F`), leftover pills/injections, pregnancy, allergies, and organ history across **11 clinical domains**:
  - Automatically blocks all OTC suggestions on urgent/`RED` cases, leftover/injectable mentions, pregnancy, or drug allergies.
  - Filters paracetamol on liver/jaundice history and warns against NSAIDs with ulcers, kidney disease, high BP, or age `75+`.
  - Never outputs antibiotics, antivirals, steroids, or fixed milligram dosages.
- **Privacy-First Stateless Design:** Zero database persistence, zero user accounts, and `Cache-Control: no-store` on `/api/checkin` responses. No PII or audio is stored server-side.
- **Calm, Accessible UX:** Warm Paper / Deep Forest Sage palette (`index.html` + `how-it-works.html`), large touch targets, `0:00 / 1:00` countdown, Web Speech fallback if TTS is unavailable, and a collapsible technical record (transcript, extracted JSON, care path) for verification.

---

## Triage Scoring Model (`RULES_CONFIG`)

> *Thresholds are illustrative. Verify against WHO / Indian health guidance (MoHFW / ICMR) before clinical use.*

| Signal / Condition | Rule | Effect |
| --- | --- | --- |
| **Age** | `60–74` yrs / `75+` yrs | `+1` / `+2` points |
| **Duration** | `symptom_days >= 3` | `+2` points |
| **Household Spread** | `household_sick_count >= 2` | `+2` points |
| **Unsafe Medication** | `leftover_pill` or `injection` | `+2` points |
| **Moderate Clinical Warnings** | Cross-symptom rules (e.g., jaundice, UTI with fever) | `+2` points each |
| **Danger Signs / High Fever** | Any domain red flag or `temperature_f >= 103.0` | Instant `RED` (plus `emergency=True` → `108` hospital prompt) |
| **Self-Harm / Acute Distress** | Multilingual crisis lexicon match | Overrides scoring → Tele-MANAS `14416` / `108` support |
| **Missing Fields** | Explicitly `null` | `+0` points, surfaced in `not_stated` |

Score bands: `0–1` → `GREEN` (routine comfort care) · `2–3` → `YELLOW` (doctor check recommended) · `4+` or danger sign → `RED` (same-day visit / emergency).  
*(In the elder-facing UI, traffic-light badges and alarmist phrasing are intentionally omitted to avoid causing panic.)*

---

## Repository Structure

```text
fettle/
├── backend/
│   ├── knowledge/
│   │   ├── custom_alerts.json       # Clinician-editable hot-reloaded alert overrides
│   │   ├── health_categories.json   # 11 clinical domains, triggers, red flags & doctor questions
│   │   └── medicine_guidance.json   # Localized EN/HI/TE safe comfort options & avoid rules
│   ├── tests/                       # 192 offline unit, integration, safety & golden tests
│   ├── config.py                    # Env config, CORS origins, language normalization, RULES_CONFIG
│   ├── extract.py                   # Sarvam 105b structured extractor + offline regex mock
│   ├── health_issues.py             # 11-domain taxonomy loader & cross-symptom matcher
│   ├── lexicon.py                   # EN/HI/TE lexicon, clause/suffix negation & crisis safety net
│   ├── main.py                      # FastAPI app, security headers, rate limiter & routes
│   ├── medicine_guidance.py         # Deterministic OTC & contraindication engine
│   ├── rules.py                     # Age-weighted scoring & danger-sign classifier
│   ├── scenarios.py                 # Built-in API scenarios & SHA-256 demo audio hash map
│   ├── stt.py                       # Sarvam saaras:v4 async speech-to-text wrapper
│   ├── templates.py                 # Calm localized elder scripts & WhatsApp/clinic card formatter
│   ├── tts.py                       # Sarvam bulbul:v4-flash TTS wrapper
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── index.html                   # Single-tap voice check-in & clinic summary UI
│   ├── how-it-works.html            # Architecture, OTC safety matrix & domain guide
│   ├── app.js                       # MediaRecorder (60s cap), audio playback, API client, copy helper
│   ├── styles.css                   # Accessible light/dark design tokens & responsive layout
│   ├── nginx.conf                   # Reverse proxy (`/api/` -> `backend:8000`, `10m` upload limit)
│   └── Dockerfile
├── demo_audio/                      # Deterministic EN / HI / TE `.wav` test fixtures
├── docker-compose.yml               # Full-stack local orchestration (frontend :3000, backend :8000)
├── vercel.json                      # Vercel Services routing (static frontend + Python FastAPI)
├── .env.example
└── HANDOFF.md
```

---

## Configuration

Copy `.env.example` to `.env` before running locally or via Docker Compose:

| Variable | Default | Purpose |
| --- | --- | --- |
| `SARVAM_API_KEY` | *(required for live AI)* | API key from [dashboard.sarvam.ai](https://dashboard.sarvam.ai/) |
| `DEMO_MODE` | `0` | Set to `1` to serve deterministic cached results with zero network calls |
| `STT_MODEL` | `saaras:v4` | Sarvam Speech-to-Text model |
| `LLM_MODEL` | `sarvam-105b` | Sarvam structured extraction model |
| `TTS_MODEL` | `bulbul:v4-flash` | Sarvam Text-to-Speech model |
| `TTS_SPEAKER` | *(lang default)* | Optional Bulbul v4 persona override |
| `FAMILY_LANGUAGE` | *(match elder)* | Force clinic card language (`en`, `hi`, `te`) independently of spoken language |
| `ALLOWED_ORIGINS` | `localhost` origins | Comma-separated CORS allowlist (Vercel hosts auto-appended) |
| `RATE_LIMIT_RPM` | `60` | Per-IP requests/minute limit on `/api/checkin` (`0` disables) |

---

## Quick Start

### 1. Docker Compose (Recommended)

```bash
cp .env.example .env
# Add SARVAM_API_KEY in .env (or set DEMO_MODE=1 for zero-network evaluation)
docker compose up --build
```

- **Web App:** `http://localhost:3000` (and `/how-it-works.html`)
- **API Docs / Health:** `http://localhost:8000`

### 2. Local Development & Automated Tests

```bash
# Run the full offline test suite (no API key or network required)
cd backend
pip install -r requirements.txt
pytest tests -v

# Start FastAPI backend
uvicorn main:app --host 127.0.0.1 --port 8000

# In a second terminal, serve the static frontend
python -m http.server 5173 --bind 127.0.0.1 --directory ../frontend
```

---

## API Reference

| Endpoint | Method | Description |
| --- | --- | --- |
| `/` | `GET` | Health probe (`{"status": "ok", "service": "health-checkin"}`) |
| `/api/categories` | `GET` | Lists all 11 supported clinical domains and escalation rule counts |
| `/api/scenarios` | `GET` | Lists built-in test/demo scenario IDs (`green`, `yellow`, `red`, and 8 domain scenarios) |
| `/api/checkin` | `POST` | Accepts multipart `audio` (max 10 MB) or JSON `{"scenario_id": "...", "language": "en\|hi\|te"}` |

### Quick CLI Verification (`DEMO_MODE=1` or Live Key)

```bash
# Test via built-in scenario JSON
curl -X POST http://localhost:8000/api/checkin \
  -H "Content-Type: application/json" \
  -d '{"scenario_id": "red", "language": "te"}'

# Test via included Telugu audio fixture
curl -X POST http://localhost:8000/api/checkin \
  -F "audio=@demo_audio/Telugu.wav"
```

---

## Demo Walkthrough Scripts

Speak any of these directly into the microphone button (or run the matching `demo_audio/*.wav` file in `DEMO_MODE=1`):

1. **Routine Check-In (English · Score 1):**  
   *"I am 65 years old. I have had mild fever since this morning and have not taken any medicine."* (`demo_audio/English.wav`)
2. **Prolonged Symptoms (Hindi · Score 3):**  
   *"मेरी उम्र 68 साल है। मुझे तीन दिन से बुखार और खांसी है।"* (`demo_audio/Hindi.wav`)
3. **Unsafe Self-Medication (Telugu · Score 5):**  
   *"నా వయసు ఎనభై సంవత్సరాలు. నాలుగు రోజుల నుండి జ్వరం ఉంది. ఇంట్లో ఉన్న పాత మాత్ర వేసుకున్నాను."* (`demo_audio/Telugu.wav`)
4. **Safe OTC Query (Any Language):**  
   *"I am 35 years old with mild fever, which tablet should I take?"* → Surfaces safe comfort-care guidance while automatically blocking OTC tablets whenever red flags, leftover pills, `103°F+` fever, allergy, or pregnancy are present.

---

*Guidance only — thresholds are illustrative and subject to WHO / Indian MoHFW & ICMR clinician verification, not a medical diagnosis or prescription.*
