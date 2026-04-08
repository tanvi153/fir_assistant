# 🚔 FIR Assistant — AI-Powered Voice-First FIR System

An end-to-end AI system that lets Indian citizens file First Information Reports (FIRs) via **WhatsApp voice notes or text**, in **Hindi, English, or Hinglish** — automatically generating structured FIR drafts with IPC/BNS legal section mapping.

---

## Architecture Overview

```
User (WhatsApp)
     │  voice note / text
     ▼
Twilio WhatsApp API
     │  POST (form-encoded)
     ▼
FastAPI Webhook  (/webhook/whatsapp)
     │
     ├─── [Audio?] ──► OpenAI Whisper ──► Transcribed Text
     │
     ├─────────────► GPT-4o NLP Extractor
     │                   └─► Structured FIR Fields
     │                   └─► IPC / BNS Section Mapping
     │
     ├─── [Location?] ──► Google Maps Places API ──► Nearest Police Station
     │
     ├─────────────► PostgreSQL (via SQLAlchemy + Alembic)
     │                   └─► complaints table
     │                   └─► firs table
     │                   └─► conversations table
     │
     └─────────────► Twilio WhatsApp API ──► User (FIR Draft)
```

---

## Project Structure

```
fir_assistant/
├── app/
│   ├── api/
│   │   ├── endpoints/
│   │   │   ├── webhook.py      # Twilio WhatsApp webhook
│   │   │   ├── fir.py          # REST API for FIR CRUD
│   │   │   └── health.py       # Liveness / readiness probes
│   │   └── router.py
│   ├── core/
│   │   ├── config.py           # Pydantic BaseSettings
│   │   └── logging.py
│   ├── db/
│   │   ├── base.py             # DeclarativeBase + model imports
│   │   └── session.py          # Async engine + session factory
│   ├── models/
│   │   ├── complaint.py        # Raw incoming complaint ORM
│   │   ├── fir.py              # Structured FIR ORM
│   │   └── conversation.py     # Multi-turn session ORM
│   ├── schemas/
│   │   ├── fir.py              # Pydantic request/response schemas
│   │   └── webhook.py          # Twilio payload schema
│   ├── services/
│   │   ├── speech_to_text.py   # OpenAI Whisper integration
│   │   ├── fir_extractor.py    # GPT-4o extraction + IPC/BNS mapping
│   │   ├── fir_service.py      # Orchestration pipeline
│   │   ├── location.py         # Google Maps nearest police station
│   │   └── whatsapp.py         # Twilio send-message helpers
│   └── main.py                 # FastAPI app factory
├── alembic/
│   ├── env.py                  # Async Alembic environment
│   └── versions/
│       └── 20240715_0001_initial_schema.py
├── tests/
│   ├── test_fir_extractor.py
│   └── test_webhook.py
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── alembic.ini
└── .env.example
```

---

## Quick Start

### 1. Prerequisites
- Python 3.12+
- Docker & Docker Compose
- Twilio account with WhatsApp sandbox enabled
- OpenAI API key (Whisper + GPT-4o)
- Google Maps API key (optional, for station lookup)

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your real API keys
```

### 3. Start with Docker Compose (recommended)

```bash
docker-compose up --build
```

This will:
- Start PostgreSQL
- Run Alembic migrations (`alembic upgrade head`)
- Start FastAPI on port 8000 with hot-reload

### 4. Manual Setup (without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate       # Linux/Mac
# venv\Scripts\activate        # Windows

# Install dependencies
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Start server
uvicorn app.main:app --reload --port 8000
```

### 5. Expose via ngrok (for Twilio webhook)

```bash
ngrok http 8000
# Copy the https URL, e.g. https://abc123.ngrok.io
```

Set your Twilio WhatsApp sandbox webhook URL to:
```
https://abc123.ngrok.io/webhook/whatsapp
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Liveness check |
| `GET` | `/health/ready` | Readiness + DB check |
| `POST` | `/webhook/whatsapp` | Twilio WhatsApp webhook |
| `POST` | `/api/v1/fir/generate` | Generate FIR from text (no WhatsApp) |
| `GET` | `/api/v1/fir/{id}` | Get a specific FIR |
| `GET` | `/api/v1/fir?phone=+91...` | List FIRs for a phone number |
| `GET` | `/api/v1/fir/{id}/legal-sections` | Get IPC/BNS sections for a FIR |

Interactive docs: http://localhost:8000/docs

---

## Sample FIR JSON Output

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "incident_type": "Theft",
  "incident_date": "15 July 2024",
  "incident_time": "10:30 PM",
  "incident_location": "Near Connaught Place, New Delhi",
  "incident_description": "Complainant's mobile phone was snatched by two men on a motorcycle.",
  "suspect_description": "Two men, one in red shirt, on black Honda motorcycle",
  "ipc_sections": [
    {
      "section_number": "379",
      "act": "IPC",
      "description": "Theft",
      "relevance": "Mobile phone snatched from complainant"
    },
    {
      "section_number": "356",
      "act": "IPC",
      "description": "Assault or criminal force in attempt to commit theft of property",
      "relevance": "Snatching with force"
    }
  ],
  "bns_sections": [
    {
      "section_number": "303",
      "act": "BNS",
      "description": "Theft",
      "relevance": "BNS 2023 equivalent of IPC 379"
    }
  ],
  "nearest_police_station": "Connaught Place Police Station",
  "police_station_address": "Barakhamba Road, New Delhi",
  "police_station_phone": "011-23341234",
  "confidence_score": 0.85,
  "missing_fields": ["complainant_address"]
}
```

---

## Database Migrations

```bash
# Create a new migration after model changes
alembic revision --autogenerate -m "add_field_xyz"

# Apply all pending migrations
alembic upgrade head

# Roll back one migration
alembic downgrade -1

# View migration history
alembic history
```

---

## Running Tests

```bash
pytest tests/ -v
```

---

## Multilingual Support

The system supports:
- **English** — full NLP accuracy
- **Hindi** — Whisper transcribes Devanagari; GPT-4o extracts in Hindi
- **Hinglish** — Roman-script Hindi mixed with English

The `language_of_complaint` field tracks the detected language per FIR.

---

## Security Notes

1. **Twilio signature validation** is enabled in staging/production (`APP_ENV != development`)
2. The `APP_SECRET_KEY` should be a long random string in production
3. API docs (`/docs`, `/redoc`) are disabled in production
4. Run as non-root user in Docker (see Dockerfile)
5. Never commit `.env` — only `.env.example` is tracked

---

## IPC / BNS Section Coverage

Rule-based fallback covers: Theft, Robbery, Assault, Murder, Fraud, Kidnapping, Rape, Harassment, Cybercrime.
LLM-based mapping covers all other crimes dynamically.

The **Bharatiya Nyaya Sanhita (BNS) 2023** replaced the Indian Penal Code (IPC) from July 2024.
This system maps both IPC and BNS sections for transitional compatibility.
