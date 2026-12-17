# LeadFlow AI — One-Page Scoring Rubric (`v1.0.0`)

## Business Context
Default context: **Digital Services Agency** (websites, web/mobile applications, e-commerce, UI/UX, SEO, and digital marketing).
All numerical scoring is **100% deterministic in Python** (`app/agents/scoring.py`). Customer messages cannot override or modify the rubric.

## Parameter Weights (Total = 100 Points)

| Parameter | Max Score | Deterministic Scoring Rules |
|---|---:|---|
| **Purchase Intent** | **30** | `high` = 30 · `medium` = 18 · `unclear` = 8 · `low` = 6 |
| **Budget Suitability** | **25** | `>= ₹50,000` (or equiv.) = 25 · `₹25,000–49,999` = 18 · `₹10,000–24,999` = 10 · `< ₹10,000` = 4 · `missing` = 6 |
| **Urgency (Timeline)** | **25** | `<= 7 days` = 25 · `8–14 days` = 20 · `15–30 days` = 15 · `31–60 days` = 8 · `> 60 days` = 4 · `missing` = 6 |
| **Requirement Fit** | **20** | `strong` = 20 · `moderate` = 13 · `unknown` = 6 · `weak` = 4 |

*(Currency normalization converts USD×85, EUR×92, GBP×108 to INR equivalents before applying budget tiers.)*

## Classification Thresholds (Configurable)
- **Hot (`75–100`)**: Immediate high-priority sales task, sales alert, and personalized response draft.
- **Warm (`45–74`)**: Follow-up task and structured draft requesting missing qualification details.
- **Cold (`0–44`)**: Low-priority nurture queue addition and non-intrusive response draft.

## Missing Information, Confidence & Escalation Rules
1. **Missing Information**: Missing `budget` (6/25) or `timeline_days` (6/25) receives neutral-low baseline points rather than 0, allowing leads with strong intent and fit to reach **Warm** and trigger a follow-up request.
2. **Confidence Escalation**: Model-reported `extraction_confidence` is treated as an uncalibrated indicator. If `< 0.55` (configurable), automatic actions are blocked and the lead is routed to **Human Review**.
3. **Guardrail & Conflict Override**: Any prompt injection attempt, invalid contact field rejection, API degradation, or cross-source identity conflict blocks automated actions regardless of score.

## Example Calculations
- **Hot Example** (`high` intent=30, `₹75,000` budget=25, `7 days`=25, `strong` fit=20) → **100/100 (Hot)**.
- **Warm Example** (`medium` intent=18, `missing` budget=6, `missing` timeline=6, `strong` fit=20) → **50/100 (Warm)**.
- **Cold Example** (`low` intent=6, `₹3,000` budget=4, `365 days`=4, `weak` fit=4) → **18/100 (Cold)**.
