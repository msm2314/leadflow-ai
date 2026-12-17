# LeadFlow AI — System Architecture

## Overview
LeadFlow AI is a modular, event-driven agentic lead automation platform built with **FastAPI**, **LangGraph**, **Google Gemini (`google-genai`)**, **SQLAlchemy + SQLite**, and **Streamlit**.

## Architectural Layers
1. **API & Ingestion Layer (`app/main.py`, `app/routes/`)**
   - Exposes separate webhook endpoints for Instagram (`/api/leads/instagram`) and Website (`/api/leads/website`) payloads, plus REST endpoints for leads, scoring history, actions, human reviews, analytics, workflow logs, and health/readiness probes.
   - Enforces request validation via Pydantic v2, centralized exception handling, and `X-Admin-Key` access control on review decision endpoints.

2. **LangGraph Orchestration Layer (`app/workflow.py`, `app/state.py`)**
   - Executes a deterministic state machine (`LeadWorkflowState`) across 7 nodes:
     `capture → qualify → validate → store → score → act → audit`.
   - Conditional routing after `store` short-circuits duplicate webhook events directly to `audit`, preventing redundant scoring and duplicate actions.
   - Records per-run stage progress, latency, retries, and errors in `workflow_execution_logs`.

3. **Agent Layer (`app/agents/`)**
   - **Capture Agent (`capture.py`)**: Normalizes source-specific payloads into `NormalizedCaptureData`.
   - **Qualification Agent (`qualification.py`)**: Calls `LLMService` with versioned prompts and structured JSON output, then validates/normalizes emails, phones, currencies, and timelines.
   - **Storage & Deduplication Agent (`storage.py`, `services/deduplication.py`)**: Checks webhook idempotency (`source + source_event_id`) and cross-source identity (`email`, `phone`, `instagram_username`), merges safely without overwriting verified data, and flags identity conflicts.
   - **Scoring Agent (`scoring.py`)**: Computes a 0–100 deterministic score (`Hot >= 75`, `Warm 45–74`, `Cold < 45`) and persists `ScoringHistory`.
   - **Action Agent (`action.py`)**: Routes escalated/suspicious/conflicting leads to `human_review_queue` while blocking external actions; routes clean leads to simulated tasks and drafts with `idempotency_key` protection.

4. **Reliability & Security Services (`app/services/`, `app/utils/`)**
   - **Defense-in-Depth Guardrails (`guardrails.py`)**: Combines regex/structural injection detection, LLM suspicious indicators, input length limits, and confidence-based escalation.
   - **LLM Resilience (`llm_service.py`)**: Bounded exponential-backoff retries, timeouts, malformed JSON handling, and clearly labeled `degraded_api_error` / `offline_heuristic` modes.
   - **PII Log Masking (`logging_utils.py`)**: Redacts emails, phone numbers, and API keys from application logs.

5. **Presentation Layer (`dashboard.py`)**
   - Multi-page Streamlit CRM dashboard backed by live SQLite queries and real evaluation artifacts.
