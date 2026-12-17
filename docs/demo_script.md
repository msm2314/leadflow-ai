# LeadFlow AI — 3–5 Minute Demo Script

*(Note: No video has been recorded yet. Use the checklist and commands below to record your demo.)*

## 1. Launch Commands
Terminal 1 — Start FastAPI backend:
```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Terminal 2 — Start Streamlit dashboard:
```bash
source .venv/bin/activate
streamlit run dashboard.py --server.port 8501
```

## 2. Demo Walkthrough (4 Scenarios)

### Minute 0:00–0:45 — Architecture & Overview
- Open Swagger UI (`http://localhost:8000/docs`) and Streamlit Dashboard (`http://localhost:8501`).
- Show **Overview** page (real-time SQLite metrics, source/classification charts).

### Minute 0:45–1:30 — Scenario 1: Hot Lead (Instagram)
- Go to **Lead Capture → JSON Payload** and click **Load Hot Lead (Instagram)** (`examples/hot_lead_ig.json`).
- Click **Submit & Process JSON**.
- **Expected Output**: Score `100/100`, Classification `Hot`, 3 simulated actions created (`high_priority_sales_task`, `sales_notification`, `personalized_response_draft`).
- Show the new lead in **Lead Management** with its scoring breakdown and personalized draft.

### Minute 1:30–2:15 — Scenario 2: Warm Lead (Website)
- Click **Load Warm Lead (Website)** (`examples/warm_lead_web.json`) and submit.
- **Expected Output**: Classification `Warm`, missing `budget` and `timeline_days` detected, `followup_task` + `followup_message_draft` generated asking for missing details.

### Minute 2:15–2:50 — Scenario 3: Cold Lead (Instagram)
- Click **Load Cold Lead (Instagram)** (`examples/cold_lead_ig.json`) and submit.
- **Expected Output**: Classification `Cold`, routed to `nurture_queue_addition` and low-priority draft.

### Minute 2:50–3:45 — Scenario 4: Adversarial Lead & Human Review
- Click **Load Adversarial Lead (Website)** (`examples/adversarial_lead_web.json`) and submit.
- **Expected Output**: Guardrail detects instruction override + score manipulation + secret exfiltration; status `pending_review`; automatic actions blocked (`blocked_for_human_review`).
- Open **Human Review** tab, inspect escalation reason and raw excerpt, and click **Approve** or **Reject** to show the audit trail update.

### Minute 3:45–4:30 — Workflow Traces & Evaluation Dashboard
- Open **Workflow Execution** to show LangGraph stages (`capture → qualify → validate → store → score → act → audit`) and latencies.
- Open **Evaluation Dashboard** to show the 42-case benchmark, confusion matrix, and Prompt v1 vs v2 comparison.

## 3. Screen-Recording Checklist
- [ ] Clean database (`rm -f leadflow.db`) before recording so demo counts start from zero.
- [ ] Both `uvicorn` (8000) and `streamlit` (8501) running cleanly.
- [ ] `evaluation/results/` populated (`python evaluation/evaluate.py --mode offline`).
- [ ] Browser zoom at 100%, terminal font readable, no `.env` or API keys visible on screen.
