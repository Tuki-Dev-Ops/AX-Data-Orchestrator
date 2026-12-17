"""Users belong to tenants (memberships). Self-service tenant creation through narrow SECURITY DEFINER functions.

The app role still cannot insert tenants or memberships directly (0002). It can only:
  - platform.provision_tenant(slug, name, sub): create a NEW tenant with the caller as its owner
  - platform.memberships_of(sub): list the tenants a verified user belongs to (needed before a tenant is chosen)
`sub` comes from a verified OIDC token (udcp.auth); the DB trusts the API for identity, not for tenant scope.
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TENANT = "(select platform.current_tenant())"


def upgrade() -> None:
    op.execute(f"""
    create table platform.memberships (
      tenant_id uuid not null references platform.tenants(id),
      user_sub text not null check (length(user_sub) between 1 and 255),
      role text not null check (role in ('owner', 'admin', 'editor', 'viewer')),
      created_at timestamptz not null default now(),
      primary key (tenant_id, user_sub)
    );
    create index memberships_user on platform.memberships (user_sub);
    alter table platform.memberships enable row level security;
    alter table platform.memberships force row level security;
    create policy tenant_isolation on platform.memberships
      using (tenant_id = {TENANT}) with check (tenant_id = {TENANT});
    grant select on platform.memberships to udcp_app;
    grant select, insert, update, delete on platform.memberships to udcp_system;

    -- SECURITY DEFINER functions run as udcp_owner, which FORCE RLS still restricts; these owner-only
    -- policies are the single doorway, reachable only through the functions below (owner is NOLOGIN).
    create policy owner_provision on platform.tenants for insert to udcp_owner with check (true);
    create policy owner_lookup on platform.tenants for select to udcp_owner using (true);
    create policy owner_provision on platform.memberships for insert to udcp_owner with check (true);
    create policy owner_lookup on platform.memberships for select to udcp_owner using (true);

    create function platform.provision_tenant(p_slug text, p_name text, p_sub text) returns uuid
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
      insert into platform.memberships (tenant_id, user_sub, role) values (t, p_sub, 'owner');
      return t;
    end $$;

    create function platform.memberships_of(p_sub text)
    returns table (tenant_id uuid, slug text, name text, role text)
    language sql stable security definer set search_path = pg_catalog, platform as $$
      select m.tenant_id, t.slug, t.name, m.role
        from platform.memberships m join platform.tenants t on t.id = m.tenant_id
       where m.user_sub = p_sub and t.state = 'ACTIVE'
       order by m.created_at
    $$;

    revoke all on function platform.provision_tenant(text, text, text), platform.memberships_of(text) from public;
    grant execute on function platform.provision_tenant(text, text, text), platform.memberships_of(text) to udcp_app;
    """)


def downgrade() -> None:
    op.execute("""
    drop function platform.memberships_of(text), platform.provision_tenant(text, text, text);
    drop policy owner_lookup on platform.tenants;
    drop policy owner_provision on platform.tenants;
    drop table platform.memberships;
    """)
