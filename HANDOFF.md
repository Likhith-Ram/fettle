# HANDOFF.md — Voice Health Check-In

> **Project Name:** Voice Health Check-In  
> **Hackathon Track:** *India Runs on Voice* (Sarvam AI Hackathon)  
> **Status:** Production-Ready MVP / Hackathon Ready (89/89 tests passing, live audio verified)  
> **Last Updated:** November 30, 2026

---

## 1. Executive Summary & Vision

**Voice Health Check-In** is a voice-first elder triage and family notification companion tailored for Indian households. 

### The Problem
Elderly Indian parents often live alone or separate from their working adult children. When feeling unwell, elders rarely log symptoms in complex smartphone apps; instead, they downplay symptoms, delay visiting doctors, or self-medicate with leftover prescription pills.

### The Solution
An elderly parent taps a single, large, high-contrast microphone button and speaks naturally for 10–15 seconds in **Telugu**, **Hindi**, or **English**.
1. **Sarvam Saaras v4** transcribes the speech with auto-language detection.
2. **Sarvam 105b** strictly extracts factual symptom parameters into a typed schema (never diagnoses or decides risk).
3. **Pure-Python Deterministic Rules** classify risk into `GREEN`, `YELLOW`, or `RED` based on clinical triage heuristics.
4. **Sarvam Bulbul v4-flash** plays back calm, reassuring, 2-tip spoken guidance to the elder (zero alarming traffic-light colors or warning badges are ever shown to the elder).
5. **WhatsApp-Ready Family Card** is generated with a transparent breakdown, clinical risk rationale, and **2 exact doctor questions** for the adult child to send on WhatsApp or take to the clinic.

---

## 2. Prior Chat Context & Evolution

### Development Journey
1. **Phase 1: Architecture & Foundations**
   - Designed a strictly decoupled multi-layer pipeline: Sarvam AI STT &rarr; Structured Schema Extraction &rarr; Pure-Python Rules &rarr; Localized Calm Audio Generation.
   - Codified non-negotiable safety guardrails: No medical diagnosis, no drug dosing advice, statutory disclaimer always present, and complete protection of the elder from alarming UI cues.

2. **Phase 2: Subagent Fan-Out Implementation**
   - Built the modular backend (`config.py`, `rules.py`, `extract.py`, `stt.py`, `tts.py`, `health_issues.py`, `templates.py`, `main.py`).
   - Implemented 11 discrete clinical health domains in JSON (`health_categories.json`).
   - Implemented an extensibility engine for new diseases/outbreaks via `custom_alerts.json` with mtime-based hot reloading.
   - Crafted the mobile-first frontend in vanilla HTML5/CSS3 with accessibility, "Under the Hood" debug inspection, and WhatsApp clipboard export.

3. **Phase 3: Deep Security & Code Hardening Loop (`/compact-loop`)**
   - Audited all endpoints and internal functions.
   - Added `MAX_AUDIO_BYTES` (10MB limit) payload protection and slow-client upload aborts.
   - Added in-memory rate limiting (`RATE_LIMIT_RPM=60`).
   - Hardened `rules.py` against non-integer or boolean injection via `_nonneg_int`.
   - Prevented LLM hallucination and reasoning leakage by stripping `<think>...</think>` tags and removing danger examples from the system prompt.
   - Added regex-based filename sanitization in `stt.py` to block path traversal.

4. **Phase 4: Real Audio Testing & Live Validation**
   - User provided 3 real recordings in `demo_audio/` (`English.wav`, `Hindi.wav`, `Telugu.wav`).
   - Ran live tests against Sarvam AI endpoints. Identified and resolved regional nuance where Telugu speech for leftover medication (*"పాత మాత్ర"*) was initially missed by the extractor. Prompt was updated to recognize home/neighbor/saved pills, resulting in a 100% correct `RED` triage.

5. **Phase 5: Clarifications & Production Resilience**
   - Confirmed that no external machine learning datasets or fine-tuning models are needed; the hybrid design uses pre-trained Sarvam foundation models paired with deterministic clinical rules.
   - Implemented `DEMO_MODE=1` to allow offline stage presentations without live network or API credits.

---

## 3. Architecture & Key Decisions

```
               [ Elder Speaks: Telugu / Hindi / English ]
                                  |
                                  v
              +---------------------------------------+
              |   Sarvam Saaras v4 (Async STT)        |
              |   language_code="unknown" auto-detect |
              +---------------------------------------+
                                  |
                                  v
              +---------------------------------------+
              |   Sarvam 105b (Fact Extraction)       |
              |   - Strict JSON Schema (Pydantic)     |
              |   - Strips <think> reasoning tokens   |
              |   - NEVER decides risk or treatment   |
              +---------------------------------------+
                                  |
                                  v
              +---------------------------------------+
              |   Pure-Python Rules Engine            |
              |   - Deterministic point scoring       |
              |   - 11 Categories + Outbreak Alerts   |
              |   - Safe fallback: Unrecognized =     |
              |     YELLOW (never false GREEN)        |
              +---------------------------------------+
                     /                         \
                    /                           \
                   v                             v
+------------------------------------+  +------------------------------------+
| Calm Elder Spoken Response         |  | Family WhatsApp Action Card        |
| - Pre-written templates (en/hi/te) |  | - Risk level (GREEN / YELLOW / RED)|
| - Sarvam Bulbul v4-flash TTS       |  | - Clinical rationale summary       |
| - Zero alarm colors shown to elder |  | - 2 Targeted Doctor Questions      |
| - Browser SpeechSynthesis fallback |  | - 1-Click Copy for WhatsApp        |
+------------------------------------+  +------------------------------------+
```

### Core Architectural Decisions & Rationale

| Decision | Rationale |
|:---|:---|
| **LLM for Extraction Only** | LLMs hallucinate risk and dosing. By restricting `sarvam-105b` strictly to JSON parameter extraction, medical liability and unpredictability are eliminated. |
| **Pure-Python Deterministic Rules** | Clinical triage protocols must be verifiable, auditable, and testable. Risk thresholds live in `rules.py` and `config.py` where unit tests can guarantee reproducible outcomes. |
| **Stateless by Design** | No database is required for the MVP. Audio bytes and symptom data exist only in memory during the request lifecycle, ensuring privacy and HIPAA/DPDP compliance. |
| **Calm UX for Elders** | Showing `RED` badges or sirens to an anxious elder spikes blood pressure. Elders only hear soothing, action-oriented tips ("sip warm water", "rest comfortably"). Alarms are routed strictly to the family card. |
| **Hot-Reloadable JSON Taxonomy** | In an epidemic (e.g. Dengue, Nipah), administrators can add new trigger keywords, red flags, and doctor questions to `backend/knowledge/custom_alerts.json` without recompiling, restarting, or touching code. |

---

## 4. Sarvam AI SDK Technical Nuances Handled

1. **Saaras v4 Auto-Detect (`stt.py`)**:
   - `language_code="unknown"` is the exact SDK string required for auto-detection in Saaras v4 (not `"auto"`).
2. **Sarvam 105b Reasoning Output (`extract.py`)**:
   - `sarvam-105b` outputs thinking tokens wrapped in `<think>...</think>`. Our parser strips these before JSON parsing.
   - `reasoning_effort="low"` is set to optimize latency (fallback retries with `"medium"` if first attempt fails).
   - Removed concrete symptom examples from the system prompt to stop the LLM from echoing prompt text on benign transcripts.
3. **Bulbul v4-flash Voice Personas (`tts.py`)**:
   - Requires qualified `<name>_<lang>_<style>` identifiers (e.g., `simran_en_therapist`, `kavya_hi_conversational`, `kavitha_te_conversation`). Bare names like `"meera"` fail with HTTP 400.
   - Includes automatic retry fallback without speaker arguments if a specific voice ID is rejected.

---

## 5. Completed Codebase Overview

```text
Heawl/
|-- demo_audio/                  # Live tested audio samples (WAV format)
|   |-- English.wav              # 65yo, 1d mild fever -> GREEN
|   |-- Hindi.wav                # 68yo, 3d cough/fever -> YELLOW
|   `-- Telugu.wav               # 80yo, 4d fever + leftover pill -> RED
|-- Health-checkin/
    |-- .env                     # Local environment configuration
    |-- .env.example             # Documented template
    |-- docker-compose.yml       # Production orchestration (Backend + Frontend)
    |-- README.md                # Project documentation & quick start
    |-- backend/
    |   |-- config.py            # App settings, thresholds, model names
    |   |-- main.py              # FastAPI endpoints, CORS, rate limits
    |   |-- extract.py           # Sarvam 105b strict JSON schema extractor
    |   |-- stt.py               # Sarvam Saaras v4 speech-to-text wrapper
    |   |-- tts.py               # Sarvam Bulbul v4-flash text-to-speech wrapper
    |   |-- rules.py             # Deterministic triage & scoring logic
    |   |-- health_issues.py     # Taxonomy parser & mtime hot-reloader
    |   |-- templates.py         # Localized elder voice & family text templates
    |   |-- knowledge/
    |   |   |-- health_categories.json   # 11 core clinical domains
    |   |   `-- custom_alerts.json       # Hot-reloadable outbreak alert rules
    |   `-- tests/
    |       |-- test_rules.py            # 48 deterministic scoring & safety tests
    |       |-- test_pipeline.py         # 22 pipeline, mock, and edge case tests
    |       `-- test_api.py              # 19 FastAPI endpoint & security tests
    `-- frontend/
        |-- index.html           # Accessible responsive UI (Voice + Debug + Card)
        |-- nginx.conf           # Reverse proxy, security headers & compression
        `-- Dockerfile           # Alpine Nginx lightweight container
```

---

## 6. Live Audio Verification Results

The three real audio files provided by the user were processed through the full live pipeline with active Sarvam AI APIs:

| File | Language Detected | Transcript Excerpt | Extracted Signals | Triage Result | Verified Behavior |
|:---|:---|:---|:---|:---|:---|
| `English.wav` | English (`en-IN`) | *"I am 65 years old. Having fever from today morning..."* | `age=65`, `fever`, `duration=1`, `no dangers` | **GREEN** | Calm spoken guidance; 2 primary care doctor questions. |
| `Hindi.wav` | Hindi (`hi-IN`) | *"मेरी उम्र 68 साल है। मुझे तीन दिन से बुखार और खांसी है..."* | `age=68`, `fever+cough`, `duration=3` | **YELLOW** | Calm reassurance; recommends non-emergency doctor visit within 24h. |
| `Telugu.wav` | Telugu (`te-IN`) | *"నా వయసు ఎనభై సంవత్సరాలు... నాలుగు రోజులు జ్వరం... పాత మాత్ర..."* | `age=80`, `fever`, `duration=4`, `leftover_pill` | **RED** | Urgent doctor visit recommended; flagged leftover unprescribed tablet danger. |

---

## 7. Operational Modes & Environment Flags

| Flag | Default | Description |
|:---|:---|:---|
| `SARVAM_API_KEY` | `""` | Primary API key for Sarvam AI services. |
| `DEMO_MODE` | `0` | When `1`, returns instant pre-computed mock responses for live presentations with 0 network latency and 0 token usage. |
| `MOCK_STT` | `0` | When `1`, bypasses Saaras v4 and returns mock transcripts. |
| `MOCK_EXTRACT` | `0` | When `1`, bypasses Sarvam 105b and returns mock structured JSON. |
| `MOCK_TTS` | `0` | When `1`, bypasses Bulbul v4 and signals frontend to use browser speech synthesis. |
| `RATE_LIMIT_RPM` | `60` | Maximum allowed check-in requests per client IP per minute. |
| `MAX_AUDIO_BYTES`| `10485760` | Maximum upload size allowed (10MB limit protects memory). |

---

## 8. Open Items & Future Roadmap

### Non-Blocking Items / Polish
1. **Native Clinical Review (`# NEEDS NATIVE REVIEW`)**:
   - The Telugu and Hindi voice templates in `templates.py` are grammatically clear and calm, but should undergo native clinical phrasing review before field medical deployment.
2. **Docker Desktop Requirement**:
   - Ensure the Docker daemon is running prior to issuing `docker compose up --build`.

### Future Product Roadmap (Post-Hackathon)
1. **WhatsApp Business API Webhook**:
   - Directly transmit the generated Family Summary Card to the family member's WhatsApp phone number via Twilio or Meta Cloud API.
2. **On-Device Edge STT Fallback**:
   - Integrate lightweight client-side Whisper WebAssembly or Android speech services for low-connectivity rural health outposts.
3. **Conversational Multi-Turn Triage**:
   - Allow the agent to ask one follow-up question (e.g. *"Did the chest discomfort spread to your arm?"*) when extraction detects ambiguous symptoms.

---

## 9. Verification & Runbook

### Running All Tests Locally
```powershell
# In project root:
& .\.venv\Scripts\python.exe -m pytest Health-checkin/backend/tests -v
```
*Current test suite: **89 passed** in ~1.0s.*

### Running with Docker Compose
```powershell
cd Health-checkin
docker compose up --build
```
- Web Application: <http://localhost:3000>
- Backend API Docs: <http://localhost:8000/docs>
- Health Check: <http://localhost:8000/health>

### Running Stage Demo with Zero Network Risk
Set `DEMO_MODE=1` in `Health-checkin/.env` and restart the backend. All voice scenarios will execute deterministically and instantly.
