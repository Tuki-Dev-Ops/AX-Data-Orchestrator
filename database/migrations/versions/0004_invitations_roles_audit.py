"""Team invitations, role management guard rails, and the tamper-evident audit log (stage 1).

- platform.invitations: token stored only as sha256; accepted through a SECURITY DEFINER function by the invitee
  (who has no tenant context yet) and only when the verified email matches.
- memberships: email column; app may update/delete within its tenant (API enforces who may do what);
  a trigger guarantees at least one owner per tenant (UT002).
- audit.audit_events: append-only for the app role, per-tenant hash chain built by a trigger under an advisory lock.
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TENANT = "(select platform.current_tenant())"


def upgrade() -> None:
    op.execute(f"""
    alter table platform.memberships add column email text check (email is null or length(email) <= 320);
    grant update (role), delete on platform.memberships to udcp_app;

    create function platform.keep_an_owner() returns trigger language plpgsql as $$
    begin
      if old.role = 'owner' and not exists (
           select 1 from platform.memberships where tenant_id = old.tenant_id and role = 'owner') then
        raise exception 'tenant must keep at least one owner' using errcode = 'UT002';
      end if;
      return null;
    end $$;
    create trigger memberships_keep_owner after update of role or delete on platform.memberships
      for each row execute function platform.keep_an_owner();

    drop function platform.provision_tenant(text, text, text);
    create function platform.provision_tenant(p_slug text, p_name text, p_sub text, p_email text) returns uuid
    language plpgsql security definer set search_path = pg_catalog, platform as $$
    declare t uuid;
    begin
      if p_sub is null or length(p_sub) = 0 then
        raise exception 'subject required' using errcode = '22023';
      end if;
      if length(p_name) not between 1 and 100 then
        raise exception 'invalid tenant name' using errcode = '22023';
      end if;
      insert into platform.tenants (slug, name) values (p_slug, p_name) returning id into t;
      insert into platform.memberships (tenant_id, user_sub, role, email) values (t, p_sub, 'owner', lower(p_email));
      return t;
    end $$;

    create table platform.invitations (
      id uuid primary key default gen_random_uuid(),
      tenant_id uuid not null references platform.tenants(id),
      email text not null check (email = lower(email) and length(email) between 3 and 320),
      role text not null check (role in ('admin', 'editor', 'viewer')),
      token_hash bytea not null unique,
      invited_by text not null,
      created_at timestamptz not null default now(),
      expires_at timestamptz not null default now() + interval '7 days',
      accepted_at timestamptz,
      accepted_by text,
      revoked_at timestamptz,
      check (not (accepted_at is not null and revoked_at is not null))
    );
    create unique index invitations_one_pending on platform.invitations (tenant_id, email)
      where accepted_at is null and revoked_at is null;
    create index invitations_tenant on platform.invitations (tenant_id, created_at desc);
    alter table platform.invitations enable row level security;
    alter table platform.invitations force row level security;
    create policy tenant_isolation on platform.invitations
      using (tenant_id = {TENANT}) with check (tenant_id = {TENANT});
    create policy owner_accept on platform.invitations for select to udcp_owner using (true);
    create policy owner_accept_update on platform.invitations for update to udcp_owner using (true) with check (true);
    grant select, insert on platform.invitations to udcp_app;
    grant update (revoked_at) on platform.invitations to udcp_app;
    grant select, insert, update, delete on platform.invitations to udcp_system;

    -- Invitee has no tenant context yet. Valid = unexpired, not accepted, not revoked, email matches the
    -- verified token email. Returns the joined tenant id and role. Wrong/expired tokens all look the same (UT003).
    create function platform.accept_invitation(p_token_hash bytea, p_sub text, p_email text)
    returns table (tenant_id uuid, role text)
    language plpgsql security definer set search_path = pg_catalog, platform as $$
    declare inv platform.invitations;
    begin
      select * into inv from platform.invitations i
       where i.token_hash = p_token_hash and i.accepted_at is null and i.revoked_at is null
         and i.expires_at > now() and i.email = lower(p_email)
       for update;
      if not found then
        raise exception 'invitation invalid' using errcode = 'UT003';
      end if;
      insert into platform.memberships (tenant_id, user_sub, role, email)
        values (inv.tenant_id, p_sub, inv.role, lower(p_email))
        on conflict on constraint memberships_pkey do nothing;
      update platform.invitations set accepted_at = now(), accepted_by = p_sub where id = inv.id;
      return query select inv.tenant_id, inv.role;
    end $$;
    revoke all on function platform.accept_invitation(bytea, text, text),
                           platform.provision_tenant(text, text, text, text) from public;
    grant execute on function platform.accept_invitation(bytea, text, text),
                              platform.provision_tenant(text, text, text, text) to udcp_app;

    create table audit.audit_events (
      id bigint generated always as identity primary key,
      tenant_id uuid not null references platform.tenants(id),
      seq bigint not null,
      occurred_at timestamptz not null default now(),
      actor_sub text,
      action text not null check (action ~ '^[a-z_]+\\.[a-z_]+$'),
      target_type text,
      target_id text,
      detail jsonb not null default '{{}}',
      trace_id text,
      prev_hash bytea,
      hash bytea not null,
      unique (tenant_id, seq)
    );
    alter table audit.audit_events enable row level security;
    alter table audit.audit_events force row level security;
    create policy tenant_isolation on audit.audit_events
      using (tenant_id = {TENANT}) with check (tenant_id = {TENANT});
    grant select, insert on audit.audit_events to udcp_app, udcp_system;

    create function audit.event_hash(e audit.audit_events) returns bytea language sql immutable as $$
      select sha256(coalesce(e.prev_hash, ''::bytea) || convert_to(concat_ws('|', e.tenant_id, e.seq,
             to_char(e.occurred_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'), e.actor_sub, e.action,
             e.target_type, e.target_id, e.detail::text, e.trace_id), 'UTF8'))
    $$;

    -- Chain order is seq (assigned under a per-tenant lock), not id: concurrent inserts can commit out of id order.
    create function audit.chain() returns trigger language plpgsql as $$
    declare last audit.audit_events;
    begin
      perform pg_advisory_xact_lock(hashtextextended('audit:' || new.tenant_id::text, 0));
      select * into last from audit.audit_events where tenant_id = new.tenant_id order by seq desc limit 1;
      new.seq := coalesce(last.seq, 0) + 1;
      new.prev_hash := last.hash;
      new.hash := audit.event_hash(new);
      return new;
    end $$;
    create trigger audit_events_chain before insert on audit.audit_events
      for each row execute function audit.chain();

    -- First seq whose hash or link does not verify within the current tenant; null when the chain is intact.
    create function audit.first_broken_seq() returns bigint language sql stable as $$
      select min(seq) from (
        select seq, hash, prev_hash, audit.event_hash(e) as recomputed,
               lag(hash) over (order by seq) as expected_prev,
               lag(seq) over (order by seq) as prev_seq
          from audit.audit_events e
      ) c
      where hash <> recomputed or prev_hash is distinct from expected_prev
         or seq <> coalesce(prev_seq, 0) + 1
    $$;
    """)


def downgrade() -> None:
    op.execute("""
    drop function audit.first_broken_seq();
    drop trigger audit_events_chain on audit.audit_events;
    drop function audit.chain(), audit.event_hash(audit.audit_events);
    drop table audit.audit_events;
    drop function platform.accept_invitation(bytea, text, text);
    drop table platform.invitations;
    drop function platform.provision_tenant(text, text, text, text);
    drop trigger memberships_keep_owner on platform.memberships;
    drop function platform.keep_an_owner();
    revoke update (role), delete on platform.memberships from udcp_app;
    alter table platform.memberships drop column email;
    create function platform.provision_tenant(p_slug text, p_name text, p_sub text) returns uuid
    language plpgsql security definer set search_path = pg_catalog, platform as $$
    declare t uuid;
    begin
      insert into platform.tenants (slug, name) values (p_slug, p_name) returning id into t;
      insert into platform.memberships (tenant_id, user_sub, role) values (t, p_sub, 'owner');
      return t;
    end $$;
    revoke all on function platform.provision_tenant(text, text, text) from public;
    grant execute on function platform.provision_tenant(text, text, text) to udcp_app;
    """)
