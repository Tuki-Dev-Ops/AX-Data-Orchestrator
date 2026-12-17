# 07. Connector · Engine Adapter 인터페이스 정의서 — 산출물 8

UDCP의 외부 연동 계약은 세 가지다.
- **Connector**: 데이터 소스와 대상 연결(Integration Hub 지시서)
- **EngineAdapter**: 외부 엔진 제어(UDCP 아키텍처 지시서 §4)
- **ProviderAdapter**: AI Provider([11 문서](11-multi-ai-orchestration.md))

계약 원본은 `packages/contracts`에 두고, 언어별 구현은 ADR-0002 결정 후 생성한다.

## 1. Connector (데이터 소스·대상)

```ts
interface Connector {
  readonly typeKey: string;                         // "postgres", "rest", "s3", "mcp" …
  getCapabilities(): ConnectorCapability[];         // test|read|write|schema|incremental|cdc|stream
  validateConfig(cfg: ConnConfig): ValidationIssue[];        // 네트워크 호출 없음
  connect(ctx: ConnContext): Promise<void>;                  // ctx: 복호화된 secret(메모리 한정), timeout, signal
  disconnect(): Promise<void>;
  testConnection(): Promise<TestResult>;           // checks: config→dns→network→tls→auth→permission→latency→rate_limit
  fetchSchema(): Promise<SchemaSnapshot>;
  fetch(req: FetchRequest): AsyncIterable<RecordBatch>;      // 스트리밍, 체크포인트 커서 포함
  write?(batch: RecordBatch, mode: "append"|"merge"|"replace"): Promise<WriteResult>;
  healthCheck(): Promise<HealthResult>;
  getUsage(): UsageSnapshot;                       // calls, errors, bytes, rate-limit 헤더
}
type TestResultCode = "SUCCESS"|"AUTH_FAILED"|"CONNECTION_FAILED"|"TIMEOUT"|"RATE_LIMITED"|"INVALID_CONFIG"|"PERMISSION_DENIED";
interface FetchRequest { stream: string; cursor?: Cursor; limit?: number; params: Record<string, unknown> }
interface RecordBatch { records: Record<string, unknown>[]; cursor: Cursor; sourceSchemaHash: string }
```
- `fetch`는 **배치 단위 AsyncIterable**로 한다. 프로토타입의 "전체 목록 반환" 방식은 대용량에서 메모리를 고갈시키므로 수정한다.
- `sourceSchemaHash`가 승인된 스키마 버전과 다르면 collector가 적재를 멈추고 `SCHEMA.UNAPPROVED_CHANGE`를 낸다(§15-6).
- 비밀값은 `ConnContext`로만 전달하고 Connector 인스턴스 밖으로 반환하지 않는다. 오류 메시지는 `normalizeError`에서 redact한다.
- 등록은 `connectors/<type>/index` 파일을 추가하면 Registry가 자동으로 발견한다(프로토타입의 `pkgutil` 패턴을 계승). 수집 엔진은 수정하지 않는다.

### Connector 지원 계획 (지시서 §12)
| 단계 | 대상 |
|---|---|
| Phase 1 (내장) | PostgreSQL, MySQL/MariaDB, REST, GraphQL, Webhook(수신), S3 호환, CSV/JSON/JSONL/XLSX, MCP |
| Phase 2 | MSSQL, Oracle(드라이버 라이선스 확인), SQLite, MongoDB, Redis/Valkey, Elasticsearch/OpenSearch, SFTP/FTP, Parquet/Avro/ORC, XML/TXT, GCS, Azure Blob |
| Phase 3 | Kafka, RabbitMQ, Redis Streams, MQTT, SOAP, NAS(SMB/NFS), 롱테일 SaaS(내장 Connector, ADR-0009) |

## 2. EngineAdapter (NiFi · Airflow · Debezium)

지시서 §4의 메서드를 그대로 쓰되, 모든 메서드에 `UdcpContext{traceId, jobId, actor}`를 받고 `UdcpError`만 던지도록 한다.

```ts
interface EngineAdapter {
  readonly engine: "airflow"|"nifi"|"debezium";
  initialize(cfg: EngineConfig): Promise<void>;
  healthCheck(): Promise<HealthResult>;                     // HEALTHY|DEGRADED|UNAVAILABLE
  getCapabilities(): EngineCapability[];
  validateConnection(c: ConnectionSpec): Promise<TestResult>;
  createConnection(c: ConnectionSpec): Promise<EngineRef>;  // engine_refs에 external_id 저장
  updateConnection(ref: EngineRef, c: ConnectionSpec): Promise<void>;
  deleteConnection(ref: EngineRef): Promise<void>;
  discoverSchema(ref: EngineRef): Promise<SchemaSnapshot>;
  createJob(spec: JobSpec): Promise<EngineRef>;
  executeJob(ref: EngineRef, idempotencyKey: string): Promise<EngineRunRef>;
  stopJob(run: EngineRunRef): Promise<void>;
  pauseJob(ref: EngineRef): Promise<void>;
  resumeJob(ref: EngineRef): Promise<void>;
  retryJob(run: EngineRunRef): Promise<EngineRunRef>;
  getJobStatus(run: EngineRunRef): Promise<{ engineStatus: string; mapped: JobEvent }>;  // 원문 + UDCP 이벤트
  getJobLogs(run: EngineRunRef, cursor?: string): Promise<LogPage>;
  getJobMetrics(run: EngineRunRef): Promise<JobMetrics>;
  getJobResult(run: EngineRunRef): Promise<JobResultRef>;
}
```

### 엔진별 매핑과 실제 API
| 메서드 | Airflow 3 (REST `/api/v2`) | NiFi (REST) | Debezium (Kafka Connect REST) |
|---|---|---|---|
| createJob | DAG 파일 생성(템플릿) + 파싱 대기 | Process Group 생성(템플릿) | `POST /connectors` |
| executeJob | `POST /dags/{id}/dagRuns` (dag_run_id = UDCP idempotency key) | Process Group `RUNNING` | 커넥터 `resume`(상시 실행) |
| stop / pause / resume | dagRun `failed` 표시 / DAG `is_paused` | `STOPPED` / `DISABLED` | `PUT /connectors/{n}/pause`, `resume` |
| getJobStatus | dagRun state | 프로세서 상태 + bulletin | `/connectors/{n}/status` |
| 상태 매핑 예 | queued→QUEUED, running→RUNNING, success→COMPLETED, failed→FAILED | RUNNING→RUNNING, 오류 bulletin→DEGRADED 이벤트 | RUNNING/FAILED/PAUSED |

- **격리**: 엔진별 HTTP 클라이언트 풀, 타임아웃, circuit breaker, 워커 큐(bulkhead)를 둔다. 엔진 이벤트는 UDCP 전이 규칙을 통과해야만 상태에 반영된다.
- **대사(reconciliation) 루프**: 5분마다 `engine_refs`의 진행 중 항목을 조회해 UDCP 상태와 비교한다. 결과 유실을 복구하고, 엔진 측 고아 작업을 탐지한다.
- **엔진 UI 직접 사용 금지**: 엔진 관리 UI는 내부망과 관리자에게만 열어 둔다(장애 분석용). 엔진에서 직접 바꾼 내용은 대사 루프가 "drift"로 탐지하고 알린다.
