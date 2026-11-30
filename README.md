# feattle-in

Voice-first self-health-checking and calm care guidance app for Telugu, Hindi, and English speakers ("India Runs on Voice"). Users tap one mic button, describe how they feel (with age, symptom duration, or home medicines taken), hear calm spoken suggestions back without any false-alarm Red/Yellow/Green badges, and get a shareable care summary with 2 doctor questions.

## Key Safety Architecture

- **LLM extracts only (`backend/extract.py`)**: `sarvam-105b` with strict `json_schema` converts spoken speech into structured JSON fields. It never decides risk or generates medical advice.
- **Pure-Python rules decide (`backend/rules.py` + `backend/health_issues.py`)**: deterministic rule thresholds and JSON symptom domains assign internal `GREEN` / `YELLOW` / `RED` scoring. Unrecognized live complaints and extraction failures default safely to `YELLOW` (never `GREEN`).
- **Pre-written calm templates speak (`backend/templates.py` + `backend/tts.py`)**: elder suggestions use calm, reassuring language (`en`, `hi`, `te`; Hindi/Telugu marked `# NEEDS NATIVE REVIEW`) and play back via Sarvam Bulbul TTS (`bulbul:v4-flash`), with browser speech synthesis fallback when offline or in `DEMO_MODE=1`.
- **Guide, not a diagnosis**: always displays *"This is a guide, not a diagnosis. Please see a doctor."* Thresholds in `backend/config.py` are illustrative and should be verified against WHO / Indian health guidance.

## Folder Structure

```text
Health-checkin/
  docker-compose.yml
  .env.example
  backend/
    config.py
    main.py
    stt.py
    extract.py
    rules.py
    health_issues.py
    templates.py
    tts.py
    knowledge/
      health_categories.json   # 11 built-in health domains
      custom_alerts.json       # Add new/outbreak conditions here without editing code
    tests/
      test_rules.py
      test_pipeline.py
      test_api.py
  frontend/
    index.html
    nginx.conf
    Dockerfile
```

## Quick Start (Docker Desktop)

1. Copy `.env.example` to `.env` and set `SARVAM_API_KEY`.
2. Start Docker Desktop, then from `Health-checkin/`:

```powershell
docker compose up --build
```

3. Open <http://localhost:3000> (API docs at <http://localhost:8000/docs>).

## Running Tests Offline

No API key or network calls needed:

```powershell
python -m pytest backend/tests -v
```

Environment flags for local testing / demos:
- `DEMO_MODE=1`: serves cached check-in results with no Sarvam network calls.
- `MOCK_STT=1`, `MOCK_EXTRACT=1`, `MOCK_TTS=1`: run the audio endpoint offline using mock modules.

## Adding New Diseases or Outbreaks (Zero Code Changes)

Drop a new category object into `backend/knowledge/custom_alerts.json` (using `symptom_keywords` or `trigger_keywords`, `danger_symptoms`, `moderate_escalations`, and `doctor_questions`). `health_issues.py` checks file modification times and hot-reloads automatically on the next request.

## 2-Minute Hackathon Demo Script

1. **Step 1 — Speak or Trigger a Scenario**: Open <http://localhost:3000>, select **Telugu**, **Hindi**, or **English**, and tap the large calm mic button (or click a quick example / domain tester pill such as *Red Flag* or *Cardiac*).
2. **Step 2 — Calm Elder Reply**: Highlight the calm, 2-tip spoken reply played aloud to the elder — zero alarming colors, risk scores, or warning badges are ever shown to them.
3. **Step 3 — Family Summary & Transparency**: Open **"Under the Hood"** to inspect the raw transcript, strict JSON extraction, and deterministic Python rule trace, then click **"Copy for WhatsApp"** on the Family Summary Card to share the localized action plan and 2 doctor questions.
4. **Step 4 — Live Outbreak Extensibility & Backup**: Point out `backend/knowledge/custom_alerts.json` for zero-code-change outbreak hot-reloading, and `DEMO_MODE=1` as a zero-network backup toggle for live stage demos.
