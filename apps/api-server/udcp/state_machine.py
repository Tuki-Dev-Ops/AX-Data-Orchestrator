"""Server-side state transitions (docs/architecture/04). Definitions: packages/state-machine/definitions.json."""
import json
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import ROOT
from .errors import UdcpError

DEFINITIONS: dict = {k: v for k, v in json.loads((ROOT / "packages/state-machine/definitions.json").read_text()).items()
                     if not k.startswith("_")}
# entity -> table; whitelist so the table name is never user input
TABLES = {"job": "platform.jobs", "connection": "platform.connections"}


def allowed(machine: str, frm: str, to: str) -> bool:
    return frm == to or to in DEFINITIONS[machine]["transitions"].get(frm, [])


def transition(s: Session, entity: str, entity_id: uuid.UUID, to: str, *, expected_version: int, actor_type: str,
               actor_id: str | None = None, reason_code: str | None = None, reason_text: str | None = None,
               trace_id: str | None = None, extra_where: str = "", extra_params: dict | None = None) -> int:
    """Validate and apply one transition atomically with its history row and outbox event.

    extra_where lets callers add lease fencing, e.g. "and lease_owner = :me and lease_until > now()".
    Returns the new row_version. Raises STATE.INVALID_TRANSITION or CONFLICT.STATE_CHANGED.
    """
    table = TABLES[entity]
    row = s.execute(text(f"select state, row_version, tenant_id from {table} where id = :id"), {"id": entity_id}).one_or_none()
    if row is None:
        raise UdcpError("VAL.INVALID_INPUT", f"{entity} {entity_id} not found")
    frm, version, tenant_id = row
    if version != expected_version:
        raise UdcpError("CONFLICT.STATE_CHANGED", f"expected row_version {expected_version}, found {version}")
    if not allowed(entity, frm, to):
        raise UdcpError("STATE.INVALID_TRANSITION", f"{entity} {frm} -> {to}")
    if frm == to:
        return version
    s.execute(text("select set_config('udcp.transition', 'on', true)"))  # checked by trigger guard_state (0006)
    new_version = s.execute(
        text(f"update {table} set state = :to, row_version = row_version + 1, updated_at = now() "
             f"where id = :id and state = :frm and row_version = :v {extra_where} returning row_version"),
        {"to": to, "id": entity_id, "frm": frm, "v": version, **(extra_params or {})}).scalar_one_or_none()
    s.execute(text("select set_config('udcp.transition', '', true)"))
    if new_version is None:  # someone else won the race, or fencing failed
        raise UdcpError("CONFLICT.STATE_CHANGED", f"{entity} {entity_id} changed concurrently")
    s.execute(text("""insert into platform.state_transitions
        (tenant_id, entity_type, entity_id, from_state, to_state, reason_code, reason_text, actor_type, actor_id, trace_id)
        values (:t, :e, :id, :frm, :to, :rc, :rt, :at, :aid, :tr)"""),
        {"t": tenant_id, "e": entity, "id": entity_id, "frm": frm, "to": to, "rc": reason_code, "rt": reason_text,
         "at": actor_type, "aid": actor_id, "tr": trace_id})
    s.execute(text("""insert into platform.outbox (tenant_id, aggregate_type, aggregate_id, event_type, payload, trace_id)
        values (:t, :e, :id, 'udcp.state.changed', cast(:p as jsonb), :tr)"""),
        {"t": tenant_id, "e": entity, "id": entity_id, "tr": trace_id,
         "p": json.dumps({"from": frm, "to": to, "row_version": new_version, "reason_code": reason_code})})
    return new_version
