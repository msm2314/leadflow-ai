[![LeadFlow AI — From first enquiry to next action](docs/leadflow-banner.svg)](https://leadflow-prewise.vercel.app)

<p align="center">
  <a href="https://leadflow-prewise.vercel.app"><img src="https://img.shields.io/badge/Open_live_demo-08765F?style=for-the-badge&amp;logo=vercel&amp;logoColor=white" alt="Open live demo"></a>
  <a href="docs/evaluation_report.md"><img src="https://img.shields.io/badge/Evaluation_report-17354B?style=for-the-badge" alt="Evaluation report"></a>
  <a href="docs/architecture.md"><img src="https://img.shields.io/badge/Architecture-17354B?style=for-the-badge" alt="Architecture"></a>
</p>

# LeadFlow AI

LeadFlow turns Instagram messages and website enquiries into a prioritized sales queue. Each lead gets an explanation of its score, a suggested next action and an audit trail. Uncertain or sensitive requests go to a human reviewer.

**[Try the demo](https://leadflow-prewise.vercel.app)** · [Run locally](#installation--setup) · [Explore the workflow](docs/workflow_diagram.md) · [Read the product brief](docs/PRD.md)

## Try it in a minute

Open the demo, pick a sample and select **Process lead**.

| Sample | What to look for |
| --- | --- |
| **Hot** | Inspect the 100-point breakdown and choose a simulated Google Meet slot. |
| **Warm** | See how the follow-up requests the missing budget. |
| **Cold** | Check why browsing alone leads to low-priority nurture. |
| **Attack** | Inspect the blocked message and review decision. |

Select **Replay last webhook** to check that the same event cannot send a second message.

> The [Vercel sandbox](https://leadflow-prewise.vercel.app) is a separate browser-based adaptation with offline scoring and local history. Use synthetic data only. Meetings and messages are simulated. The repository below runs FastAPI and Streamlit locally with optional Gemini extraction.

## Offline benchmark

| Classification accuracy | Hot lead recall | Macro F1 | Action routing |
| ---: | ---: | ---: | ---: |
| **93.33%** | **100%** | **93.32%** | **89.36%** |

The [repository benchmark](docs/evaluation_report.md) covers [47 synthetic cases](evaluation/synthetic_leads.json), including 30 labeled classification examples. These figures measure the offline implementation. Live Gemini performance remains unverified.

## How it works

```mermaid
flowchart TD
    IG[Instagram] --> C[Capture]
    W[Website] --> C
    C --> Q[Extract and validate fields]
    Q --> D{Check identity and safety}
    D -->|Replay| L[Audit log]
    D -->|Conflict or uncertainty| H[Human review]
    D -->|Eligible| S[Save and score]
    S -->|Hot| P[Sales consultation]
    S -->|Warm| F[Follow-up]
    S -->|Cold| N[Nurture]
    H --> L
    P --> L
    F --> L
    N --> L
```

| Layer | Implementation |
| --- | --- |
| Capture | FastAPI webhooks and Pydantic request validation |
| Qualification | LangGraph, optional Gemini structured output and [versioned prompts](prompts/CHANGELOG.md) |
| CRM | SQLAlchemy and SQLite with normalized contact matching and event deduplication |
| Decisions | [Python scoring rules](docs/scoring_rubric.md) · Hot ≥ 75 · Warm 45–74 · Cold < 45 |
| Operations | Streamlit dashboard, simulated actions and human review |
| Verification | [Pytest suite](tests/) and [evaluation harness](evaluation/evaluate.py) |

## Installation & Setup

```bash
git clone https://github.com/msm2314/leadflow-ai.git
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
  -H "X-Admin-Key: $ADMIN_API_KEY" \
  -d '{"reviewer": "ops_lead", "notes": "Verified legitimate enquiry"}'
```

## Testing & Evaluation Commands

Run automated Pytest suite (unit and integration tests, no API key required):
```bash
pytest -v
```

Run evaluation harness on 47 synthetic leads (`v1` vs `v2`):
```bash
# Offline deterministic evaluation
python evaluation/evaluate.py --mode offline

# Live Gemini evaluation (requires GEMINI_API_KEY in .env)
python evaluation/evaluate.py --mode live
```

## AI assistance

AI coding assistants helped with implementation, test generation, documentation and the hosted demo. The [evaluation report](docs/evaluation_report.md) describes the test conditions and known failures.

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

## Project resources

| Product | Engineering | Evaluation |
| --- | --- | --- |
| [Product requirements](docs/PRD.md) | [Architecture](docs/architecture.md) | [Results and failure analysis](docs/evaluation_report.md) |
| [Demo walkthrough](docs/demo_script.md) | [Workflow diagram](docs/workflow_diagram.md) | [Scoring rubric](docs/scoring_rubric.md) |
| [Live sandbox](https://leadflow-prewise.vercel.app) | [Prompt history](prompts/CHANGELOG.md) | [Engineering reflection](docs/reflection.md) |

---

**Shreyas Mahajan** · [GitHub](https://github.com/msm2314) · [LinkedIn](https://www.linkedin.com/in/shreyas-mahajan-0135372b0) · [Report an issue](https://github.com/msm2314/leadflow-ai/issues/new)
