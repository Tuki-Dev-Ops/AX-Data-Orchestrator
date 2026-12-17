"""Common error model (docs/architecture/05). Messages come from packages/shared/errors/catalog.json."""
import json
from datetime import datetime, timezone

from .config import ROOT
from .redact import redact

CATALOG: dict[str, dict] = json.loads((ROOT / "packages/shared/errors/catalog.json").read_text())
CONTEXT_KEYS = ("source_id", "connection_id", "pipeline_id", "job_id", "step_id")


class UdcpError(Exception):
    def __init__(self, code: str, detail: str | None = None, *, retry_count: int = 0, **context):
        if code not in CATALOG:
            raise ValueError(f"unknown error code {code}")  # every code must have an operator message
        bad = set(context) - set(CONTEXT_KEYS)
        if bad:
            raise ValueError(f"unknown error context {bad}")
        super().__init__(f"{code}: {detail or ''}")
        self.code, self.detail, self.retry_count, self.context = code, detail, retry_count, context
        self.entry = CATALOG[code]

    def to_problem(self, trace_id: str, *, show_detail: bool) -> dict:
        e = self.entry
        return {
            "type": f"https://udcp.local/errors/{self.code}",
            "title": e["ko"],
            "status": e["status"],
            "instance": trace_id,
            "error_code": self.code,
            "error_category": self.code.split(".")[0],
            "error_message": e["ko"],
            "technical_detail": redact(self.detail) if (show_detail and self.detail) else None,
            "retryable": e["retryable"],
            "retry_count": self.retry_count,
            "recovery_action": e["recovery_action"],
            "trace_id": trace_id,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            **{k: self.context.get(k) for k in CONTEXT_KEYS},
        }
