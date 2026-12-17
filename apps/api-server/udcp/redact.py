"""Remove secrets from log records (message, args and traceback) before any handler sees them.

Installed as a LogRecord factory so it applies to every logger and handler, including ones
created later (security review S5: handler-level filters missed late handlers and exc_text).
"""
import logging
import re
import traceback

R = "[REDACTED]"
PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----"), R),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), R),  # JWT
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + R),
    (re.compile(r"\b(sk-ant-|sk-|sk_live_|rk_live_|ghp_|gho_|ghs_|github_pat_|xox[abpr]-|fc-|AIza|udcp_)[A-Za-z0-9_-]{8,}"), R),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), R),
    (re.compile(r"(?i)([a-z_-]*(?:password|passwd|secret|token|api[_-]?key|credential)[a-z_-]*['\"]?\s*[:=]\s*['\"]?)"
                r"[^\s&,'\"}]+"), r"\1" + R),
    (re.compile(r"(://[^:/\s@]+:)[^@\s/]+@"), r"\1" + R + "@"),
]


def redact(text) -> str:
    s = str(text)
    for p, repl in PATTERNS:
        s = p.sub(repl, s)
    return s


def install() -> None:
    base = logging.getLogRecordFactory()
    if getattr(base, "_udcp_redacting", False):
        return

    def factory(*args, **kwargs):
        rec = base(*args, **kwargs)
        rec.msg, rec.args = redact(rec.getMessage()), None
        if rec.exc_info:
            rec.exc_text = redact("".join(traceback.format_exception(*rec.exc_info)))
            rec.exc_info = None
        return rec

    factory._udcp_redacting = True
    logging.setLogRecordFactory(factory)
    for noisy in ("httpx", "httpcore"):  # their INFO lines carry full URLs (query-string keys)
        logging.getLogger(noisy).setLevel(logging.WARNING)
