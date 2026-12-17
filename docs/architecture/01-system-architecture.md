# 01. 전체 시스템 아키텍처 · 계층별 책임 · 서비스 간 통신

산출물 1·2·3 · 상태: 초안(ADR-0002/0003 확정 시 확정)

## 1. 전체 아키텍처 다이어그램

배포 단위는 3개(api-server, worker, control-center)다. 논리 모듈은 §14 이름을 그대로 쓴다([ADR-0003](../adr/ADR-0003-modular-monolith.md)).

```mermaid
flowchart TB
  subgraph CC["① Control Center (apps/control-center · React+Vite+TS+Tailwind)"]
    D[Dashboard] --- IH[Integration Hub] --- PB[Pipeline Builder] --- DW[Data Workspace]
    AI[AI Intelligence] --- SQL[SQL Studio] --- RC[Report Center] --- MON[Monitoring]
  end

  subgraph CP["② Control Plane (apps/api-server · 모듈러 모놀리스)"]
    GW[api-gateway 모듈<br/>인증·RBAC·Rate limit·입력검증]
    IO[integration-orchestrator]:::m
    PO[pipeline-orchestrator]:::m
    AO[ai-orchestrator]:::m
    POL[Policy Engine]:::m
    CAT[Metadata Catalog<br/>schema-manager]:::m
    AUD[Audit Manager]:::m
    VAULT[Secrets Vault]:::sec
    SM[[state-machine<br/>packages/state-machine]]
    OB[(Outbox)]
  end

  subgraph WK["Worker 프로세스 (apps/worker · 동일 코드베이스, 큐 소비)"]
    DC[data-collector] --- DP[data-processor] --- AT[ai-transformation] --- RE[report-engine] --- SE[sql-engine] --- NS[notification-service]
  end

  subgraph AD["③ Adapter Layer (adapters/*) — 공통 EngineAdapter / Connector 계약"]
    A1[database] --- A2[api] --- A3[file] --- A4[storage] --- A5[custom]
    E1[airflow]:::opt --- E2[debezium]:::opt --- E3[nifi]:::opt
  end

  subgraph ST["⑤ Storage Layer"]
    PG[(PostgreSQL<br/>metadata · STAGING→MART 스키마)]
    S3[(S3 API<br/>RAW · snapshot · export)]
    VK[(Valkey<br/>cache · lock · rate limit)]
    KF[(Kafka KRaft<br/>CDC · stream)]:::opt
  end

  subgraph DS["⑥ Distribution"]
    OAPI[Open API /open/v1] --- EXP[CSV·Excel·JSON Export] --- BI[BI read-only role]
  end

  subgraph OBS["⑦ Cross-cutting · Observability"]
    OTEL[OTel Collector] --> PROM[Prometheus] & LOKI[Loki] & TEMPO[Tempo*]
    PROM & LOKI --> GRAF[Grafana]
  end

  EXT[(외부 소스<br/>DB · API · SaaS · 파일 · MCP)]
  LLM[(Claude API / 기타 LLM)]
  IDP[(Keycloak OIDC + MFA)]

  CC -- HTTPS JSON / SSE --> GW
  GW --> IO & PO & AO & CAT & AUD
  IO & PO & AO --> SM --> PG
  SM --> OB --> |relay| VK & KF
  PO --> |jobs 테이블 SKIP LOCKED| WK
  WK --> AD --> EXT
  IO --> VAULT
  WK --> S3 & PG
  AO --> |마스킹된 샘플만| LLM
  E2 --> KF --> DC
  GW --> IDP
  DS --> PG & S3
  CP & WK -. OTLP .-> OTEL

  classDef opt stroke-dasharray: 5 5
  classDef m fill:#eef
  classDef sec fill:#fee
```
점선은 선택 profile/Phase 3 이후 요소다. *Tempo(트레이스 백엔드)는 지시서에 없어 추가했다. trace 조회에 필요하다.

## 2. 계층별 서비스 책임 정의서

| 계층 | 모듈 (§14 경로) | 책임 | 하지 않는 일 | 소유 데이터 |
|---|---|---|---|---|
| Control Center | apps/control-center, packages/ui | 화면, 입력 1차 검증, 상태 표시(SSE 실시간 + 최종 상태 구분) | 권한 판단, 비밀값 보관 | 없음 |
| Gateway | services/api-gateway | OIDC 토큰 검증, RBAC/ABAC, 요청 스키마 검증, rate limit, trace_id 발급, 한국어 오류 응답 변환 | 비즈니스 로직 | api_clients, sessions |
| Integration | services/integration-orchestrator, services/connector-manager | Provider/Connection CRUD, 연결 테스트, Connector Registry, OAuth 플로우 | 데이터 적재 | providers, connections, connection_tests |
| Vault | packages/security(Control Plane 내부) | 봉투 암호화, 환경 키링, 회전·폐기·복호화 권한, 접근 이력 | 평문 로그·응답 | secrets, secret_access_logs |
| Pipeline | services/pipeline-orchestrator, services/scheduler | 파이프라인 정의·버전, 실행 계획 → jobs 생성, 엔진 Adapter 위임, 스케줄(Airflow 위임 또는 내부 cron) | 데이터 변환 자체 | pipelines, pipeline_versions, runs, jobs, job_steps |
| Collector | services/data-collector | Connector.fetch → RAW(S3) 원본 보존, 체크포인트, idempotency | 정제 | raw_objects, checkpoints |
| Processor | services/data-processor | RAW → STAGING → STANDARD → DOMAIN → MART, 검증·중복 제거·Reconciliation | 원본 수정 | dataset_versions, quality_results, lineage_edges |
| Schema | services/schema-manager | 스키마 탐색·스냅샷·diff, 스키마 변경 정책(차단·승인) | — | schemas, schema_versions |
| AI | services/ai-orchestrator, ai-transformation, ai-memory | 분석·계획·SQL 생성, 승인 게이트, 메모리 | **직접 DDL/DML 실행**(Change Request로만) | ai_runs, ai_memory |
| SQL | services/sql-engine | 읽기 전용 쿼리, Change Request 실행(트랜잭션·영향 분석·롤백) | 승인 없는 쓰기 | query_history, change_requests |
| Report | services/report-engine | 리포트 생성(데이터 버전·근거 포함) | — | reports |
| Notification | services/notification-service | 알림 라우팅(메일·Slack·Webhook) | — | notifications |
| Adapter | adapters/* | 외부 엔진·소스 호출을 계약으로 표준화, 외부 ID 매핑, 엔진 오류를 UDCP 오류 코드로 변환 | 상태 SoT | engine_refs |
| Observability | packages/observability | OTel SDK 초기화, 공통 속성(trace_id, connection_id, pipeline_id, job_id, step_id) | — | — |

## 3. 서비스 간 통신 구조

```mermaid
sequenceDiagram
  autonumber
  participant UI as Control Center
  participant GW as api-server(Gateway)
  participant PO as pipeline-orchestrator
  participant DB as PostgreSQL
  participant WK as worker
  participant AD as Adapter
  participant EX as 외부 소스/엔진
  UI->>GW: POST /api/v1/pipelines/{id}/runs (Idempotency-Key, traceparent)
  GW->>PO: createRun(cmd) [인증·권한·스키마 검증 후]
  PO->>DB: BEGIN; INSERT runs/jobs(QUEUED); INSERT state_transitions; INSERT outbox; COMMIT
  GW-->>UI: 202 {run_id, job_id, trace_id}
  WK->>DB: SELECT … FOR UPDATE SKIP LOCKED (lease 60s)
  WK->>DB: jobs QUEUED→INITIALIZING→RUNNING (전이 검증)
  WK->>AD: executeJob / fetch (timeout, retry policy)
  AD->>EX: 호출
  EX-->>AD: 결과/오류
  AD-->>WK: Result | UdcpError(code, retryable)
  WK->>DB: checkpoint, 상태 전이, outbox(event)
  DB-->>UI: (outbox relay → SSE) job.status.changed
```

### 통신 규격 (P7)
| 경로 | 프로토콜 | 규칙 |
|---|---|---|
| UI → api-server | HTTPS REST JSON `/api/v1`, 실시간은 SSE `/api/v1/events` | OpenAPI 3.1이 계약의 원본이다. `packages/types`는 자동 생성한다. 오류는 공통 오류 모델(05 문서)을 따른다. |
| 쓰기 요청 | `Idempotency-Key` 헤더 필수 | 24시간 내 같은 키는 첫 응답을 재반환한다(idempotency_keys 테이블). |
| 추적 | W3C `traceparent` | Gateway가 없으면 생성한다. 모든 로그·이벤트·jobs 행에 trace_id를 저장한다. |
| api-server → worker | **PostgreSQL jobs 테이블** (SoT) | Phase 1은 SKIP LOCKED 폴링과 LISTEN/NOTIFY 깨우기, Phase 3에서 Valkey Streams로 대체할 수 있다. |
| 도메인 이벤트 | Transactional Outbox → relay → SSE / Kafka(`udcp.events.*`) | CloudEvents 1.0 envelope, at-least-once, 소비자는 event_id로 멱등 처리한다. |
| CDC | Debezium → Kafka `cdc.<source>.<schema>.<table>` → data-collector consumer | Apicurio 스키마 레지스트리 호환성은 BACKWARD로 둔다. 위반 시 적재를 차단한다. |
| 엔진 연동 | 각 엔진 REST API (Airflow `/api/v2`, NiFi REST, Kafka Connect REST) | Adapter만 호출한다. 엔진별 circuit breaker와 bulkhead(동시성 제한)를 둔다. |
| 외부 공개 | `/open/v1` | API Client 키(해시 저장), 스코프, 쿼터, 행·열 수준 마스킹을 적용한다. |

### 장애 격리 원칙
- 엔진별 **bulkhead**: 워커 큐를 `engine` 기준으로 분할하고 엔진별 동시 실행 한도를 둔다. Airflow 장애가 DB 수집 작업에 영향을 주지 않는다(§15-2·3).
- 엔진별 **circuit breaker**: 연속 실패 5회 또는 30초 창 실패율 50%면 OPEN(60초) → HALF_OPEN.
- 엔진 상태(`engine_status`)와 UDCP job 상태는 별도 컬럼에 둔다. 엔진이 사라져도 UDCP 이력은 남는다.
