COMPOSE = docker compose -f infrastructure/docker/compose.yaml --env-file .env

.PHONY: env up fixtures up-obs down ps logs verify db-roles keycloak-sync migrate api test types ui test-clean ci

env:            ## generate local .env + S3 credentials (dev only)
	scripts/bootstrap-env.sh

up:             ## core: postgres, valkey, s3
	$(COMPOSE) --profile core up -d --wait

fixtures:       ## throwaway source DBs for connection tests (MySQL, ClickHouse, MongoDB, SQL Server)
	$(COMPOSE) --profile fixtures up -d --wait

up-obs:         ## core + observability
	$(COMPOSE) --profile core --profile observability up -d --wait

down:
	$(COMPOSE) --profile core --profile observability --profile fixtures down

ps:
	$(COMPOSE) --profile core --profile observability ps

logs:
	$(COMPOSE) --profile core --profile observability logs -f --tail=100

verify:         ## real connectivity checks against the running stack
	scripts/verify-env.sh

db-roles:       ## apply/refresh the DB role model on an existing DB (idempotent, local admin only)
	set -a && . ./.env && set +a && $(COMPOSE) exec -T -e PG_APP_PASSWORD -e PG_READER_PASSWORD -e PG_MIGRATOR_PASSWORD -e PG_SYSTEM_PASSWORD -e KEYCLOAK_DB_PASSWORD \
	  postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -f /docker-entrypoint-initdb.d/roles.psql'

keycloak-sync:  ## apply identity policy (Google SSO only) to the running Keycloak realm (idempotent)
	set -a && . ./.env && set +a && python3 scripts/keycloak-sync.py

API = cd apps/api-server && set -a && . ../../.env && set +a && uv run

migrate:        ## apply DB migrations (local stack only; never run against production without approval)
	$(API) alembic upgrade head

api:            ## run the control-plane API on 127.0.0.1:8000
	$(API) uvicorn udcp.main:app --host 127.0.0.1 --port 8000 --reload

test:           ## api-server tests against the real local Postgres (needs make up + make migrate); cleans up after
	$(API) pytest -q; status=$$?; $(MAKE) --no-print-directory -C $(CURDIR) test-clean; exit $$status

test-clean:     ## delete workspaces created by tests (development DB only)
	@set -a && . ./.env && set +a && [ "$$APP_ENV" = development ] || { echo "test-clean: APP_ENV must be development"; exit 1; }
	@$(COMPOSE) exec -T postgres sh -c 'psql -X -q -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"' < scripts/test-clean.sql && echo "test-clean: OK"

ci:             ## everything CI checks, against the running local stack (make up first)
	$(MAKE) --no-print-directory migrate keycloak-sync verify test
	cd apps/control-center && npm run build && npx oxlint

types:          ## OpenAPI -> packages/types/api.ts (no server needed)
	$(API) python -c "import json; from udcp.main import app; print(json.dumps(app.openapi(), indent=1))" > ../../packages/types/openapi.json
	npx -y openapi-typescript@7 packages/types/openapi.json -o packages/types/api.ts

ui:             ## Control Center dev server (proxies /api to make api)
	cd apps/control-center && npm run dev

