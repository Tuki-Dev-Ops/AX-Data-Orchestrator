"""Integration Hub connections and the Secrets Vault store (stage 2a).

- platform.connections: one external source per row. config holds non-secret settings only (endpoint, header
  name, test path); state follows the `connection` state machine (packages/state-machine) via transition().
- platform.secret_versions: envelope-encrypted secrets (AES-256-GCM). Each version has its own DEK, wrapped by the
  environment KEK. The KEK never touches the database (docs/security §3). Rotation adds a version and supersedes
  the old one; destroy (crypto-shred) nulls the ciphertext and wrapped DEK.
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TENANT = "(select platform.current_tenant())"
STATES = ("NOT_CONFIGURED", "CONFIGURED", "CONNECTED", "DEGRADED", "AUTH_FAILED", "CONNECTION_FAILED", "TIMEOUT",
          "RATE_LIMITED", "PERMISSION_DENIED", "DISABLED")


def upgrade() -> None:
    states = ", ".join(f"'{s}'" for s in STATES)
    op.execute(f"""
    create table platform.connections (
      id uuid primary key default gen_random_uuid(),
      tenant_id uuid not null references platform.tenants(id),
      preset text not null check (preset ~ '^[a-z0-9_]{{1,40}}$'),
      name text not null check (length(name) between 1 and 100),
      auth_type text not null check (auth_type in ('api_key', 'bearer', 'basic', 'none')),
      config jsonb not null default '{{}}' check (jsonb_typeof(config) = 'object' and length(config::text) <= 8192),
      state text not null default 'NOT_CONFIGURED' check (state in ({states})),
      last_test jsonb,
      row_version int not null default 1,
      created_by text not null,
      created_at timestamptz not null default now(),
      updated_at timestamptz not null default now(),
      unique (tenant_id, name)
    );
    create index connections_tenant on platform.connections (tenant_id, created_at desc);
    alter table platform.connections enable row level security;
    alter table platform.connections force row level security;
    create policy tenant_isolation on platform.connections
      using (tenant_id = {TENANT}) with check (tenant_id = {TENANT});
    grant select, insert, delete on platform.connections to udcp_app;
    grant update (name, config, state, last_test, row_version, updated_at) on platform.connections to udcp_app;
    grant select, insert, update, delete on platform.connections to udcp_system;

    create table platform.secret_versions (
      id uuid primary key default gen_random_uuid(),
      tenant_id uuid not null references platform.tenants(id),
      connection_id uuid not null references platform.connections(id),
      version int not null check (version >= 1),
      status text not null check (status in ('current', 'superseded', 'destroyed')),
      environment text not null,
      kek_id text,
      wrapped_dek bytea,
      ciphertext bytea,
      hint text check (hint is null or length(hint) <= 16),
      created_by text not null,
      created_at timestamptz not null default now(),
      destroyed_at timestamptz,
      unique (connection_id, version),
      -- destroyed rows keep no key material; live rows must have all of it
      check ((status = 'destroyed') = (ciphertext is null and wrapped_dek is null and kek_id is null))
    );
    create unique index secret_versions_one_current on platform.secret_versions (connection_id) where status = 'current';
    create index secret_versions_tenant on platform.secret_versions (tenant_id, connection_id);
    alter table platform.secret_versions enable row level security;
    alter table platform.secret_versions force row level security;
    create policy tenant_isolation on platform.secret_versions
      using (tenant_id = {TENANT}) with check (tenant_id = {TENANT});
    grant select, insert, delete on platform.secret_versions to udcp_app;
    grant update (status, kek_id, wrapped_dek, ciphertext, destroyed_at) on platform.secret_versions to udcp_app;
    grant select, insert, update, delete on platform.secret_versions to udcp_system;
    """)


def downgrade() -> None:
    op.execute("""
    drop table platform.secret_versions;
    drop table platform.connections;
    """)
