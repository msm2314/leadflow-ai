"""Structured logging with sensitive information masking."""

import logging
import re

EMAIL_PATTERN = re.compile(r"([a-zA-Z0-9_.+-]{1,3})[a-zA-Z0-9_.+-]*@([a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)")
PHONE_PATTERN = re.compile(r"(\+?\d{1,3}[\s-]?)?\b(\d{3})\d{4,6}(\d{2,3})\b")
KEY_PATTERN = re.compile(r"(AIza[0-9A-Za-z\-_]{10,}|sk-[0-9A-Za-z]{10,}|leadflow-[a-zA-Z0-9\-]+)")


def mask_sensitive_text(text: str) -> str:
    """Mask emails, phone numbers, and API keys in log messages."""
    if not text:
        return text
    masked = EMAIL_PATTERN.sub(r"\1***@\2", text)
    masked = PHONE_PATTERN.sub(r"\1\2****\3", masked)
    masked = KEY_PATTERN.sub("***REDACTED***", masked)
    return masked


class SensitiveMaskingFilter(logging.Filter):
    """Logging filter that redacts PII and secrets from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    mask_sensitive_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: mask_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure root logger for LeadFlow AI with PII masking."""
    logger = logging.getLogger("leadflow")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(SensitiveMaskingFilter())
        logger.addHandler(handler)
    return logger
