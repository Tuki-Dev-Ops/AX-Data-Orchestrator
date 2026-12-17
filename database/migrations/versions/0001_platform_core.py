"""platform core: tenants, jobs, state_transitions, outbox, idempotency_keys with tenant RLS (ADR-0007)."""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TENANT_TABLES = ("jobs", "state_transitions", "outbox", "idempotency_keys")
# Unset or reset app.tenant_id -> NULL -> no row matches and WITH CHECK rejects writes (fail-closed).
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("""
    create table platform.tenants (
      id uuid primary key default gen_random_uuid(),
      slug text not null unique check (slug ~ '^[a-z][a-z0-9_]{1,40}$'),
      name text not null,
      state text not null default 'ACTIVE',
      created_at timestamptz not null default now()
    );

    create table platform.jobs (
      id uuid primary key default gen_random_uuid(),
      tenant_id uuid not null references platform.tenants(id),
      run_id uuid,
      kind text not null,
      engine text,
      state text not null default 'QUEUED',
      engine_status text,
      attempt int not null default 0,
      max_attempts int not null default 3 check (max_attempts >= 1),
      next_attempt_at timestamptz not null default now(),
      deadline_at timestamptz,
      heartbeat_at timestamptz,
      lease_owner text,
      lease_until timestamptz,
      priority int not null default 100,
      payload jsonb not null default '{}',
      result jsonb,
      error_id uuid,
      retry_of uuid references platform.jobs(id),
      trace_id text,
      quarantined boolean not null default false,
      row_version int not null default 1,
      created_at timestamptz not null default now(),
      updated_at timestamptz not null default now(),
      check (state in ('QUEUED','WAITING_APPROVAL','INITIALIZING','RUNNING','COMPLETED','RETRYING',
                       'FAILED','TIMEOUT','CANCELLED'))
    );
    create index jobs_dispatch on platform.jobs (state, next_attempt_at, priority)
      where state in ('QUEUED', 'RETRYING');
    create index jobs_lease_expiry on platform.jobs (lease_until) where state in ('INITIALIZING', 'RUNNING');
    create index jobs_tenant on platform.jobs (tenant_id);

    create table platform.state_transitions (
      id bigint generated always as identity primary key,
      tenant_id uuid not null references platform.tenants(id),
      entity_type text not null,
      entity_id uuid not null,
      from_state text not null,
      to_state text not null,
      reason_code text,
      reason_text text,
      actor_type text not null check (actor_type in ('user', 'system', 'ai', 'engine')),
      actor_id text,
      trace_id text,
      created_at timestamptz not null default now()
    );
    create index state_transitions_entity on platform.state_transitions (entity_type, entity_id, created_at);

    -- no FK to aggregates on purpose: outbox outlives them (ERD review)
    create table platform.outbox (
      id bigint generated always as identity primary key,
      tenant_id uuid not null references platform.tenants(id),
      aggregate_type text not null,
      aggregate_id uuid not null,
      event_type text not null,
      payload jsonb not null,
      trace_id text,
      created_at timestamptz not null default now(),
      published_at timestamptz
    );
    create index outbox_unpublished on platform.outbox (id) where published_at is null;

    create table platform.idempotency_keys (
      tenant_id uuid not null references platform.tenants(id),
      scope text not null,
      principal_id text not null,
      key text not null,
      request_hash text not null,
      status text not null default 'IN_PROGRESS' check (status in ('IN_PROGRESS', 'COMPLETED')),
      response jsonb,
      expires_at timestamptz not null default now() + interval '24 hours',
      created_at timestamptz not null default now(),
      primary key (tenant_id, scope, principal_id, key)
    );
    """)
    for t in TENANT_TABLES:
        op.execute(f"""
        alter table platform.{t} enable row level security;
        alter table platform.{t} force row level security;
        create policy tenant_isolation on platform.{t}
          using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT});
        """)
    # A tenant only sees its own tenants row; provisioning goes through a separate admin path.
    op.execute(f"""
    alter table platform.tenants enable row level security;
    alter table platform.tenants force row level security;
    create policy tenant_self on platform.tenants using (id = {CURRENT_TENANT});
    """)


def downgrade() -> None:
    op.execute("drop table platform.idempotency_keys, platform.outbox, platform.state_transitions, "
               "platform.jobs, platform.tenants")
