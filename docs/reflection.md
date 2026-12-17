# Engineering Reflection — LeadFlow AI

## Architectural Decisions
- **Separation of Extraction and Scoring**: Using the LLM strictly for structured attribute extraction (`LLMQualificationOutput`) while keeping numerical scoring 100% deterministic in Python (`app/agents/scoring.py`) prevents prompt-injected score manipulation and makes every score auditable.
- **LangGraph State Machine**: Modeling `capture → qualify → validate → store → score → act → audit` as explicit nodes with conditional routing after `store` cleanly handles duplicate webhook short-circuiting and centralized execution logging.
- **SQLite + Unique Constraints**: Enforcing `(source, source_event_id)` and `idempotency_key` uniqueness at the database layer guarantees idempotency even under repeated webhook deliveries.

## Technical Trade-offs
- **SQLite vs Postgres**: SQLite enables zero-infrastructure reproducibility for local evaluation and review, at the cost of single-writer concurrency limits in high-throughput production.
- **Offline Heuristic Fallback**: Providing a deterministic offline extractor allows full CI testing and offline evaluation without paid API keys, though live Gemini evaluation is still required to measure true LLM semantic accuracy.

## What Worked & Challenges
- **What Worked**: Defense-in-depth guardrails caught 100% of adversarial test cases, and running the evaluation harness early surfaced a real regex boundary bug (matching timeline numbers near the word "budget") and a false-positive confidence escalation issue on Cold leads.
- **Future Improvements**: Asynchronous background workers for webhook processing, live Gemini evaluation CI job with secret management, and configurable CRM webhook connectors.

---
*[CANDIDATE TO PERSONALIZE: Add your personal observations from running live Gemini tests, any UI/UX refinements you made, or lessons learned during your implementation.]*
