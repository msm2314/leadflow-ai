# LeadFlow AI — Agentic Workflow Diagram

```mermaid
flowchart TD
    IG["Instagram Webhook<br/>(POST /api/leads/instagram)"] --> CAP["1. Capture Agent<br/>Normalize Payload"]
    WEB["Website Form Webhook<br/>(POST /api/leads/website)"] --> CAP

    CAP --> QUAL["2. Qualification Agent<br/>Gemini Structured Output / Offline Fallback"]
    QUAL -->|Transient Error / Bad JSON| RETRY{"Bounded Retries<br/>(Exponential Backoff)"}
    RETRY -->|Retry| QUAL
    RETRY -->|Exhausted| DEGRADED["Label: degraded_api_error<br/>(Low Confidence)"]
    DEGRADED --> VAL

    QUAL --> VAL["3. Validation & Guardrails<br/>Pydantic + Regex + Injection + Confidence"]
    VAL --> STORE["4. Deduplication & Storage Agent<br/>SQLite Transaction"]

    STORE --> DB[("SQLite Database<br/>leads, lead_events,<br/>scoring_history, action_logs,<br/>human_review_queue, workflow_logs")]

    STORE --> DUP_CHECK{"Duplicate<br/>source_event_id?"}
    DUP_CHECK -->|Yes| AUDIT["7. Audit & Log<br/>WorkflowExecutionLog"]

    DUP_CHECK -->|No| SCORE["5. Deterministic Scoring Agent<br/>Python Rubric (0-100)"]
    SCORE --> ROUTE{"6. Action Routing<br/>Suspicious / Conflict /<br/>Low Confidence?"}

    ROUTE -->|Yes| BLOCK["Block External Actions"]
    BLOCK --> REVIEW["Create Human Review Task<br/>(human_review_queue)"]
    REVIEW --> HUMAN["Human Reviewer<br/>Approve / Reject (X-Admin-Key)"]
    HUMAN --> AUDIT

    ROUTE -->|No - Hot >= 75| HOT["Simulated High-Priority Task +<br/>Sales Alert + Response Draft"]
    ROUTE -->|No - Warm 45-74| WARM["Simulated Follow-up Task +<br/>Missing Info Request Draft"]
    ROUTE -->|No - Cold < 45| COLD["Simulated Nurture Queue +<br/>Low-Priority Draft"]

    HOT --> AUDIT
    WARM --> AUDIT
    COLD --> AUDIT
```
