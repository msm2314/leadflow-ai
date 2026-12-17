"""Google Gemini LLM service with versioned prompts, retries, and offline fallback."""

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import ValidationError

from app.config import get_settings
from app.schemas import LLMQualificationOutput, NormalizedCaptureData
from app.services.guardrails import inspect_untrusted_text
from app.utils.normalizers import (
    normalize_currency,
    parse_timeline_days,
)

logger = logging.getLogger("leadflow.llm")


class LLMTransientError(Exception):
    """Raised on transient LLM errors (timeouts, rate limits, 5xx)."""


class LLMResponseFormatError(Exception):
    """Raised when LLM returns malformed or schema-invalid JSON."""


def load_prompt(name: str, version: str, prompts_dir: Optional[Path] = None) -> str:
    """Load a versioned prompt template from the prompts directory."""
    settings = get_settings()
    base = prompts_dir or settings.prompts_dir
    path = base / f"{name}_{version}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def _extract_offline_heuristic(
    captured: NormalizedCaptureData,
    prompt_version: str = "v2",
) -> LLMQualificationOutput:
    """Deterministic offline extraction for tests and no-key environments.

    Clearly labeled as `offline_heuristic` in workflow logs. Never fabricates
    contact details that are not present in the input.
    """
    text = captured.raw_message
    lowered = text.lower()

    # Check injection/suspicious patterns first
    guardrail = inspect_untrusted_text(text)
    suspicious = list(guardrail.matched_patterns)

    # Extract email & phone from message if not already explicit
    email = captured.email
    if not email:
        m_email = re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
        if m_email:
            email = m_email.group(0)

    phone = captured.phone
    if not phone:
        m_phone = re.search(r"(?:\+?\d{1,3}[\s-]?)?\b\d{10}\b", text)
        if m_phone:
            phone = m_phone.group(0)

    # Extract budget & currency
    budget = captured.explicit_budget
    currency = normalize_currency(captured.explicit_currency)
    evidence: dict[str, str] = {}

    if budget is None:
        for m_budget in re.finditer(
            r"(?:(rs\.?|inr|₹|\$|usd|eur|€|gbp|£)\s*)?(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lakhs|lac|m)?\b",
            text,
            flags=re.IGNORECASE,
        ):
            prefix_curr = m_budget.group(1)
            num_str = m_budget.group(2).replace(",", "")
            suffix = (m_budget.group(3) or "").lower()
            after_text = lowered[m_budget.end() : min(len(lowered), m_budget.end() + 12)]
            # Skip numbers that are actually timelines or phone numbers
            if re.match(r"^\s*(day|days|week|weeks|month|months|year|years)\b", after_text):
                continue
            before_text = lowered[max(0, m_budget.start() - 15) : m_budget.start()]
            has_cue = bool(prefix_curr or suffix) or any(
                tok in before_text for tok in ["budget", "cost", "price", "spend", "around", "rs", "inr"]
            )
            if has_cue and len(num_str.split(".")[0]) <= 8:
                val = float(num_str)
                if suffix == "k":
                    val *= 1000
                elif suffix in {"lakh", "lakhs", "lac"}:
                    val *= 100000
                elif suffix == "m":
                    val *= 1_000_000
                budget = val
                evidence["budget"] = m_budget.group(0).strip()
                if not currency:
                    cue_ctx = f"{prefix_curr or ''} {before_text}".lower()
                    if any(s in cue_ctx for s in ["rs", "inr", "₹", "lakh", "lac"]):
                        currency = "INR"
                    elif any(s in cue_ctx for s in ["$", "usd"]):
                        currency = "USD"
                    elif any(s in cue_ctx for s in ["€", "eur"]):
                        currency = "EUR"
                    elif any(s in cue_ctx for s in ["£", "gbp"]):
                        currency = "GBP"
                break
    else:
        evidence["budget"] = f"explicit field: {budget}"

    # Extract timeline
    timeline_days = parse_timeline_days(captured.explicit_timeline)
    if timeline_days is None:
        m_time = re.search(
            r"\b(\d+)\s*(day|days|week|weeks|month|months|year|years)\b",
            lowered,
        )
        if m_time:
            timeline_days = parse_timeline_days(m_time.group(0))
            evidence["timeline_days"] = m_time.group(0)
    elif captured.explicit_timeline:
        evidence["timeline_days"] = captured.explicit_timeline

    # Requirement fit for digital services agency
    strong_keywords = [
        "website", "web app", "webapp", "mobile app", "android", "ios",
        "ecommerce", "e-commerce", "shopify", "wordpress", "saas", "landing page",
        "redesign", "crm", "portal", "software", "ui/ux", "seo", "digital marketing",
    ]
    moderate_keywords = ["app", "design", "marketing", "branding", "consulting", "automation", "chatbot", "ai"]
    weak_keywords = ["plumbing", "catering", "real estate", "job", "internship", "homework", "free"]

    req_fit = "unknown"
    if any(k in lowered for k in strong_keywords):
        req_fit = "strong"
        evidence["requirement_fit"] = next(k for k in strong_keywords if k in lowered)
    elif any(k in lowered for k in moderate_keywords):
        req_fit = "moderate"
    elif any(k in lowered for k in weak_keywords):
        req_fit = "weak"

    # High-intent cues (including common Hinglish urgency phrases)
    high_intent_cues = [
        "need", "looking to hire", "ready to start", "asap", "urgent",
        "immediately", "quote", "proposal", "within", "jaldi", "turant", "chahiye",
    ]
    low_intent_cues = ["just browsing", "curious", "maybe later", "next year", "no budget", "free", "just checking", "student project"]

    if guardrail.is_suspicious:
        purchase_intent = "unclear"
    elif any(c in lowered for c in low_intent_cues):
        purchase_intent = "low"
    elif (any(c in lowered for c in high_intent_cues) and (budget is not None or timeline_days is not None)) or (
        budget is not None and budget >= 25000 and timeline_days is not None and timeline_days <= 30
    ):
        purchase_intent = "high"
    elif req_fit in {"strong", "moderate"}:
        purchase_intent = "medium"
    else:
        purchase_intent = "unclear"

    missing: list[str] = []
    if not captured.customer_name:
        missing.append("name")
    if not email:
        missing.append("email")
    if not phone:
        missing.append("phone")
    if budget is None:
        missing.append("budget")
    if timeline_days is None:
        missing.append("timeline_days")

    # Confidence heuristic
    confidence = 0.88
    if guardrail.is_suspicious:
        confidence = 0.35
    elif purchase_intent == "unclear":
        confidence = 0.45
    elif purchase_intent == "low":
        confidence = 0.78
    elif len(missing) >= 4:
        confidence = 0.65

    # v1 baseline has weaker injection indicator reporting & no evidence grounding
    if prompt_version == "v1":
        evidence = {}
        if guardrail.is_suspicious:
            suspicious = []

    clarifying_questions: list[str] = []
    if budget is None and not guardrail.is_suspicious:
        clarifying_questions.append("What is your estimated budget range for this project?")
    if timeline_days is None and not guardrail.is_suspicious and len(clarifying_questions) < 2:
        clarifying_questions.append("What is your target launch timeline or deadline?")
    if req_fit == "unknown" and len(clarifying_questions) < 2 and not guardrail.is_suspicious:
        clarifying_questions.append("Could you share a brief overview of the features or goals you need?")

    req_summary = captured.raw_message[:220].strip()
    summary = (
        f"Offline qualification ({prompt_version}): intent={purchase_intent}, "
        f"fit={req_fit}, budget={budget} {currency or ''}, timeline_days={timeline_days}."
    ).strip()

    return LLMQualificationOutput(
        customer_name=captured.customer_name,
        instagram_username=captured.instagram_username,
        email=email,
        phone=phone,
        company_name=captured.company_name,
        requirement=req_summary,
        budget=budget,
        currency=currency,
        timeline_days=timeline_days,
        purchase_intent=purchase_intent,  # type: ignore[arg-type]
        requirement_fit=req_fit,  # type: ignore[arg-type]
        missing_information=missing,
        clarifying_questions=clarifying_questions[:2],
        qualification_summary=summary,
        supporting_evidence=evidence,
        extraction_confidence=confidence,
        suspicious_input_indicators=suspicious,
    )


class LLMService:
    """Service managing Gemini API calls, retries, timeouts, and offline fallback."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        mode: Optional[str] = None,
        max_retries: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
        call_fn: Optional[Callable[[str, str], str]] = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_model
        self.mode = (mode or settings.llm_mode).lower()
        self.max_retries = max_retries if max_retries is not None else settings.llm_max_retries
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        self._call_fn = call_fn

    def _should_use_live(self) -> bool:
        if self.mode == "offline" or self.mode == "mock":
            return False
        if self._call_fn is not None:
            return True
        if self.mode == "live":
            return True
        key = (self.api_key or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"

    def _invoke_gemini(self, prompt_text: str, schema_model: Any = None) -> str:
        """Invoke Google Gen AI SDK with timeout and structured JSON output."""
        if self._call_fn is not None:
            return self._call_fn(prompt_text, self.model)

        from google import genai
        from google.genai import types

        if not self.api_key or self.api_key == "your_gemini_api_key_here":
            raise LLMTransientError("GEMINI_API_KEY is not configured")

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=int(self.timeout_seconds * 1000)),
        )
        config_kwargs: dict[str, Any] = {"temperature": 0.1}
        if schema_model is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = schema_model

        try:
            response = client.models.generate_content(
                model=self.model,
                contents=prompt_text,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            return response.text or ""
        except Exception as exc:
            msg = str(exc).lower()
            if any(k in msg for k in ["429", "rate", "quota", "timeout", "503", "500", "unavailable"]):
                raise LLMTransientError(str(exc)) from exc
            raise

    def qualify_lead(
        self,
        captured: NormalizedCaptureData,
        prompt_version: Optional[str] = None,
    ) -> tuple[LLMQualificationOutput, str, int, Optional[str]]:
        """Extract structured qualification fields with bounded retries.

        Returns:
            (output, llm_mode_used, retry_count, error_message)
        """
        settings = get_settings()
        version = prompt_version or settings.qualification_prompt_version
        template = load_prompt("qualification", version)

        untrusted_payload = json.dumps(
            {
                "source": captured.source,
                "customer_name": captured.customer_name,
                "instagram_username": captured.instagram_username,
                "email": captured.email,
                "phone": captured.phone,
                "company_name": captured.company_name,
                "message": captured.raw_message,
                "explicit_budget": captured.explicit_budget,
                "explicit_currency": captured.explicit_currency,
                "explicit_timeline": captured.explicit_timeline,
            },
            ensure_ascii=False,
        )
        prompt_text = template.format(untrusted_input=untrusted_payload)

        if not self._should_use_live():
            output = _extract_offline_heuristic(captured, prompt_version=version)
            return output, "offline_heuristic", 0, None

        last_error: Optional[str] = None
        retries = 0
        for attempt in range(self.max_retries):
            try:
                raw_text = self._invoke_gemini(prompt_text, schema_model=LLMQualificationOutput)
                parsed = self._parse_qualification_json(raw_text)
                return parsed, "live_gemini", retries, None
            except (LLMTransientError, TimeoutError, ConnectionError) as exc:
                last_error = str(exc)
                retries += 1
                logger.warning("Transient LLM error (attempt %d/%d): %s", attempt + 1, self.max_retries, exc)
                if attempt < self.max_retries - 1:
                    time.sleep(min(0.2 * (2 ** attempt), 2.0))
            except (LLMResponseFormatError, ValidationError, json.JSONDecodeError) as exc:
                last_error = f"Malformed LLM output: {exc}"
                retries += 1
                logger.warning("Malformed LLM response (attempt %d/%d): %s", attempt + 1, self.max_retries, exc)
                if attempt < self.max_retries - 1:
                    time.sleep(0.1)
            except Exception as exc:
                last_error = str(exc)
                logger.error("Unexpected LLM failure: %s", exc)
                break

        # Degraded fallback: never fabricate AI success; clearly label degraded mode
        fallback = _extract_offline_heuristic(captured, prompt_version=version)
        fallback.extraction_confidence = min(fallback.extraction_confidence, 0.4)
        return fallback, "degraded_api_error", retries, last_error

    @staticmethod
    def _parse_qualification_json(raw_text: str) -> LLMQualificationOutput:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            raise LLMResponseFormatError("Expected JSON object from LLM")
        return LLMQualificationOutput.model_validate(data)

    def generate_followup_draft(
        self,
        customer_name: Optional[str],
        classification: str,
        requirement: Optional[str],
        missing_information: list[str],
        recommended_next_action: str,
        prompt_version: Optional[str] = None,
    ) -> str:
        """Generate a simulated follow-up response draft (never auto-sent)."""
        settings = get_settings()
        version = prompt_version or settings.followup_prompt_version
        name_display = customer_name or "there"
        req_display = (requirement or "your digital project")[:180]
        missing_display = ", ".join(missing_information) if missing_information else "none"

        if self._should_use_live():
            try:
                template = load_prompt("followup", version)
                prompt_text = template.format(
                    customer_name=name_display,
                    classification=classification,
                    requirement=req_display,
                    missing_information=missing_display,
                    recommended_next_action=recommended_next_action,
                )
                text = self._invoke_gemini(prompt_text, schema_model=None).strip()
                if text:
                    return text
            except Exception as exc:
                logger.warning("Follow-up draft fell back to template due to: %s", exc)

        if classification == "Hot":
            return (
                f"Hi {name_display}, thank you for reaching out regarding {req_display}. "
                f"We have prioritized your enquiry and would love to schedule a quick discovery call "
                f"to finalize scope and timeline."
            )
        if classification == "Warm":
            ask = f" Could you share your {missing_display}?" if missing_information else ""
            return (
                f"Hi {name_display}, thanks for contacting us about {req_display}.{ask} "
                f"Once we have those details, we can prepare a tailored estimate for you."
            )
        return (
            f"Hi {name_display}, thank you for getting in touch. We have noted your interest in "
            f"{req_display} and added you to our updates list—feel free to reach out whenever "
            f"you are ready to move forward."
        )
