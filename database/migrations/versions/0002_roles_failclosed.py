"""Least-privilege grants per role, fail-closed tenant context, tenant creation only via udcp_system, index fixes.

Review 2026-12-16 (docs/reviews/2026-12-16-critical-review.md §3.1, §3.2, §3.4).
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TENANT_TABLES = ("jobs", "state_transitions", "outbox", "idempotency_keys")
OLD_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
# Sub-select so the function runs once per statement (InitPlan), not per row.
TENANT = "(select platform.current_tenant())"


def upgrade() -> None:
    op.execute("""
    -- Missing tenant context is an error, not "no rows": a forgotten tenant_session must not look like empty data.
    create function platform.current_tenant() returns uuid language plpgsql stable as $$
    declare t text := current_setting('app.tenant_id', true);
    begin
      if t is null or t = '' then
        raise exception 'tenant context missing' using errcode = 'UT001';
      end if;
      return t::uuid;
    end $$;
    """)
    for t in TENANT_TABLES:
        op.execute(f"""
        drop policy tenant_isolation on platform.{t};
        create policy tenant_isolation on platform.{t} using (tenant_id = {TENANT}) with check (tenant_id = {TENANT});
        """)
    op.execute(f"""
    -- Tenants are created only by udcp_system (BYPASSRLS); the app role can read its own row.
    drop policy tenant_self on platform.tenants;
    create policy tenant_self_read on platform.tenants for select using (id = {TENANT});
    alter table platform.tenants add constraint tenants_state_check check (state in ('ACTIVE', 'SUSPENDED', 'DELETING'));

    revoke all on platform.tenants, platform.jobs, platform.state_transitions, platform.outbox,
                  platform.idempotency_keys from udcp_app, udcp_system;
    grant select                         on platform.tenants           to udcp_app;
    grant select, insert, update         on platform.tenants           to udcp_system;
    grant select, insert, update         on platform.jobs              to udcp_app;
    grant select, insert, update, delete on platform.jobs              to udcp_system;
    -- append-only history and event log for the app role
    grant select, insert                 on platform.state_transitions to udcp_app, udcp_system;
    grant select, insert                 on platform.outbox            to udcp_app;
    grant select, insert, update, delete on platform.outbox            to udcp_system;
    grant select, insert, update, delete on platform.idempotency_keys  to udcp_app, udcp_system;

    -- Lease owner and expiry are set and cleared together.
    alter table platform.jobs add constraint jobs_lease_pair check ((lease_owner is null) = (lease_until is null));

    -- Dispatch: due rows ordered by priority then time; state lives in the partial predicate.
    drop index platform.jobs_dispatch;
    create index jobs_dispatch on platform.jobs (priority, next_attempt_at) where state in ('QUEUED', 'RETRYING');
    create index jobs_running_per_tenant on platform.jobs (tenant_id) where state in ('INITIALIZING', 'RUNNING');
    create index jobs_retry_of on platform.jobs (retry_of) where retry_of is not null;
    create index jobs_run on platform.jobs (run_id) where run_id is not null;
    drop index platform.jobs_tenant;  -- covered by the tenant-leading index below
    create index jobs_tenant_state on platform.jobs (tenant_id, state, created_at desc);

    drop index platform.state_transitions_entity;
    create index state_transitions_entity on platform.state_transitions (tenant_id, entity_type, entity_id, id);
    create index outbox_tenant on platform.outbox (tenant_id);
    create index idempotency_keys_expiry on platform.idempotency_keys (expires_at);
    """)


def downgrade() -> None:
    op.execute(f"""
    drop index platform.idempotency_keys_expiry, platform.outbox_tenant, platform.state_transitions_entity,
               platform.jobs_tenant_state, platform.jobs_run, platform.jobs_retry_of, platform.jobs_running_per_tenant,
               platform.jobs_dispatch;
    create index state_transitions_entity on platform.state_transitions (entity_type, entity_id, created_at);
    create index jobs_tenant on platform.jobs (tenant_id);
    create index jobs_dispatch on platform.jobs (state, next_attempt_at, priority) where state in ('QUEUED', 'RETRYING');
    alter table platform.jobs drop constraint jobs_lease_pair;
    alter table platform.tenants drop constraint tenants_state_check;
    drop policy tenant_self_read on platform.tenants;
    create policy tenant_self on platform.tenants using (id = {OLD_TENANT});
    """)
    for t in TENANT_TABLES:
        op.execute(f"""
        drop policy tenant_isolation on platform.{t};
        create policy tenant_isolation on platform.{t}
          using (tenant_id = {OLD_TENANT}) with check (tenant_id = {OLD_TENANT});
        """)
    op.execute("drop function platform.current_tenant()")
