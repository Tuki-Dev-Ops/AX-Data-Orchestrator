# DB ERD 초안 (P3) — 산출물 4

PostgreSQL 16+ · 상태: 초안

## 공통 규칙
- PK: `uuid`(v7, 시간순 정렬). 외부 노출 ID와 내부 ID가 같다. 엔진 내부 ID는 `engine_refs`에만 둔다.
- 시간: `timestamptz`, 저장은 UTC, 표시는 Asia/Seoul. 모든 행에 `created_at`, `updated_at`을 둔다.
- 낙관적 잠금: 변경 가능한 엔티티에 `row_version int`를 둔다(동시 수정 충돌은 409 `CONFLICT.CONCURRENT_UPDATE`).
- 소프트 삭제: 메타데이터는 `deleted_at`을 쓴다. 감사와 이력 테이블은 **append-only**다(UPDATE/DELETE 권한 회수).
- 스키마 분리:
  - `platform`: 메타데이터
  - `audit`: 감사
  - `stg`, `std`, `dom`, `mart`: 데이터 계층
  - RAW: S3에 둔다.
- 마이그레이션: `database/migrations`에 버전 파일로 둔다. 운영 적용은 승인된 릴리스 파이프라인에서만 한다.
- **`tenant_id uuid NOT NULL`**: 모든 업무 테이블에 둔다. 단일 조직이면 기본값 1개로 쓴다. ADR-0007 결정 전이라도 나중에 컬럼을 추가해 데이터를 이관하는 것보다 지금 넣는 편이 훨씬 싸다.
- **인스턴스 분리**: 메타데이터(`platform`, `audit`)와 데이터 계층(`stg`~`mart`)은 처음부터 **DSN을 분리**한다. 개발 환경에서는 같은 인스턴스를 쓰지만, 운영에서는 별도 인스턴스로 둔다. 대량 MERGE와 분석 쿼리가 jobs 큐, vacuum, WAL, 백업 RPO와 간섭하는 것을 막기 위해서다.

## 1차 리뷰 반영 (2026-12-16, 아키텍처 리뷰 #2·6·14·16·17)
- `jobs`: `retry_of uuid NULL`, `deadline_at`, `heartbeat_at`을 추가한다.
  - 디스패치 부분 인덱스: `(state, next_attempt_at, priority) WHERE state IN ('QUEUED','RETRYING')`
  - 종료된 행은 `jobs_archive`로 월별 이관한다.
- `streams`(CDC 상시 실행, 상태는 04 §2.4b)와 `stream_offsets`(topic, partition, offset — MERGE와 같은 트랜잭션)를 추가한다.
- `pipelines.quarantined`, `pipelines.quarantined_reason`을 추가한다. 격리 단위는 job이 아니라 **파이프라인**이다.
- `pipeline_versions.state`를 추가한다(정의 상태). `runs.state`는 실행 상태만 담는다. 부분 UNIQUE 인덱스 `runs(pipeline_id) WHERE state IN ('RUNNING','PAUSED')`를 둔다.
- `datasets.current_version_id`를 추가한다(blue/green 포인터).
- `engine_refs`: `(owner_type ∈ {connection, pipeline, job, stream}, owner_id, engine, external_id)`로 바꾼다. Airflow DAG와 NiFi Process Group은 pipeline 단위로 매핑한다.
- `outbox`: `state_transitions`와의 FK를 제거한다. secret.rotated처럼 상태 전이가 아닌 이벤트도 발행할 수 있어야 한다. relay는 aggregate_id 단위로 순서대로 처리하고, Kafka key도 aggregate_id로 둔다.
- 누락 테이블을 추가한다:
  - `retry_policies`, `processed_events`(7일), `quality_rules`(quality_results.rule_id 대상)
  - `schedules`, `sessions`, `stream_offsets`
  - `idempotency_keys`: PK를 (scope, principal_id, key)로 둔다.
- `ai_runs`를 `ai_tasks`로 통합한다(11 문서 ERD). `change_requests.ai_task_id` FK를 추가하고, `approvals`와 `ai_approvals`는 `approvals(kind, subject_type, subject_id)` 하나로 통합한다.
- DLQ: 레코드마다 행을 만들지 않고 **청크 단위**(S3 객체 1개 + 행 1개)로 기록한다. `usage_records`는 월 파티션으로 둔다.

## ERD

```mermaid
erDiagram
  tenants ||--o{ users : has
  users }o--o{ roles : user_roles
  roles ||--o{ role_permissions : grants
  users ||--o{ resource_grants : "per-resource"

  providers ||--o{ connections : template_of
  connections ||--o{ secrets : "versioned creds"
  secrets ||--o{ secret_access_logs : audited
  connections ||--o{ connection_tests : tested
  connections ||--o{ usage_records : metered
  connections ||--o{ schemas : discovered
  schemas ||--o{ schema_versions : snapshots

  pipelines ||--o{ pipeline_versions : versioned
  pipeline_versions }o--|| connections : source
  pipeline_versions }o--o| connections : target
  pipelines ||--o{ runs : executes
  runs ||--o{ jobs : contains
  jobs ||--o{ job_steps : steps
  jobs ||--o{ checkpoints : resumes
  jobs ||--o{ engine_refs : "engine id map"
  jobs ||--o{ errors : raises
  jobs ||--o{ dead_letters : dlq

  datasets ||--o{ dataset_versions : versioned
  dataset_versions ||--o{ quality_results : checked
  dataset_versions ||--o{ lineage_edges : "from/to"
  jobs ||--o{ raw_objects : produced
  raw_objects ||--o{ lineage_edges : origin

  ai_runs ||--o{ change_requests : proposes
  change_requests ||--o{ approvals : needs
  ai_memory ||--o{ ai_memory_versions : history
  reports }o--|| dataset_versions : "cites version"

  api_clients ||--o{ api_client_scopes : scoped
  datasets ||--o{ api_publications : published

  state_transitions }o--|| jobs : "entity_type/entity_id (polymorphic)"
  outbox }o--|| state_transitions : emits
  idempotency_keys
  audit_events
```

## 핵심 테이블 (컬럼 수준)

### 상태·이벤트 (모든 상태 머신 공통)
| 테이블 | 주요 컬럼 | 비고 |
|---|---|---|
| state_transitions | id, entity_type(`connection/pipeline/job/quality/ai_run/system`), entity_id, from_state, to_state, reason_code, reason_text, actor_type(`user/system/engine/ai`), actor_id, trace_id, occurred_at | append-only, (entity_type, entity_id, occurred_at) 인덱스 |
| outbox | id, aggregate_type, aggregate_id, event_type, payload jsonb, trace_id, created_at, published_at NULL, attempts | relay가 `published_at IS NULL` 행을 SKIP LOCKED로 처리 |
| idempotency_keys | key, scope(user/client), request_hash, response jsonb, status, expires_at | 같은 키에 다른 request_hash가 오면 422 |

### 작업
| 테이블 | 주요 컬럼 |
|---|---|
| runs | id, pipeline_id, pipeline_version_id, trigger(`manual/schedule/cdc/api/retry`), state(pipeline 상태), started_at, finished_at, trace_id, idempotency_key UNIQUE |
| jobs | id, run_id, kind, engine, state(job 상태), engine_status, attempt, max_attempts, next_attempt_at, lease_owner, lease_until, priority, payload jsonb, result jsonb, error_id, trace_id, quarantined bool |
| job_steps | id, job_id, name, seq, state, started_at, finished_at, records_in, records_out, error_id |
| checkpoints | job_id, step, cursor jsonb(offset/LSN/파일 바이트 위치), committed_at — 원자적 커밋 단위 |
| engine_refs | job_id/connection_id, engine, external_id, external_url — UNIQUE(engine, external_id) |
| errors | 공통 오류 모델(05 문서) 전 컬럼 |
| dead_letters | id, job_id, payload_ref(S3), error_id, created_at, replayed_at, replayed_by |

### 데이터
| 테이블 | 주요 컬럼 |
|---|---|
| raw_objects | id, job_id, connection_id, s3_uri, sha256, bytes, record_count, content_type, encoding, collected_at — **불변** |
| datasets | id, name, layer(`staging/standard/domain/mart`), physical_table, owner_id, classification(`public/internal/confidential/restricted`) |
| dataset_versions | id, dataset_id, version, source_job_id, row_count, checksum, schema_version_id, created_at |
| quality_results | id, dataset_version_id, rule_id, state(`PASSED/WARNING/FAILED/NOT_CHECKED`), metrics jsonb |
| lineage_edges | id, from_type/from_id, to_type/to_id, transform_ref, job_id, run_id — OpenLineage 이벤트와 매핑 |

### 연결·보안 (Integration Hub 지시서 반영)
| 테이블 | 주요 컬럼 |
|---|---|
| providers | id, key, name, service_type, connector_type, auth_methods, default_endpoint, defaults, docs_url, is_preset, cost_model jsonb |
| connections | id, provider_id, name, environment(`development/staging/production`), endpoint, auth_method, config jsonb(**비밀 아님**), state(연결 상태), enabled, approved_by, approved_at, row_version |
| secrets | id, connection_id, environment, version, kek_id, wrapped_dek, nonce, ciphertext, masked jsonb, status(`active/superseded/revoked`), expires_at, created_by, revoked_at, revoked_by — 폐기 시 ciphertext와 wrapped_dek를 파기 |
| secret_access_logs | id, secret_id, connection_id, actor_id, action(`create/rotate/use/reveal/revoke/rekey/denied`), purpose, trace_id, at |
| connection_tests | id, connection_id, result(7종), checks jsonb, latency_ms, http_status, message(마스킹됨), at |
| usage_records | id, connection_id, operation, status, latency_ms, records, bytes, est_cost, at — 월 파티션 |

### AI·변경관리
| 테이블 | 주요 컬럼 |
|---|---|
| ai_runs | id, kind, state(AI 상태), model, prompt_ref, input_dataset_versions uuid[], tokens_in/out, cost, trace_id |
| change_requests | id, origin(`user/ai`), target_connection_id, sql_text, impact jsonb(영향 행 수·잠금·DDL 여부), preview_ref, state(`DRAFT/PENDING_APPROVAL/APPROVED/EXECUTING/APPLIED/ROLLED_BACK/REJECTED`), rollback_sql |
| approvals | id, change_request_id, approver_id, decision, comment, at — 요청자 본인은 승인할 수 없음(4-eyes) |
| ai_memory / ai_memory_versions | id, kind(`semantic/mapping/quality_rule/insight`), subject_ref, content, source_refs, valid_until, acl, version, edited_by — 저장 전 비밀값 스캐너 통과 필수 |

### 감사
`audit.audit_events`: id, actor, action, resource_type, resource_id, before jsonb, after jsonb(마스킹), ip, user_agent, trace_id, at. 해시 체인(`prev_hash`, `hash`)으로 변조를 탐지한다. 월 파티션이며 애플리케이션 롤은 INSERT 권한만 가진다.

## 데이터 계층 저장 위치
| 계층 | 위치 | 형식 | 불변성 |
|---|---|---|---|
| RAW | S3 `raw/{connection}/{yyyy}/{mm}/{dd}/{job_id}/part-*.jsonl.zst` + manifest.json | 원본 그대로 | 불변(Object Lock 권장) |
| STAGING | PG `stg.*` | 타입 캐스팅만 | job별로 덮어쓰기 |
| STANDARD | PG `std.*` | 표준 코드·단위·명명 | 버전 관리 |
| DOMAIN | PG `dom.*` | 엔티티 통합 | 버전 관리 |
| MART | PG `mart.*` (용량 초과 시 ADR-0008 재검토) | 분석용 | 버전 관리 |
| API | `/open/v1` → mart view | — | 게시 버전 고정 |
