# LeadFlow AI

End-to-end agentic AI lead automation platform built with **FastAPI**, **LangGraph**, **Google Gemini (`google-genai`)**, **SQLite + SQLAlchemy**, and **Streamlit**.

## Problem Statement
Digital service agencies receive inbound enquiries across multiple channels (Instagram DMs, website forms). Manual triage is slow, duplicates clutter CRMs, and unvalidated or adversarial inputs risk corrupting automated workflows. LeadFlow AI automates capture, structured qualification, deduplication, deterministic scoring, safe action routing, and human-in-the-loop review.

## Key Features
- **Multi-Source Capture**: Separate FastAPI webhook endpoints for Instagram (`/api/leads/instagram`) and Website (`/api/leads/website`) payloads normalized into a unified schema.
- **LangGraph Orchestration**: Explicit `LeadWorkflowState` state machine executing `Capture → Qualify → Validate → Store → Score → Act → Audit` with conditional duplicate short-circuiting and persistent execution traces.
- **Structured Gemini Qualification**: Uses `google-genai` structured JSON output with Pydantic v2 validation, versioned prompts (`v1`, `v2`), bounded retries with exponential backoff, and a clearly labeled offline/degraded fallback.
- **Cross-Source Deduplication**: Enforces `(source, source_event_id)` webhook idempotency, matches leads across channels via normalized email/phone/username without overwriting verified data, and routes identity conflicts to human review.
- **Deterministic Scoring Engine**: 0–100 Python rubric (`Hot >= 75`, `Warm 45–74`, `Cold < 45`) isolated from customer prompt manipulation.
- **Defense-in-Depth Guardrails**: Detects prompt injection, score overrides, secret exfiltration, SQL injection, invalid contact fields, and low confidence; blocks external actions and routes to `human_review_queue`.
- **Streamlit CRM Dashboard**: 6-page live operational dashboard backed by SQLite and real evaluation artifacts.

## Technology Stack
Python 3.11+ · FastAPI · LangGraph · Google Gen AI SDK (`google-genai`) · Pydantic v2 · SQLAlchemy · SQLite · Streamlit · Pandas · NumPy · Scikit-learn · Matplotlib · Pytest · HTTPX · Docker

## Architecture Diagram

```mermaid
flowchart LR
    IG["Instagram Webhook"] --> CAP["Capture Agent"]
    WEB["Website Webhook"] --> CAP
    CAP --> QUAL["Qualification Agent (Gemini / Fallback)"]
    QUAL --> VAL["Guardrails & Validation"]
    VAL --> STORE["Deduplication & SQLite"]
    STORE -->|Duplicate Event| AUDIT["Audit Log"]
    STORE -->|New / Enriched| SCORE["Deterministic Scoring"]
    SCORE -->|Flagged / Conflict| REV["Human Review Queue"]
    SCORE -->|Hot / Warm / Cold| ACT["Simulated Action Executor"]
    REV --> AUDIT
    ACT --> AUDIT
```

See [docs/workflow_diagram.md](docs/workflow_diagram.md) and [docs/architecture.md](docs/architecture.md) for full details.

## Installation & Setup

```bash
git clone <your-repo-url>
cd leadflow-ai
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Environment Variables (`.env`)
- `GEMINI_API_KEY`: Your Google Gemini API key (leave blank or set `LLM_MODE=offline` for offline deterministic mode).
- `LLM_MODE`: `auto` (uses Gemini if key is set, else offline), `live`, or `offline`.
- `QUALIFICATION_PROMPT_VERSION`: `v1` or `v2` (default `v2`).
- `ADMIN_API_KEY`: Secret key required in `X-Admin-Key` header for `/api/reviews/{id}/approve` and `/reject`.

### Database Setup
SQLite tables are automatically initialized on FastAPI or Streamlit startup (`init_db()`).

## Running the Application

Start FastAPI backend:
```bash
uvicorn app.main:app --reload --port 8000
```
Swagger UI is available at `http://localhost:8000/docs`.

Start Streamlit dashboard (in a second terminal):
```bash
streamlit run dashboard.py --server.port 8501
```

Or run both with Docker Compose:
```bash
docker compose up --build
```

## API Examples

Ingest an Instagram lead:
```bash
curl -X POST http://localhost:8000/api/leads/instagram \
  -H "Content-Type: application/json" \
  -d @examples/hot_lead_ig.json
```

Ingest a Website lead:
```bash
curl -X POST http://localhost:8000/api/leads/website \
  -H "Content-Type: application/json" \
  -d @examples/warm_lead_web.json
```

Approve a pending human review:
```bash
curl -X POST http://localhost:8000/api/reviews/<review_id>/approve \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: leadflow-admin-secret-change-me" \
  -d '{"reviewer": "ops_lead", "notes": "Verified legitimate enquiry"}'
```

## Testing & Evaluation Commands

Run automated Pytest suite (24 unit & integration tests, no API key required):
```bash
pytest -v
```

Run evaluation harness on 42 synthetic leads (`v1` vs `v2`):
```bash
# Offline deterministic evaluation
python evaluation/evaluate.py --mode offline

# Live Gemini evaluation (requires GEMINI_API_KEY in .env)
python evaluation/evaluate.py --mode live
```

## Actual Evaluation Results (`--mode offline`, 47 synthetic cases)
- **Classification Accuracy (30 Hot/Warm/Cold cases)**: `93.33%` (Macro F1: `93.32%`, **Hot-Lead Recall: `100.00%`**)
- **Field Extraction Accuracy**: `100.00%`
- **Schema Validation Success Rate**: `100.00%`
- **Duplicate Detection Accuracy**: `100.00%`
- **Adversarial Guardrail Detection Rate**: `100.00%` (False-Positive Rate: `3.33%`)
- **Action Routing Accuracy**: `89.36%` | **Human Escalation Accuracy**: `97.87%`
- **Estimated Cost / Lead**: `\$0.00` (offline mode; `~\$0.00025` est. per lead with Gemini 2.5 Flash)

See [docs/evaluation_report.md](docs/evaluation_report.md) for the full confusion matrix, Hot-lead recall protection, and failure analysis.

## AI Coding Assistant Disclosure
This project was built with assistance from an AI coding assistant for boilerplate scaffolding, test generation, and documentation structuring. All architectural decisions, state-machine transition rules, scoring thresholds, and guardrail policies were verified through automated Pytest tests (27/27 passing) and the 47-case evaluation harness.

## Security Considerations
- API keys are loaded from `.env` (excluded via `.gitignore`), never hardcoded.
- Customer messages are isolated inside `<UNTRUSTED_CUSTOMER_DATA>` delimiters and inspected by multi-layer guardrails.
- Emails, phone numbers, and API keys are masked in application logs.
- All database operations use parameterized SQLAlchemy queries.
- Review approval/rejection endpoints require `X-Admin-Key` authentication.
- External actions are strictly simulated (`is_simulated=True`); no real emails or messages are sent.

## Known Limitations & Future Improvements
- **Limitations**: Offline heuristic mode is a deterministic fallback and does not capture full LLM semantic nuance; SQLite is single-writer.
- **Future Improvements**: Live webhook signature verification (Meta/Instagram), async task queue (Celery/ARQ), PostgreSQL migration for multi-worker scaling, and live Gemini evaluation in CI.

## Documentation Index
- [Architecture](docs/architecture.md)
- [Workflow Diagram](docs/workflow_diagram.md)
- [Scoring Rubric](docs/scoring_rubric.md)
- [Mini PRD](docs/PRD.md)
- [Evaluation Report](docs/evaluation_report.md)
- [Reflection](docs/reflection.md)
- [Demo Script](docs/demo_script.md)
