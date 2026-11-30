import re


_SECRET_PATTERNS = (
    re.compile(r"sk-or-v1-[A-Za-z0-9_-]+"),
    re.compile(r"(?i)(?:openrouter_api_key|api[_ -]?key)\s*[:=]\s*\S+"),
)


def sanitize(value: str) -> str:
    for pattern in _SECRET_PATTERNS:
        value = pattern.sub("[REDACTED]", value)
    return value


def short_error(value: object, limit: int = 4000) -> str:
    text = sanitize(str(value))
    return text if len(text) <= limit else f"{text[:limit]}... [truncated]"
