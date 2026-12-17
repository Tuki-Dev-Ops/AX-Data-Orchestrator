import threading

import pytest
from sqlalchemy import text

from udcp.db import tenant_session
from udcp.errors import UdcpError
from udcp.state_machine import DEFINITIONS, allowed, transition

from conftest import new_job


@pytest.mark.parametrize("name", sorted(DEFINITIONS))
def test_definition_is_closed(name):
    m = DEFINITIONS[name]
    states = set(m["transitions"]) | {t for ts in m["transitions"].values() for t in ts} | set(m["terminal"])
    assert m["initial"] in states
    for t in m["terminal"]:
        assert not m["transitions"].get(t), f"{name}: terminal {t} has outgoing transitions"
    for frm, tos in m["transitions"].items():
        for to in tos:  # every target is either terminal or can move on
            assert to in m["terminal"] or m["transitions"].get(to), f"{name}: dead-end {frm}->{to}"


def test_job_exhaustive_against_definition():
    m = DEFINITIONS["job"]
    states = set(m["transitions"]) | set(m["terminal"])
    for frm in states:
        for to in states:
            assert allowed("job", frm, to) == (frm == to or to in m["transitions"].get(frm, []))


def test_transition_writes_history_and_outbox(tenant):
    jid = new_job(tenant)
    with tenant_session(tenant) as s:
        assert transition(s, "job", jid, "INITIALIZING", expected_version=1, actor_type="system", trace_id="t1") == 2
    with tenant_session(tenant) as s:
        assert s.execute(text("select state from platform.jobs where id=:i"), {"i": jid}).scalar() == "INITIALIZING"
        assert s.execute(text("select count(*) from platform.state_transitions where entity_id=:i"), {"i": jid}).scalar() == 1
        assert s.execute(text("select payload->>'to' from platform.outbox where aggregate_id=:i"), {"i": jid}).scalar() == "INITIALIZING"


def test_invalid_transition_rejected_and_nothing_written(tenant):
    jid = new_job(tenant)
    with pytest.raises(UdcpError) as e, tenant_session(tenant) as s:
        transition(s, "job", jid, "COMPLETED", expected_version=1, actor_type="system")
    assert e.value.code == "STATE.INVALID_TRANSITION"
    with tenant_session(tenant) as s:
        assert s.execute(text("select count(*) from platform.state_transitions where entity_id=:i"), {"i": jid}).scalar() == 0


def test_stale_version_conflicts(tenant):
    jid = new_job(tenant)
    with pytest.raises(UdcpError) as e, tenant_session(tenant) as s:
        transition(s, "job", jid, "INITIALIZING", expected_version=7, actor_type="system")
    assert e.value.code == "CONFLICT.STATE_CHANGED"


def test_concurrent_transitions_exactly_one_wins(tenant):
    jid = new_job(tenant)
    results = {}

    def loser():
        try:
            with tenant_session(tenant) as s:  # reads v1, then blocks on A's row lock
                transition(s, "job", jid, "CANCELLED", expected_version=1, actor_type="user")
            results["b"] = "ok"
        except UdcpError as err:
            results["b"] = err.code

    with tenant_session(tenant) as s:
        transition(s, "job", jid, "INITIALIZING", expected_version=1, actor_type="system")
        t = threading.Thread(target=loser)
        t.start()
        t.join(timeout=1)
        assert t.is_alive(), "B should be blocked on the row lock"
    t.join(timeout=10)
    assert results["b"] == "CONFLICT.STATE_CHANGED"
    with tenant_session(tenant) as s:
        assert s.execute(text("select state, row_version from platform.jobs where id=:i"), {"i": jid}).one() == ("INITIALIZING", 2)


def test_lease_fencing_blocks_stale_worker(tenant):
    jid = new_job(tenant)
    with tenant_session(tenant) as s:  # test setup stands in for the dispatcher's own transition
        s.execute(text("select set_config('udcp.transition', 'on', true)"))
        s.execute(text("update platform.jobs set state='RUNNING', row_version=2, lease_owner='w1', "
                       "lease_until=now()+interval '30 seconds' where id=:i"), {"i": jid})
    fence = "and lease_owner = :me and lease_until > now()"
    with pytest.raises(UdcpError) as e, tenant_session(tenant) as s:
        transition(s, "job", jid, "COMPLETED", expected_version=2, actor_type="engine",
                   extra_where=fence, extra_params={"me": "w2"})
    assert e.value.code == "CONFLICT.STATE_CHANGED"
    with tenant_session(tenant) as s:
        assert transition(s, "job", jid, "COMPLETED", expected_version=2, actor_type="engine",
                          extra_where=fence, extra_params={"me": "w1"}) == 3
