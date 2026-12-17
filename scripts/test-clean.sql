-- Remove workspaces created by the test suite (slug prefix zz_test_) and their rows. DEVELOPMENT DB ONLY:
-- runs as the postgres superuser inside the local container (make test-clean checks APP_ENV=development).
-- Triggers are skipped (session_replication_role=replica) because keep_an_owner forbids removing the last owner.
-- The legacy pattern matches residue from before the prefix existed (t_/w_ + 12 hex).
\set ON_ERROR_STOP on
begin;
set local session_replication_role = replica;
create temp table gone on commit drop as
  select id from platform.tenants where slug like 'zz\_test\_%' or slug ~ '^(t|w)_[0-9a-f]{12}$';
delete from platform.secret_versions where tenant_id in (select id from gone);
delete from platform.connections    where tenant_id in (select id from gone);
delete from audit.audit_events      where tenant_id in (select id from gone);
delete from platform.invitations    where tenant_id in (select id from gone);
delete from platform.memberships    where tenant_id in (select id from gone);
delete from platform.state_transitions where tenant_id in (select id from gone);
delete from platform.outbox         where tenant_id in (select id from gone);
delete from platform.idempotency_keys where tenant_id in (select id from gone);
delete from platform.jobs           where tenant_id in (select id from gone);
delete from platform.tenants        where id in (select id from gone);
commit;
