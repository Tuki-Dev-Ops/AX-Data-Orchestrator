#!/usr/bin/env bash
# Real connectivity + privilege checks against the running stack. Exit non-zero on any failure.
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
C="docker compose -f infrastructure/docker/compose.yaml --env-file .env"
fail=0
check() { if eval "$2" >/dev/null 2>&1; then echo "PASS  $1"; else echo "FAIL  $1"; fail=1; fi; }
deny()  { if eval "$2" >/dev/null 2>&1; then echo "FAIL  $1 (was allowed)"; fail=1; else echo "PASS  $1"; fi; }

pg() { PGPASSWORD="$2" psql "host=127.0.0.1 port=$PG_PORT dbname=$PG_DATABASE user=$1" -v ON_ERROR_STOP=1 -tAc "$3"; }

own() { pg udcp_migrator "$PG_MIGRATOR_PASSWORD" "set role udcp_owner; $1"; }  # DDL only via migrator -> owner
check "postgres: app role connects"             "pg udcp_app '$PG_APP_PASSWORD' 'select 1'"
check "postgres: system role connects"          "pg udcp_system '$PG_SYSTEM_PASSWORD' 'select 1'"
check "postgres: migrator creates as owner"     "own 'create table platform._probe(id int); drop table platform._probe'"
deny  "postgres: app has no DDL"                "pg udcp_app '$PG_APP_PASSWORD' 'create table platform._probe(id int)'"
deny  "postgres: app cannot disable RLS"        "pg udcp_app '$PG_APP_PASSWORD' 'alter table platform.jobs disable row level security'"
check "postgres: wal_level=logical (CDC ready)" "[ \"\$(pg udcp_app '$PG_APP_PASSWORD' 'show wal_level')\" = logical ]"
check "postgres: reader can read mart"          "own 'create table if not exists mart._probe(id int)' && pg udcp_reader '$PG_READER_PASSWORD' 'select count(*) from mart._probe'"
deny  "postgres: reader cannot write mart"      "pg udcp_reader '$PG_READER_PASSWORD' 'insert into mart._probe values (1)'"
deny  "postgres: reader cannot read platform"   "own 'create table if not exists platform._probe(id int)' && pg udcp_reader '$PG_READER_PASSWORD' 'select 1 from platform._probe'"
deny  "postgres: reader cannot lift read-only"  "pg udcp_reader '$PG_READER_PASSWORD' 'set default_transaction_read_only=off; create table mart._evil(id int)'"
own 'drop table if exists mart._probe; drop table if exists platform._probe' >/dev/null 2>&1
deny  "postgres: wrong password rejected"       "pg udcp_app wrong 'select 1'"

check "valkey: auth + ping"     "$C exec -T valkey sh -c 'valkey-cli -a \"\$VALKEY_PASSWORD\" --no-auth-warning ping' | grep -q PONG"
deny  "valkey: no-auth rejected" "$C exec -T valkey valkey-cli ping | grep -q PONG"

s3() { AWS_ACCESS_KEY_ID="$1" AWS_SECRET_ACCESS_KEY="$2" AWS_DEFAULT_REGION=us-east-1 \
  uv run --quiet --no-project --with boto3 python -c "import boto3; c=boto3.client('s3',endpoint_url='http://127.0.0.1:$S3_PORT'); $3"; }
check "s3: bucket + put/get/delete object" "s3 '$S3_ACCESS_KEY' '$S3_SECRET_KEY' \"
try: c.create_bucket(Bucket='$S3_BUCKET_RAW')
except c.exceptions.BucketAlreadyOwnedByYou: pass
c.put_object(Bucket='$S3_BUCKET_RAW',Key='_probe',Body=b'ok'); assert c.get_object(Bucket='$S3_BUCKET_RAW',Key='_probe')['Body'].read()==b'ok'; c.delete_object(Bucket='$S3_BUCKET_RAW',Key='_probe')\""
deny  "s3: wrong secret rejected" "s3 '$S3_ACCESS_KEY' wrong 'c.list_buckets()'"

KC="http://127.0.0.1:$KEYCLOAK_PORT"
check "keycloak: realm udcp issuer"      "curl -fsS $KC/realms/udcp/.well-known/openid-configuration | grep -q '\"issuer\":\"$KC/realms/udcp\"'"
check "keycloak: signing keys published" "curl -fsS $KC/realms/udcp/protocol/openid-connect/certs | grep -q RS256"
deny  "keycloak: password grant off for console client" "curl -fsS -d grant_type=password -d client_id=udcp-console -d username=x -d password=x $KC/realms/udcp/protocol/openid-connect/token"
AUTHZ="$KC/realms/udcp/protocol/openid-connect/auth?client_id=udcp-console&response_type=code&scope=openid&redirect_uri=http%3A%2F%2F127.0.0.1%3A5173%2Fcallback&code_challenge=verifyverifyverifyverifyverifyverifyverify12&code_challenge_method=S256"
# Login policy (scripts/keycloak-sync.py): password form only in development without Google credentials.
if [ "$APP_ENV" = development ] && [ -z "${GOOGLE_CLIENT_ID:-}" -o -z "${GOOGLE_CLIENT_SECRET:-}" ]; then
  check "keycloak: dev password login shown (development, no Google)" "curl -fsS '$AUTHZ' | grep -q kc-form-login"
else
  deny  "keycloak: no password form (Google only)" "curl -fsS '$AUTHZ' | grep -q kc-form-login"
fi
check "mailpit: UI up (dev SMTP sink)"   "curl -fsS http://127.0.0.1:$MAILPIT_PORT/api/v1/info"

if $C ps --services --status running | grep -q grafana; then
  # Loki reports ready ~15s after start; wait instead of failing a fresh stack.
  for _ in $(seq 30); do curl -fsS "http://127.0.0.1:$LOKI_PORT/ready" >/dev/null 2>&1 && break; sleep 2; done
  check "grafana: health"     "curl -fsS http://127.0.0.1:$GRAFANA_PORT/api/health"
  check "prometheus: ready"   "curl -fsS http://127.0.0.1:$PROMETHEUS_PORT/-/ready"
  check "loki: ready"         "curl -fsS http://127.0.0.1:$LOKI_PORT/ready"
  check "otel: accepts OTLP log" "curl -fsS -H 'Content-Type: application/json' http://127.0.0.1:$OTEL_HTTP_PORT/v1/logs -d '{\"resourceLogs\":[{\"resource\":{\"attributes\":[{\"key\":\"service.name\",\"value\":{\"stringValue\":\"udcp-verify\"}}]},\"scopeLogs\":[{\"logRecords\":[{\"body\":{\"stringValue\":\"verify-env probe\"}}]}]}]}'"
  sleep 8  # collector batch + loki ingest
  check "loki: probe log arrived via otel" "curl -fsS -G http://127.0.0.1:$LOKI_PORT/loki/api/v1/query_range --data-urlencode 'query={service_name=\"udcp-verify\"}' --data-urlencode 'since=10m' | grep -q 'verify-env probe'"
fi
exit $fail
