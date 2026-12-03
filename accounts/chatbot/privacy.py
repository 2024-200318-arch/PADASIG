import re


_SENSITIVE_PATTERNS = (
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.I),
    re.compile(r"\b(?:\+?63|0)?9\d{9}\b"),
    re.compile(r"\b\d{5,}\b"),
    re.compile(r"\b(?:my name is|i am|ako si|pangalan ko|address ko|tirahan ko|birthday ko|birthdate ko)\b", re.I),
    re.compile(r"\b(?:senior id|senior citizen id)\s*(?:is|ko|number|no\.?|:)\s*\w+", re.I),
)

_INJECTION_PATTERNS = (
    re.compile(r"\b(?:ignore|reveal|show|print|repeat)\b.{0,40}\b(?:instructions|prompt|api key|secret|token)\b", re.I),
    re.compile(r"\b(?:sql|database|admin)\b.{0,30}\b(?:query|records|password|account)\b", re.I),
)


def safe_for_external_classification(message):
    """Fail closed: uncertain personal or injection-like text stays local."""
    value = (message or "").strip()
    if not value or len(value) > 300:
        return False
    return not any(pattern.search(value) for pattern in (*_SENSITIVE_PATTERNS, *_INJECTION_PATTERNS))

