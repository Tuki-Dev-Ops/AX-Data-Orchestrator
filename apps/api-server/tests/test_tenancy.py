import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.orm import Session

from udcp.db import engine, tenant_session

from conftest import new_job

MISSING = "tenant context missing"


def test_tenant_cannot_see_or_touch_other_tenant(tenant, other_tenant):
    jid = new_job(other_tenant)
    with tenant_session(tenant) as s:
        assert s.execute(text("select count(*) from platform.jobs where id=:i"), {"i": jid}).scalar() == 0
        assert s.execute(text("update platform.jobs set kind='x' where id=:i"), {"i": jid}).rowcount == 0
        assert s.execute(text("select count(*) from platform.tenants")).scalar() == 1


def test_cannot_write_row_for_other_tenant(tenant, other_tenant):
    with pytest.raises(ProgrammingError, match="row-level security"), tenant_session(tenant) as s:
        s.execute(text("insert into platform.jobs (tenant_id, kind) values (:t, 'x')"), {"t": other_tenant})


def test_no_tenant_context_is_an_error_not_empty(tenant):
    new_job(tenant)
    for sql in ("select count(*) from platform.jobs", "select count(*) from platform.tenants"):
        with pytest.raises(DBAPIError, match=MISSING), Session(engine) as s, s.begin():
            s.execute(text(sql))
    with pytest.raises(DBAPIError, match=MISSING), Session(engine) as s, s.begin():
        s.execute(text("insert into platform.jobs (tenant_id, kind) values (:t, 'x')"), {"t": tenant})


def test_tenant_context_does_not_leak_across_pooled_transactions(tenant):
    new_job(tenant)
    with tenant_session(tenant):
        pass
    with pytest.raises(DBAPIError, match=MISSING), Session(engine) as s, s.begin():  # set_config was tx-local
        s.execute(text("select count(*) from platform.jobs"))


# The app role must not be able to undo isolation even if its SQL is compromised (review §3.1, §3.2).
@pytest.mark.parametrize("sql", [
    "alter table platform.jobs disable row level security",
    "drop policy tenant_isolation on platform.jobs",
    "create table platform._evil (id int)",
    "update platform.state_transitions set to_state = 'X'",
    "delete from platform.outbox",
])
def test_app_role_cannot_weaken_isolation(tenant, sql):
    with pytest.raises(ProgrammingError, match="permission denied|must be owner"), tenant_session(tenant) as s:
        s.execute(text(sql))


def test_app_role_grant_is_a_no_op(tenant):
    # Non-owner GRANT only warns ("no privileges were granted"); assert nothing was actually granted.
    with tenant_session(tenant) as s:
        s.execute(text("grant select on platform.jobs to udcp_reader"))
        assert s.execute(text("select has_table_privilege('udcp_reader', 'platform.jobs', 'select')")).scalar() is False


def test_app_role_cannot_create_tenants(tenant):
    other = uuid.uuid4()
    with pytest.raises(ProgrammingError, match="permission denied"), tenant_session(other) as s:
        s.execute(text("insert into platform.tenants (id, slug, name) values (:i, 'evil_x', 'x')"), {"i": other})


def test_db_state_check_matches_definitions():
    from udcp.state_machine import DEFINITIONS
    with tenant_session(uuid.uuid4()) as s:
        defn = s.execute(text("select pg_get_constraintdef(oid) from pg_constraint "
                              "where conrelid = 'platform.jobs'::regclass and conname = 'jobs_state_check'")).scalar()
    m = DEFINITIONS["job"]
    states = set(m["transitions"]) | {t for ts in m["transitions"].values() for t in ts} | set(m["terminal"])
    assert all(f"'{st}'" in defn for st in states) and defn.count("'") // 2 == len(states)
