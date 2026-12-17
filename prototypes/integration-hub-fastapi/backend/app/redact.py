"""Strip secrets from anything that is logged, stored as a message, or returned as an error."""
import logging
import re

_R = "[REDACTED]"
PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----"), _R),
    (re.compile(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?)(?:bearer\s+|basic\s+|token\s+)?[^\s,'\"}]+"), r"\1" + _R),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=\-]{8,}"), "Bearer " + _R),
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"), _R),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), _R),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), _R),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), _R),
    (re.compile(r"\bfc-[A-Za-z0-9]{20,}"), _R),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), _R),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"), _R),
    (
        re.compile(
            r"(?i)((?<![a-z_])(?:password|passwd|pwd|secret|client_secret|api[_-]?key|x-api-key|access_token|"
            r"refresh_token|token|code)['\"]?\s*[:=]\s*['\"]?)[^\s&,'\"}]+"
        ),
        r"\1" + _R,
    ),
    (re.compile(r"(://[^:/\s@]+:)[^@\s/]+@"), r"\1" + _R + "@"),  # user:password@host
]


def redact(text, known=()) -> str:
    if text is None:
        return text
    s = str(text)
    for v in sorted({k for k in known if isinstance(k, str) and len(k) >= 4}, key=len, reverse=True):
        s = s.replace(v, _R)
    for pattern, repl in PATTERNS:
        s = pattern.sub(repl, s)
    return s


def secret_values(secret: dict) -> list[str]:
    out = []
    for v in (secret or {}).values():
        if isinstance(v, dict):
            out += [str(x) for x in v.values()]
        elif v is not None:
            out.append(str(v))
    return out


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def install_log_redaction() -> None:
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            if not any(isinstance(f, RedactingFilter) for f in handler.filters):
                handler.addFilter(RedactingFilter())
