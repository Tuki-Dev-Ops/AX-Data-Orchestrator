"""Stage 2a hardening after the security review (docs/context/progress.md, 2026-12-16 (8)).

- udcp_app can no longer rewrite or delete key material. It may only mark a version superseded; crypto-shred and
  connection deletion go through SECURITY DEFINER functions that stay inside the caller's tenant (RLS still applies,
  the GUC app.tenant_id is set by tenant_session).
- secret_versions references (connection_id, tenant_id), so a version can never point at another tenant's connection.
- state columns of connections and jobs change only inside state_machine.transition() (hard rule 4): a trigger
  rejects state updates unless transition() set the transaction-local flag udcp.transition.
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    alter table platform.connections add constraint connections_id_tenant unique (id, tenant_id);
    -- FK validation scans every row as the owner; under FORCE RLS that calls current_tenant() and
    -- raises on a fresh DB. Lift FORCE for the check only, inside this transaction.
    alter table platform.secret_versions no force row level security;
    alter table platform.connections no force row level security;
    alter table platform.secret_versions add constraint secret_versions_connection_tenant
      foreign key (connection_id, tenant_id) references platform.connections (id, tenant_id);
    alter table platform.connections force row level security;
    alter table platform.secret_versions force row level security;

    revoke update, delete on platform.secret_versions from udcp_app;
    grant update (status) on platform.secret_versions to udcp_app;
    revoke delete on platform.connections from udcp_app;

    create function platform.shred_secrets(p_connection uuid) returns int
    language plpgsql security definer set search_path = pg_catalog, platform as $$
    declare n int;
    begin
      update platform.secret_versions set status = 'destroyed', ciphertext = null, wrapped_dek = null,
             kek_id = null, destroyed_at = now()
       where connection_id = p_connection and tenant_id = platform.current_tenant() and status <> 'destroyed';
      get diagnostics n = row_count;
      return n;
    end $$;

    create function platform.delete_connection(p_connection uuid) returns int
    language plpgsql security definer set search_path = pg_catalog, platform as $$
    declare n int;
    begin
      n := platform.shred_secrets(p_connection);
      delete from platform.secret_versions where connection_id = p_connection and tenant_id = platform.current_tenant();
      delete from platform.connections where id = p_connection and tenant_id = platform.current_tenant();
      return n;
    end $$;
    revoke all on function platform.shred_secrets(uuid), platform.delete_connection(uuid) from public;
    grant execute on function platform.shred_secrets(uuid), platform.delete_connection(uuid) to udcp_app;

    create function platform.guard_state() returns trigger language plpgsql as $$
    begin
      if new.state is distinct from old.state and coalesce(current_setting('udcp.transition', true), '') <> 'on' then
        raise exception 'state changes must go through transition()' using errcode = 'UT004';
      end if;
      return new;
    end $$;
    create trigger connections_guard_state before update of state on platform.connections
      for each row execute function platform.guard_state();
    create trigger jobs_guard_state before update of state on platform.jobs
      for each row execute function platform.guard_state();
    """)


def downgrade() -> None:
    op.execute("""
    drop trigger jobs_guard_state on platform.jobs;
    drop trigger connections_guard_state on platform.connections;
    drop function platform.guard_state();
    drop function platform.delete_connection(uuid);
    drop function platform.shred_secrets(uuid);
    grant delete on platform.connections to udcp_app;
    grant update (kek_id, wrapped_dek, ciphertext, destroyed_at), delete on platform.secret_versions to udcp_app;
    alter table platform.secret_versions drop constraint secret_versions_connection_tenant;
    alter table platform.connections drop constraint connections_id_tenant;
    """)
