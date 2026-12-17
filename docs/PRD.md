# Mini Product Requirements Document (PRD) — LeadFlow AI

## 1. Problem Statement
Growing digital service agencies receive inbound enquiries across fragmented channels (Instagram DMs, website contact forms). Manual triage is slow, inconsistent, and error-prone: high-intent leads wait hours for a response, duplicate enquiries across channels create CRM clutter, and unvalidated or adversarial inputs risk corrupting downstream workflows.

## 2. Target Users
- **Sales Development Representatives (SDRs)**: Need prioritized Hot/Warm/Cold leads with clear scoring explanations and ready-to-review response drafts.
- **Operations / Trust & Safety Reviewers**: Need a human-in-the-loop queue to inspect suspicious messages, low-confidence extractions, and conflicting contact identities.
- **Engineering / AI Ops Teams**: Need observable LangGraph execution traces, versioned prompts, and automated evaluation benchmarks.

## 3. Product Objectives
1. Unify multi-channel lead capture into a single schema-validated pipeline.
2. Separate AI attribute extraction (Gemini) from deterministic business scoring (Python rules).
3. Eliminate duplicate records and protect against prompt injection and malformed outputs.
4. Provide full auditability via SQLite persistence and a real-time Streamlit dashboard.

## 4. User Stories
- *As an SDR*, I want Hot leads to automatically generate a high-priority task and personalized draft so I can respond within minutes.
- *As an Ops Reviewer*, I want suspicious or conflicting leads blocked from automated outreach and surfaced in a review queue with escalation reasons.
- *As an AI Engineer*, I want to compare prompt versions (`v1` vs `v2`) on a labeled synthetic dataset with confusion matrices and latency metrics.

## 5. Functional Requirements
- **FR1**: Ingest Instagram and Website webhooks via separate FastAPI endpoints.
- **FR2**: Extract structured lead attributes using Gemini structured output with Pydantic validation and zero hallucination of missing values.
- **FR3**: Deduplicate by `source_event_id` (idempotency) and cross-source `email`, `phone`, `instagram_username`.
- **FR4**: Score leads deterministically (0–100) into Hot (`>=75`), Warm (`45–74`), Cold (`<45`).
- **FR5**: Route actions safely using simulated executors and idempotency keys; block external actions on flagged leads.
- **FR6**: Provide human approve/reject endpoints protected by `X-Admin-Key`.

## 6. Non-Functional Requirements
- **Reliability**: Bounded retries with exponential backoff, timeout handling, and labeled degraded mode on API failure.
- **Security**: No hardcoded secrets, PII masking in logs, input length limits, parameterized SQLAlchemy queries.
- **Observability**: Persistent workflow execution logs and Streamlit CRM dashboard backed by live DB queries.

## 7. Success Metrics
- Classification accuracy `>= 90%` on Hot/Warm/Cold benchmark.
- `100%` schema validation success and `100%` adversarial guardrail detection rate.
- `0` duplicate actions created on repeated webhook deliveries.

## 8. Scope & Exclusions
- **In Scope**: Simulated webhook ingestion, Gemini + offline fallback extraction, SQLite persistence, deterministic scoring, simulated action drafts, Streamlit dashboard, automated evaluation.
- **Out of Scope**: Live Meta/Instagram OAuth webhooks, real SMTP/WhatsApp outbound sending, multi-tenant RBAC.

## 9. Risks & Assumptions
- Assumes a fictional digital services agency context for budget/fit thresholds.
- Assumes `GEMINI_API_KEY` may be unavailable in offline CI environments; offline heuristic fallback is provided and explicitly labeled.

## 10. Acceptance Criteria
All 24 Pytest tests pass, evaluation harness runs cleanly on `>= 40` synthetic leads, dashboard renders real DB state, and no secrets are committed to Git.
