# UDCP 비판적 점검 리포트 (2026-12-16)

**점검 범위**
- 실제 실행: 인프라, API, UI, Airbyte
- 코드·설계 점검: 작성자 직접 점검 1회 + 독립 리뷰 3회(아키텍처, 보안, DB)
- 각 항목의 근거 수준
  - ✅확인: 이번에 실행이나 쿼리로 직접 확인했다.
  - 📄리뷰: 리뷰어가 코드를 읽고 지적했다. 실행으로 확인하지는 않았다.

---

## 1. 결론

**지금 있는 것은 Phase 1b 골격뿐이다.** 동작하는 코드는 439줄이다. 이 범위 안에서는 모두 실제로 돌고 테스트도 통과한다. 반면 설계 문서는 그보다 훨씬 큰 시스템을 약속한다. 문제는 그 큰 시스템을 받칠 **토대 네 가지가 아직 틀려 있다**는 점이다. 이 상태로 Phase 2(Integration Hub, Vault) 코드를 올리면, 나중에 고칠 때 전부 다시 써야 한다.

| # | 토대 | 문제 | 근거 |
|---|---|---|---|
| 1 | **DB 롤** | 앱 롤(`udcp_app`)이 테이블 소유자이면서 마이그레이션 실행자다. 소유자는 RLS를 끄거나 정책을 지울 수 있다. 그래서 SQL 인젝션 한 번이면 테넌트 격리가 무너진다 | ✅ platform 테이블 6개가 모두 `udcp_app` 소유 |
| 2 | **인증** | 인증이 전혀 없다. 요청이 어느 테넌트인지 판별할 수단이 없어서, `tenant_session`을 올바르게 호출하는 라우트를 만들 수 없다. 로드맵은 Keycloak을 Phase 8로 미뤄 두었다 | ✅ 모든 엔드포인트가 무인증으로 200 응답 |
| 3 | **job 처리** | RLS 때문에 테넌트 구분 없는 전역 디스패처는 0행을 본다. 또 `transition()`은 lease·attempt·result 컬럼을 함께 갱신하지 못한다. 그래서 worker를 만들면 state를 직접 쓰게 되고, 이는 Hard rule 4 위반이다 | 📄 아키텍처·DB 리뷰가 각각 지적 |
| 4 | **수집 경로** | 두 문서가 서로 모순된다. ADR-0005 갱신본은 Airbyte를 기본 동기화 엔진으로 정했지만, 로드맵은 여전히 Phase 2–3에 내장 `fetch`를 만들고 Airbyte는 "선택, ELv2 법무 검토 후"로 둔다 | ✅ 문서 대조 |

**권장 순서**: 위 4개를 먼저 고친다(마이그레이션 0002, 인증 의존성, transition 확장, ADR 하나) → CI를 만든다 → 그다음 connections와 vault에 들어간다.

---

## 2. 실행 결과 (✅ 모두 이번에 실행)

| 항목 | 결과 |
|---|---|
| compose 컨테이너 8개 | 모두 Up (postgres, valkey, s3는 healthy) |
| `make verify` | 17 PASS / 0 FAIL / 0 SKIPPED |
| `make migrate` | 0001 head, 변경 없음 |
| `make test` | 27 PASS. 경고 1건: Starlette TestClient의 httpx deprecation |
| `make types` | OpenAPI → `packages/types/api.ts` 생성 성공 |
| control-center | `npm run build` 통과(tsc 포함), oxlint 0건 |
| UI → API → Postgres | `127.0.0.1:5173/api/v1/health` 200 HEALTHY, X-Trace-Id 전파 |
| Airbyte | `make airbyte-ui` → `/api/v1/health` 200 `{"available":true}` |
| 열린 포트 | 프로젝트 포트는 모두 127.0.0.1에 바인딩된다. **예외는 kind의 `0.0.0.0:18000`**. `0.0.0.0:80`은 이 프로젝트와 무관한 시스템 프로세스다(root 소유) |

실행 중 발견한 결함:
- ✅ 404와 405 응답이 공통 오류 모델이 아니다. FastAPI 기본값인 `{"detail":"Not Found"}`가 그대로 나간다(05 문서 위반).
- ✅ 500 응답에 `X-Trace-Id` 헤더가 없다. body에는 trace_id가 있다. catch-all 핸들러가 미들웨어 바깥에서 돌기 때문이다.
- ✅ DB 장애 시 health가 502를 반환한다. 맞는 코드는 503이다. 또 liveness와 readiness가 하나의 엔드포인트로 합쳐져 있다.
- ✅ `/api/v1/docs`와 `/openapi.json`이 무인증으로 공개되어 있다.

---

## 3. P0 — Phase 2 코드 전에 반드시

### 3.1 DB 롤 분리 (보안 C2, DB P0, 아키텍처 P0: 세 리뷰 모두 지적)
- **현재 구조**
  - `udcp_app`이 스키마를 소유하고 마이그레이션도 실행한다(`01-roles-schemas.sh`, `database/migrations/env.py`).
  - FORCE RLS는 실수만 막는다. 공격은 막지 못한다.
  - "audit에는 INSERT만 허용"이라는 규칙(ERD, security §9)도 소유자에게는 강제할 수 없다.
  - `verify-env.sh`의 "app owns platform schema" 검사는 이 잘못된 구조를 정상으로 통과시키고 있다.
- **고칠 방향**

  | 롤 | 속성 | 용도 |
  |---|---|---|
  | `udcp_owner` | NOLOGIN | 객체를 소유한다 |
  | `udcp_migrator` | owner의 멤버 | Alembic 전용 |
  | `udcp_app` | DML만 | API 런타임 |
  | `udcp_system` | BYPASSRLS, 별도 자격증명 | 디스패처, outbox relay, reaper, 만료 정리. API 프로세스에서는 접근할 수 없어야 한다 |

- **테스트 추가**: 앱 롤로 `ALTER TABLE … DISABLE ROW LEVEL SECURITY`를 실행하면 실패해야 한다.

### 3.2 테넌트 생성 권한 (DB P0, 아키텍처 P1)
- ✅ `tenant_self` 정책은 USING만 있다. 그래서 WITH CHECK도 같은 식이 된다. 결과적으로 아무 세션이나 GUC에 새 UUID를 넣으면 테넌트를 만들 수 있다. 테스트 `conftest.make_tenant`가 실제로 이 방식을 쓴다.
- **고칠 방향**
  - 정책을 `FOR SELECT`로 한정한다.
  - 생성은 provisioning 경로(system 롤)로만 하게 한다.
  - 테스트도 그 경로로 테넌트를 만들게 바꾼다.

### 3.3 인증과 테넌트 컨텍스트 (보안 C1, 아키텍처 P0)
- **현재**: `tenant_session(tenant_id)`가 평범한 인자를 받는다. 앞으로 어떤 라우트든 요청 값을 이 인자에 넣는 순간 테넌트 간 우회가 된다.
- **고칠 방향**
  - OIDC JWT 검증(서명, iss, aud, exp) 의존성을 만들고, `Principal(tenant_id, roles)`를 반환하게 한다.
  - 요청당 tenant session 의존성(unit of work)을 둔다.
  - 기본값은 deny로 하고, 의존성이 없는 라우트를 잡아내는 테스트를 추가한다.
  - **Keycloak 전체가 아니라 토큰 검증과 RBAC만 Phase 1b–2로 당긴다.** MFA와 하드닝은 Phase 8에 그대로 둔다.

### 3.4 job 처리 토대 (아키텍처 P0, DB P1)
- 디스패처 방식을 지금 정한다. 둘 중 하나다.
  - (a) `udcp_system` 전역 디스패치 + 테넌트 공정성·쿼터
  - (b) 테넌트별 라운드로빈
- `transition()` 확장
  - 화이트리스트로 허용한 `set={컬럼: 값}`을 받는다.
  - raw SQL 문자열인 `extra_where`를 타입이 있는 `lease_owner` fence로 바꾼다. 지금 구조라면 worker 호출부마다 SQL 문자열을 반복하게 된다.
- lease에 fencing 토큰(정수)을 추가한다. 같은 worker가 lease 만료 뒤에 그 lease를 재사용하는 것을 막기 위해서다.
- 디스패치 인덱스 형태를 바꾼다: `(priority, next_attempt_at) WHERE state IN ('QUEUED','RETRYING')`. 지금 형태는 정렬 단계를 강제한다.

### 3.5 Outbox 이벤트 유실 가능성 (DB P0)
- **위험**: identity id는 커밋 순서와 일치하지 않는다. 그래서 relay가 "id > 마지막으로 본 값" 방식으로 읽으면, 늦게 커밋된 행을 **영구히 놓친다**.
- **고칠 방향**: `published_at IS NULL … FOR UPDATE SKIP LOCKED` 폴링으로 읽는다. aggregate별 순서가 필요하면 `aggregate_seq`를 둔다.
- **추가 필요**
  - payload를 04 문서 계약(entity_type, actor, occurred_at, trace_id, CloudEvents)에 맞춘다.
  - `attempts` 컬럼을 추가한다.
  - `pg_notify`를 쓴다.

### 3.6 수집 경로 결정 (아키텍처 P0)
- **문제**: Airbyte destination은 PG에 직접 쓴다. 이 경로는 RAW-in-S3 불변성, sha256 lineage, 체크포인트 커밋 순서(retry-recovery §3)를 모두 우회한다.
- **권장**: 역할을 나눈다.
  - 내장 Connector는 test, preview, schema만 맡는다.
  - 대량 동기화는 Airbyte → S3 RAW destination → UDCP 처리기 경로로 보낸다.
  - 그리고 Phase 3에서 내장 `fetch`를 뺀다.
- **ELv2 법무 검토**는 미해결이다. 외부 고객에게 제공할 계획이라면 이 결정보다 먼저 해야 한다.

---

## 4. 덜 적용된 기술 (설계에 있는데 코드에 없는 것)

| 기술 | 설계 위치 | 현재 | 우선 |
|---|---|---|---|
| OpenTelemetry SDK(FastAPI, SQLAlchemy 계측, OTLP) | roadmap 1b, 01 | ✅ 의존성조차 없다. trace_id를 자체 생성하고, 로그도 JSON이 아니다. §15-11(Tempo와 Loki를 trace_id 하나로 잇기)은 불가능하다 | P1 |
| 공통 오류 모델 완성 | 05 §3 | ✅ 404/405 미적용. 📄 NOT_FOUND 코드가 없어 422로 처리한다. 📄 DB 예외(unique, deadlock, 40001)가 모두 500이 되고, 직렬화 실패 시 재시도가 없다 | P1 |
| 멱등성 키 | 01, retry-recovery | 테이블만 있다. 미들웨어와 만료 정리가 없다. IN_PROGRESS 상태로 남은 키를 넘겨받는 장치도 없다 | 첫 POST와 함께 |
| 감사 로그(audit_events, 해시 체인) | security §9, ERD | `audit` 스키마는 비어 있다. 거부된 전이가 기록되지 않는다 | P1 |
| 테넌트별 데이터 계층 스키마와 롤 | ADR-0007 | 📄 init이 공유 `stg/std/dom/mart`를 만들고 reader에게 mart 전체 SELECT를 준다. SQL Studio를 만들면 테넌트 간 조회가 가능해진다 | P1 |
| worker 배포 단위 | ADR-0003 | 없다 | P0(3.4)와 함께 |
| import-linter 모듈 경계 | ADR-0003 | 없다 | P1 |
| 속성 기반 테스트(hypothesis) | 04 §4 | 의존성만 있고 사용하지 않는다 | P1 |
| OpenAPI 응답 모델 | 01 | `response_model`이 없다. 그래서 UI가 타입을 손으로 정의하고, 생성된 `api.ts`에는 스키마가 없다 | P1 |
| 이미지 digest 고정 | infrastructure TODO | ✅ 6개가 `:latest`다. postgres:17과 valkey:8은 메이저 버전만 고정되어 있다 | P1 |
| 백업과 복구 리허설(RPO 5분) | retry-recovery §6 | 미구성 | Phase 8 전에 dev 리허설 1회 |

## 5. 꼭 있어야 하는데 없는 것

| 항목 | 이유 | 근거 |
|---|---|---|
| **CI**(ruff, pytest+실제 Postgres, `npm run build`, OpenAPI drift, `uv sync --frozen`/`npm ci`, pip-audit/npm audit) | "테스트 없이 완료 주장 금지" 규칙을 사람 손에만 맡기고 있다 | ✅ `.github` 없음 |
| **첫 커밋** | git init만 했다. `.gitignore`가 아직 아무것도 지켜 주지 않는다 | ✅ 커밋 0개 |
| **README** | 처음 보는 사람을 위한 실행 순서(`make env` → `up` → `migrate` → `test`)가 없다 | ✅ 없음 |
| **ruff, mypy, pre-commit** | 정적 검사가 없다 | ✅ 설정 없음 |
| **DB 롤 타임아웃** | `udcp_app`의 statement, lock, idle_in_transaction 타임아웃이 모두 0이다. 트랜잭션 하나가 멈추면 jobs 큐 전체가 막힌다 | 📄 DB 리뷰가 실제 조회 |
| **커넥션 풀 크기 명시** | pool_size를 지정하지 않았다. max_connections는 100이다 | 📄 |
| **프로젝트 단위 `.claude` 권한 deny** | `.env`와 `.local/`을 읽지 못하게 막는 설정이 없다. 에이전트가 읽으면 claude-mem 저장소와 외부 모델로 비밀이 흘러갈 수 있다(Hard rule 2) | 📄 보안 H5 |
| **API 전용 env 분리** | `make api`와 `make test`가 `.env` 전체를 불러온다. admin 비밀번호, S3 키, Grafana 비밀번호, **Vault KEK**까지 API 프로세스 환경에 들어간다 | ✅ Makefile `set -a; . ../../.env` |

## 6. 보안 추가 지적 (📄 보안 리뷰, 중요도 순)

- **H3**: 검증 오류의 `technical_detail`이 `str(err.errors())`를 담는다. 여기에는 **입력값**이 들어 있다. 비밀 같지 않은 필드명으로 들어온 비밀은 regex redaction을 통과한다. Vault 엔드포인트를 만들기 전에 `input`과 `ctx`를 반드시 제거해야 한다.
- **H4**: kind의 `0.0.0.0:18000`. 클러스터를 다시 만들 때 `listenAddress: 127.0.0.1`로 바꾸고, Airbyte 관리자 비밀번호를 교체한다.
- **H5**: gstack의 `codex_reviews`가 켜져 있다. gstack 리뷰를 실행하면 코드가 OpenAI로 전송된다.
- **M3/M4**: redaction이 빠뜨리는 것
  - OTel collector가 3개 키만 지우고, metrics 파이프라인은 다루지 않는다.
  - `redis://:pw@` 형식, Cookie, AWS secret key, 로그의 `extra=` 속성이 빠진다.
- **M5**: 개발용 KEK가 `.env` 안에 있다. Vault 모듈만 읽는 파일로 분리한다. `s3.json`은 권한이 0644다.
- **M6**: Postgres 설정
  - `log_min_duration_statement`이 slow query를 리터럴째 남긴다. `log_parameter_max_length=0`을 권장한다.
  - `POSTGRES_INITDB_ARGS=--data-checksums`는 데이터가 생기기 전인 지금이 가장 싸다.
- **M7**: `npx -y openapi-typescript@7`이 lockfile 밖에서 실행된다.

## 7. 리팩토링 (코드가 작은 지금 해야 싸다)

| 대상 | 현재 | 변경 |
|---|---|---|
| 구조 | 평평한 `udcp/*.py` | `udcp/core/`(config, db, errors, redact, state_machine, observability), `udcp/modules/{integration,vault,jobs}/`(router, service, repo), `udcp/api/deps.py` |
| 앱 생성 | import 시점에 엔진을 만들고, `127.0.0.1`이 하드코딩되어 있다 | `create_app()` factory, 지연 생성 엔진, `PG_HOST` 설정 |
| 런타임 파일 | `parents[3]`로 `packages/*.json`을 읽는다. 컨테이너와 wheel에서 깨진다 | 빌드할 때 package data로 복사한다 |
| 동기/비동기 | 섞이기 직전이다 | **sync SQLAlchemy와 sync route로 확정**한다. async는 SSE와 LISTEN/NOTIFY에만 쓴다. 풀 크기를 스레드풀 크기에 맞춘다 |
| 테스트 | `test_job_exhaustive…`가 `allowed()`를 그대로 재구현한다(실패할 수 없는 테스트). 테스트가 state를 직접 쓴다. 테스트 데이터가 계속 쌓인다(📄 jobs 40행) | 손으로 쓴 정답 전이표와 비교한다. claim API를 거치게 한다. 테스트마다 정리한다. 카탈로그 전체에 대해 problem+json 계약 테스트를 돌린다 |
| 문서 불일치 | ADR-0007은 "테넌트 미설정 시 실패"라고 하지만, 실제로는 0행을 반환한다(조용한 실패). ERD와 코드의 컬럼명, 오류 코드도 다르다(`CONFLICT.CONCURRENT_UPDATE`와 `STATE_CHANGED`) | 권장: 정책에 `platform.current_tenant()`를 쓴다. 미설정이면 **raise**하게 해서, 빠뜨린 `tenant_session`이 "데이터 없음"으로 숨지 않게 한다 |
| 로드맵 상태 | Phase 0 "승인 대기", 1b "스택 결정 필요"가 그대로다 | 갱신한다. AGENTS.md는 이미 갱신되어 있다(아키텍처 리뷰의 "stale" 지적은 틀렸다) |
| 빈 폴더 | `apps/api-docs/`가 비어 있다 | 삭제한다 |
| Python 버전 | 목표는 3.12인데 venv는 3.13이다 | `.python-version`을 고정한다 |

## 8. 줄여야 할 것 (현 단계에 과설계)

📄 아키텍처 리뷰가 제안한 것으로, 작성자도 동의한다.
- **`system` 상태 머신 삭제**: 컴포넌트 health는 저장할 상태가 아니라 관측값이다. Prometheus 알람으로 충분하다.
- **`connection`의 실패 상태 9개를 줄이기**: 상태는 `{NOT_CONFIGURED, CONFIGURED, DISABLED}`로 두고, 실패 종류는 `last_test_result` 컬럼에 담는다. 지금은 사실상 모든 상태가 서로 오가는 그물망이다.
- **`ai_task`, `ai_assignment`, `stream` 머신과 문서 11의 멀티 AI 상세 보류**: 각각 별도 제품 수준의 범위다. Phase 5의 단일 Provider 계약만 남긴다.
- **`packages/contracts` 삭제**: 백엔드가 Python뿐이므로 계약은 Python Protocol로 둔다. TS 타입은 OpenAPI에서 생성한다.
- **20개 메서드짜리 `EngineAdapter` 축소**: 공통 부분은 health, submit, status, cancel로 줄이고 나머지는 엔진별 확장으로 뺀다.
- **`jobs.quarantined` 삭제**: ERD는 격리 단위를 파이프라인으로 정했다.
- **UUID v4를 v7로 교체**: 데이터가 없는 지금 `postgres:18`의 `uuidv7()`로 바꾸는 것을 고려한다. jobs와 outbox의 인덱스 지역성 때문이다.

## 9. 권장 실행 순서

1. **마이그레이션 0002**
   - 롤 분리(owner, migrator, app, system)
   - tenants 정책을 SELECT 전용으로 바꾸고 provisioning 경로 추가
   - `current_tenant()`가 raise하게 변경
   - 롤 타임아웃, 누락 인덱스, CHECK 보강
   - 앱 롤 권한 회수: state_transitions와 audit에 대한 UPDATE/DELETE
2. **앱 토대**: `create_app`, Principal 의존성(OIDC 검증), 요청당 세션, 오류 매퍼(404/405, DB, NOT_FOUND), OTel, 검증 오류 `input` 제거, `/livez`와 `/readyz`
3. **job 토대**: `transition(set=…, fence=…)`, claim, reaper, outbox relay(`udcp_system`)
4. **CI, README, 첫 커밋**
5. **ADR-0008**: 수집 경로(Airbyte와 내장 Connector의 역할), ELv2 판단
6. 그다음 Phase 2: connections와 Vault

## 10. 사용자 결정이 필요한 것

| 결정 | 선택지 | 권장 |
|---|---|---|
| 수집 경로 | Airbyte 중심 / 내장 Connector 중심 / 둘 다 | Airbyte로 대량 동기화, 내장 Connector는 test·preview·schema |
| 외부 고객 대상 여부 | 사내 전용 / 외부 고객 | 외부 고객이라면 ELv2 법무 검토가 선행 조건이다 |
| 인증 도입 시점 | Phase 8 유지 / 1b–2로 당김 | 토큰 검증과 RBAC만 당긴다 |
| 과설계 축소(§8) | 유지 / 축소 | 축소 |
| gstack `codex_reviews` | 유지 / 끔 | 끔(Hard rule 2와 6) |
| 첫 커밋 | 지금 / 0002 이후 | 지금(현재 상태를 기준점으로) |

---

### 리뷰어 주장 중 바로잡은 것
- DB 리뷰는 "동시 전이 테스트가 없다"고 했다. 틀렸다. `test_concurrent_transitions_exactly_one_wins`가 실제 행 잠금 경합으로 검증하고 있다.
- 아키텍처 리뷰는 "AGENTS.md가 '스택 미결정'으로 남아 있다"고 했다. 틀렸다. 이미 갱신되어 있다. 로드맵 상태 열은 실제로 갱신되지 않았다.
- 보안 리뷰가 든 줄 번호 일부는 실제와 맞지 않는다(예: Makefile은 45줄인데 `Makefile:288`을 인용). 지적 내용은 파일 단위로 확인했다.

### 이번에 하지 않은 것
- EXPLAIN 분석(데이터 40행이라 의미가 없다)
- pip-audit와 npm audit
- Airbyte 클러스터 내부 보안 설정
- 부하 테스트
- 브라우저 렌더링 확인
- `prototypes/` 재검토
