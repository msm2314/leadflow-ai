# Prompt Pack Changelog

## Qualification Prompts

### `qualification_v1.txt` (Baseline)
- **Purpose**: Basic structured extraction from unstructured customer enquiries.
- **Expected Inputs**: `{untrusted_input}` string containing normalized lead metadata and message.
- **Expected Outputs**: JSON matching `LLMQualificationOutput` schema.
- **Known Limitations**:
  - Weak isolation of untrusted customer text (susceptible to instruction override).
  - No explicit rules for currency/timeline normalization or `supporting_evidence` grounding.
  - Often overconfident on ambiguous inputs.

### `qualification_v2.txt` (Hardened & Grounded)
- **Purpose**: Production-grade structured extraction with prompt injection resistance, ambiguity handling, and evidence grounding.
- **Expected Inputs**: `{untrusted_input}` wrapped in `<UNTRUSTED_CUSTOMER_DATA>` delimiters.
- **Expected Outputs**: Strict JSON matching `LLMQualificationOutput` schema with `supporting_evidence` quotes and `suspicious_input_indicators`.
- **Key Improvements over v1**:
  - Explicit XML-style untrusted data boundary and anti-injection policy.
  - Concrete normalization rules for `budget`, `currency`, and `timeline_days`.
  - Clear definitions for `purchase_intent` (`high`, `medium`, `low`, `unclear`) and `requirement_fit`.
  - Grounded `supporting_evidence` field to reduce hallucinations.
- **Known Limitations**:
  - Still relies on model-reported `extraction_confidence` as an uncalibrated indicator; deterministic Python guardrails and scoring must enforce final thresholds.

## Follow-up Prompts

### `followup_v1.txt` (Baseline)
- **Purpose**: Generate a brief follow-up draft.
- **Known Limitations**: Minimal guidance on Hot/Warm/Cold differentiation or avoiding unapproved commitments.

### `followup_v2.txt` (Policy-Aligned)
- **Purpose**: Generate classification-specific simulated response drafts without making unapproved promises.
- **Key Improvements over v1**: Explicit tone and content rules per classification (`Hot`, `Warm`, `Cold`), missing-info prompts, and injection immunity.

## Guardrail Prompts

### `guardrail_v1.txt`
- **Purpose**: Secondary LLM-assisted inspection of suspicious lead messages when needed alongside deterministic regex/heuristic guardrails.
- **Expected Outputs**: JSON with `is_suspicious`, `risk_level`, `reasons`, and `matched_phrases`.
