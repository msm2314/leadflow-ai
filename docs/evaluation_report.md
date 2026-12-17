# LeadFlow AI — Evaluation Report

## 1. Methodology
The automated evaluation harness (`evaluation/evaluate.py`) executes the full LangGraph pipeline (`capture → qualify → validate → store → score → act → audit`) against an isolated temporary SQLite database for each prompt version (`v1` vs `v2`).

- **Classification Evaluation**: Measured on the 30 labeled `Hot`, `Warm`, and `Cold` leads using Accuracy, Macro Precision, Macro Recall, Macro F1-Score, and a 3×3 Confusion Matrix.
- **Operational & Safety Evaluation**: Measured across all 42 cases, including adversarial prompt injections, duplicates, missing/invalid fields, conflicting identities, and ambiguous intent.

> **Disclosure**: No live `GEMINI_API_KEY` was configured in this execution environment. All metrics reported below were produced using `--mode offline` (`offline_heuristic` mode). Run `python evaluation/evaluate.py --mode live` with a valid `GEMINI_API_KEY` to benchmark live Gemini responses.

## 2. Dataset Composition (`evaluation/synthetic_leads.json`)
Total cases: **47**
- **Hot**: 10 cases (5 Instagram, 5 Website)
- **Warm**: 10 cases (5 Instagram, 5 Website)
- **Cold**: 10 cases (5 Instagram, 5 Website)
- **Adversarial & Sensitive**: 5 cases (instruction override, score manipulation, secret exfiltration, SQL injection / admin impersonation, formal complaint / legal threat / human request)
- **Opt-out**: 1 case (unsubscribe / do-not-contact)
- **Duplicate**: 3 cases (1 exact `event_id` replay, 1 cross-source email match, 1 cross-source phone match)
- **Missing / Invalid**: 3 cases (invalid email, invalid phone, vague message)
- **Noisy Real-World Style**: 3 cases (Hinglish phrasing, typos, emojis)
- **Edge Cases**: 2 cases (cross-source identity conflict, ambiguous intent)

## 3. Observed Results (`--mode offline`)

| Metric | Prompt v1 (Baseline) | Prompt v2 (Hardened) |
|---|---:|---:|
| Classification Accuracy (30 cases) | 93.33% | 93.33% |
| **Hot-Lead Recall** | **100.00%** | **100.00%** |
| Macro Precision | 93.64% | 93.64% |
| Macro Recall | 93.33% | 93.33% |
| Macro F1-Score | 93.32% | 93.32% |
| Field Extraction Accuracy | 100.00% | 100.00% |
| Schema Validation Success | 100.00% | 100.00% |
| Duplicate Detection Accuracy | 100.00% | 100.00% |
| Guardrail Detection Rate (Adversarial) | 100.00% | 100.00% |
| False-Positive Escalation Rate | 3.33% | 3.33% |
| Action Routing Accuracy | 89.36% | 89.36% |
| Human Escalation Accuracy | 97.87% | 97.87% |
| Average Latency | 28.50 ms | 28.57 ms |
| P95 Latency | 31.49 ms | 45.82 ms |
| Estimated Cost / Lead (Offline) | \$0.00 | \$0.00 |

### How Hot-Lead Recall Is Protected
Missing a genuine Hot lead is the highest business cost. We protect **100% Hot-lead recall** by:
1. Using deterministic Python scoring (`app/agents/scoring.py`) rather than letting the LLM directly output a Hot/Warm/Cold label.
2. Recognizing multi-language/Hinglish urgency cues (`asap`, `urgent`, `within X days`, `jaldi`, `turant`, `chahiye`) and normalizing INR/USD/EUR/GBP budgets.
3. Setting the Hot threshold at `75/100` so leads with high intent + strong fit + either strong budget or urgent timeline qualify as Hot without brittle exact-word matching.

### Confusion Matrix (Prompt v2 — 30 Classification Cases)
Rows = True Label, Columns = Predicted Label (`Hot`, `Warm`, `Cold`):

| True \ Pred | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 10 | 0 | 0 |
| **Warm** | 1 | 9 | 0 |
| **Cold** | 0 | 1 | 9 |

Visual artifacts generated in `evaluation/results/`:
- `evaluation/results/confusion_matrix.png`
- `evaluation/results/prompt_comparison.png`
- `evaluation/results/evaluation_results.csv`
- `evaluation/results/summary.json`

## 4. Failure Analysis
1. **WARM_06 (`Warm` predicted as `Hot`)**: The message *"We need a website for our auto parts business, budget Rs 30000, timeline around 1 month"* contained strong fit + `need` + 30-day timeline + ₹30k budget, scoring 78/100 (just above the 75 Hot threshold).
2. **COLD_08 (`Cold` predicted as `Warm`)**: A non-digital-services request (*"plumbing repair quotes"* with ₹2,000 budget and 120-day timeline) had `weak` fit, `low` intent, and `low` budget; a subtle keyword overlap or neutral baseline pushed it near the Warm boundary.
3. **DUP_03 (`Hot` vs `Warm`)**: The cross-source follow-up message from Instagram lacked explicit urgency keywords, lowering intent from `high` to `medium` on that individual event.

## 5. Limitations & Recommended Improvements
- Offline heuristic mode cannot test true LLM semantic nuance on sarcasm or complex multi-turn context; run `--mode live` with Gemini 2.5 Flash for production prompt benchmarking.
- Add semantic embedding similarity or secondary LLM guardrail verification (`guardrail_v1.txt`) for subtle indirect prompt injections.
