# HANDOFF.md — feattle-in

> **Project Name:** feattle-in  
> **Repository:** <https://github.com/Likhith-Ram/fettle.git>  
> **Hackathon Track:** *India Runs on Voice* (Sarvam AI Hackathon)  
> **Status:** Hardened MVP Ready (**142/142 tests passing**, live audio & scenarios verified)  
> **Last Updated:** November 30, 2026

---

## 1. Core Idea & Product Philosophy

**feattle-in** is a calm, voice-first **self-health-checking and self-care guidance app** for everyday people speaking **Telugu**, **Hindi**, or **English**.

### What It Is (and Is Not)
- **A self-gearing health-checking guide — not an alarm system:** Users speak naturally for 10–15 seconds about how they feel, mentioning their age, duration, temperature, or any home remedies/tablets they took.
- **Age-calibrated, zero-alarm guidance:** Everyone receives calm, practical self-care guidance calibrated to their stated **age**, current symptom standards, and risk habits — **never** false-alarm colors (`Red`, `Yellow`, `Green`, `Blue`), sirens, or panic badges on screen.
- **Focused on preventing bad self-medication & delays:** A core goal is catching unsafe habits early (e.g., taking leftover prescription tablets, unverified injections, or waiting out persistent symptoms) and preparing a clean WhatsApp-ready note with **2 doctor questions** before visiting a clinic.
- **Never diagnoses or prescribes:** Always clarifies that it is a guide, never names drugs/doses, and never leaves unclear or risky complaints unaddressed.

---

## 2. How the System Works

```text
               [ User Speaks: Telugu / Hindi / English ]
                                  |
                                  v
              +---------------------------------------+
              |   Sarvam Saaras v4 (Async STT)        |
              |   language_code="unknown" auto-detect |
              +---------------------------------------+
                                  |
                                  v
              +---------------------------------------+
              |   Sarvam 105b + Deterministic Safety  |
              |   - Strict Pydantic JSON Schema       |
              |   - Strips <think> reasoning tokens   |
              |   - lexicon.py transcript safety net  |
              |   - NEVER decides care tier/treatment |
              +---------------------------------------+
                                  |
                                  v
              +---------------------------------------+
              |   Pure-Python Guidance Rules Engine   |
              |   - Age-calibrated (60+, 75+, general)|
              |   - Duration, temp (>=103F), leftover |
              |     pills, 11 JSON symptom domains    |
              |   - Cross-symptom word matching       |
              +---------------------------------------+
                     /                         \
                    /                           \
                   v                             v
+------------------------------------+  +------------------------------------+
| Calm Spoken Guidance (Audio + Text)|  | Shareable Care Summary Card        |
| - Pre-written templates (en/hi/te) |  | - Human labels (Home Comfort Care, |
| - Sarvam Bulbul v4-flash TTS       |  |   Doctor Check, Same-Day Care...)  |
| - Zero alarm colors/red/yellow/    |  | - Zero Red/Yellow/Green badges     |
|   green shown anywhere in the UI   |  | - Top reasons + 2 Doctor Questions |
| - Browser SpeechSynthesis fallback |  | - 1-Click Copy for WhatsApp        |
+------------------------------------+  +------------------------------------+
```

### Key Safety & Architecture Decisions

| Decision | Rationale |
|:---|:---|
| **Calm Self-Check UX (No Alarm Badges)** | Removed all `RED`/`YELLOW`/`GREEN`/`EMERGENCY` traffic-light indicators and red/amber stripes from the UI. Guidance renders softly as *"Home Comfort Care"*, *"Doctor Check Recommended"*, *"Same-Day Clinic Care"*, or *"Immediate Care Support"*. |
| **LLM Extracts Only; Python Rules Decide** | `sarvam-105b` strictly extracts factual JSON (`age`, `symptom_days`, `temperature_f`, `symptoms`, `medicine_mentioned`, `household_sick_count`) and never emits diagnoses, doses, or risk decisions. |
| **Cross-Symptom Matching + Transcript Safety Net** | Compound triggers like `["fever", "stiff neck"]` match across the full symptom list (`health_issues.py`), and `lexicon.py` scans the raw transcript for missed critical phrases or self-harm/crisis cues (routing emotional crisis to Tele-MANAS `14416`) while respecting EN/HI/TE negations. |
| **Honest Messaging Without Premature Bot Integrations** | Intentionally excluded Telegram push notifications (`notify.py` removed for Round 2 MVP) so elder guidance never promises external alerts that aren't guaranteed; WhatsApp sharing happens transparently via 1-click **"Copy for WhatsApp"**. |
| **Hot-Reloadable JSON Taxonomy (Crash-Safe)** | Outbreak rules in `backend/knowledge/custom_alerts.json` hot-reload via file mtime tracking. Corrupt edits log and preserve the prior valid taxonomy instead of causing HTTP `500` errors. |
| **Stateless Privacy** | Zero database persistence; voice bytes and extracted JSON exist only in memory during the request, and `/api/checkin` responses send `Cache-Control: no-store`. |

---

## 3. Prior Chat Context & Major Iterations

1. **Initial Architecture & Subagent Build:** Decoupled STT (`saaras:v4`), Schema Extraction (`sarvam-105b`), Pure-Python Rules (`rules.py`), 11-domain JSON taxonomy (`health_categories.json`), Calm Templates (`templates.py`), and TTS (`bulbul:v4-flash`).
2. **Real Audio Validation:** Tested 3 live recordings (`English.wav`, `Hindi.wav`, `Telugu.wav`), tuning Sarvam SDK nuances (`language_code="unknown"`, `<think>` stripping, `bulbul:v4-flash` persona IDs, Telugu `"పాత మాత్ర"` leftover-pill extraction).
3. **Deep External Review & Safety Hardening:**
   - Fixed the split-symptom red-flag gap (`["chest pain"]`, `["fever", "stiff neck"]`, `["breathlessness"]`, `["fall"]`) via cross-symptom token matching, plain danger entries, elder `attention_keywords`, and `lexicon.py` transcript scanning.
   - Separated same-day clinic triggers (e.g. `dog bite`, `≥103°F` fever, `leftover_pill`) from immediate `108` hospital support (`chest pain`, `stroke`, `snake bite`, `breathing difficulty`).
   - Hardened duration parsing (weeks/months/today), negation handling (fixed Python `\b` vs Hindi combining marks `नहीं`), third-party age exclusion (*"my wife is 65"*), `age >= 75` tiering, and `asyncio.wait_for` (`15s`) Sarvam API timeouts.
4. **UI/UX Redesign (`modern-web-guidance` Compliant):**
   - Removed every `RED`/`YELLOW`/`GREEN`/`EMERGENCY` traffic-light alert from [frontend/index.html](frontend/index.html).
   - Redesigned into a clean botanical-teal, high-contrast self-care interface with dark-mode support, accessible touch targets (`48px` coarse pointer), native `<details>` accordions for examples & inspection details, and strict base64 audio validation.
5. **Security Audit (`/compact-loop`) & Repo Setup:** Verified strict upload caps (`10 MB` in FastAPI & Nginx), rate limiting (`60 RPM`), API security headers (`X-Content-Type-Options: nosniff`, `Cache-Control: no-store`), and pushed clean source to <https://github.com/Likhith-Ram/fettle.git>.

---

## 4. Completed Codebase Overview

```text
Health-checkin/
|-- .env                         # Local secrets (git-ignored)
|-- .env.example                 # Documented environment template
|-- .gitignore                   # Excludes .env, .venv/, caches
|-- HANDOFF.md                   # This document
|-- README.md                    # Setup & demo overview
|-- docker-compose.yml           # Backend (:8000) + Nginx Frontend (:3000)
|-- demo_audio/                  # Live tested audio samples (SHA-256 matched in DEMO_MODE)
|   |-- English.wav              # 65yo, 1d mild fever -> Home Comfort Care
|   |-- Hindi.wav                # 68yo, 3d fever/cough -> Doctor Check Recommended
|   `-- Telugu.wav               # 80yo, 4d fever + leftover pill -> Same-Day Clinic Care
|-- backend/
|   |-- config.py                # Thresholds, model IDs, timeouts, CORS, FAMILY_LANGUAGE
|   |-- main.py                  # FastAPI entrypoint, security headers, safety-net merge
|   |-- stt.py                   # Sarvam Saaras v4 async STT with 15s timeout & sanitization
|   |-- extract.py               # Sarvam 105b strict JSON extractor (temp °C->°F, negation)
|   |-- lexicon.py               # Shared EN/HI/TE symptom/danger/negation/crisis scanner
|   |-- rules.py                 # Deterministic scoring, age 60/75+ tiers, reason severity sort
|   |-- health_issues.py         # Taxonomy matching + crash-safe mtime hot-reload
|   |-- templates.py             # Calm localized EN/HI/TE replies + 2 doctor questions
|   |-- tts.py                   # Sarvam Bulbul v4-flash TTS + calm persona fallback
|   |-- knowledge/
|   |   |-- health_categories.json   # 11 discrete clinical domains + heat illness
|   |   `-- custom_alerts.json       # Zero-code custom triggers/outbreaks
|   `-- tests/
|       |-- test_rules.py            # Core rules & domain scoring tests
|       |-- test_pipeline.py         # Extraction, STT, TTS, template safety tests
|       |-- test_api.py              # Endpoint, upload limit, rate-limit tests
|       `-- test_safety_and_golden.py# 25+ golden cases, JSON alias self-check, crisis/negation
`-- frontend/
    |-- index.html               # Accessible calm UI (zero traffic lights, light/dark, accordions)
    |-- nginx.conf               # Reverse proxy, security headers, 10m body cap
    `-- Dockerfile               # Alpine Nginx container
```

---

## 5. Verification Results

- **Offline Test Suite (`pytest`):** `142 passed, 1 warning in ~10-13s` across rules, JSON alias self-consistency, messy phrasing, negation, crisis routing, security headers, and `DEMO_MODE` hashing.
- **Live End-to-End Pipeline (`DEMO_MODE=0`, active `SARVAM_API_KEY`):**
  - `English.wav` &rarr; `lang: en`, `reasons: ['age 65 (≥60)']`, `453,856` bytes b64 audio (`Home Comfort Care`)
  - `Hindi.wav` &rarr; `lang: hi`, `reasons: ['unwell for 3 days (≥3)', 'age 68 (≥60)']`, `401,376` bytes b64 audio (`Doctor Check Recommended`)
  - `Telugu.wav` &rarr; `lang: te`, `reasons: ['mentioned leftover_pill', 'unwell for 4 days (≥3)', 'age 80 (≥75)']`, `668,268` bytes b64 audio (`Same-Day Clinic Care`)
- **All 11 Demo Scenarios Verified:** Confirmed accurate triage outputs, severity-sorted top reasons, and live Bulbul TTS generation.

---

## 6. Operational Flags & Runbook

| Flag | Default | Description |
|:---|:---|:---|
| `SARVAM_API_KEY` | `""` | Sarvam AI API key. |
| `DEMO_MODE` | `0` | `1` serves cached scenario/hash-matched audio offline without API calls. |
| `MOCK_STT` / `MOCK_EXTRACT` / `MOCK_TTS` | `0` | Independent mock toggles for offline pipeline runs. |
| `FAMILY_LANGUAGE` | `""` | Optional card language override (e.g. `"en"`). |
| `SARVAM_TIMEOUT_SECONDS` | `15` | Timeout guard on all Sarvam SDK calls. |
| `MAX_AUDIO_BYTES` | `10485760` | 10 MB upload cap (matched by `client_max_body_size 10m` in `nginx.conf`). |

### Quick Commands
```powershell
# Run offline tests (from Heawl/ root):
& .\.venv\Scripts\python.exe -m pytest Health-checkin/backend/tests -q

# Run local dev servers directly:
cd Health-checkin\backend; ..\..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
& .\.venv\Scripts\python.exe -m http.server 5173 --bind 127.0.0.1 --directory Health-checkin\frontend
# Open http://localhost:5173

# Run Docker Compose stack (requires Docker Desktop running):
cd Health-checkin
docker compose up --build
# Open http://localhost:3000
```

---

## 7. Open Items & Notes Before Clinician Deployment

1. **Native Clinical Phrasing Review (`# NEEDS NATIVE REVIEW`):** Hindi and Telugu localized strings in `backend/templates.py` should be reviewed by native speakers / clinicians before field rollout.
2. **Heuristic Thresholds:** Age (`60+` / `75+`), duration, and scoring weights in `backend/config.py` are heuristic screening defaults pending clinician review.
3. **Browser Mic Smoke Test:** Perform a quick live microphone check in Chrome/Safari on the demo laptop to confirm OS mic permissions and WebM/MP4 playback.
4. **Git Sync Note:** Check `git status` in `Health-checkin/` before demoing/deploying if the latest UI polish (`frontend/index.html`) and `HANDOFF.md` update haven't been pushed to `fettle.git` yet.
