# 재시도 · 장애 복구 정책서 (P6) — 산출물 7

## 1. 재시도 정책 (기본값, `retry_policies` 테이블로 재정의 가능)

| 대상 | max_attempts | backoff | 최대 지연 | 비고 |
|---|---|---|---|---|
| 외부 API 호출 (요청 단위) | 5 | 지수 1s × 2ⁿ + full jitter | 60s | `Retry-After`가 있으면 그 값을 우선한다(상한 15분 초과 시 job을 RETRYING으로 보내고 스케줄러가 재개) |
| DB 연결·교착·직렬화 실패 | 3 | 200ms × 2ⁿ + jitter | 5s | 트랜잭션 전체를 재실행한다 |
| job (작업 단위) | 3 | 1m, 5m, 30m | — | 체크포인트에서 재개 |
| 엔진 작업 (Airflow·NiFi 등) | 2 | 5m, 30m | — | 엔진 상태를 먼저 조회해 중복 실행을 방지한다 |
| AI 호출 | 3 | 2s × 2ⁿ | 30s | 2회 실패 시 대체 Provider를 쓴다(능력이 같을 때만) |
| outbox relay | 무제한(지연 상한 5분) | 지수 | 5m | 100회 이상이면 알림 |

retryable 판정은 [05-error-model](../architecture/05-error-model.md)의 표를 따른다. **AUTH, PERMISSION, SCHEMA, DATA, VALIDATION은 재시도하지 않는다.**

## 2. 멱등성과 중복 방지 (§15-4)
- **API 요청**: `Idempotency-Key` 헤더로 중복을 막는다(24시간). `runs.idempotency_key`에 UNIQUE 제약을 건다.
- **멱등 키 범위**: UNIQUE(scope, principal_id, key)로 둔다(전역 UNIQUE면 사용자 간에 충돌한다). 요청 처리 전에 먼저 `status=in_progress`로 INSERT해서 같은 키의 동시 요청을 막는다. 두 번째 요청에는 409를 반환한다.
- **같은 파이프라인 동시 실행**: `runs(pipeline_id) WHERE state IN ('RUNNING','PAUSED')` 부분 UNIQUE 인덱스로 막는다. 이 방식은 DB가 보장하므로 Valkey 재기동에도 안전하다. 정책은 `skip`(기본, 위반 시 409), `queue`, `parallel_allowed`(인덱스 제외 플래그) 중 하나다.
- **적재 멱등성**:
  - RAW: 객체 키에 `root_job_id/seq`를 넣는다. 자동 재시도는 같은 job 안에서 일어나므로 키가 같다. 증분 소스는 시도마다 내용이 다를 수 있으므로 "덮어쓰기라 동일"을 가정하지 않는다. 대신 아래 커밋 순서가 기준이 된다.
  - STAGING: `job_id` **컬럼** + `DELETE WHERE job_id=?` 후 재적재한다(트랜잭션). job마다 파티션을 만들면 파티션 수가 폭증하므로 쓰지 않는다.
  - STANDARD 이상: `MERGE … ON (natural_key)`로 적재한다. CDC 소스는 행마다 `source_lsn`(또는 binlog 위치)을 두고 `incoming.lsn > existing.lsn`일 때만 반영해 순서 역전을 막는다. delete와 tombstone 이벤트는 soft delete(`_deleted_at`)로 반영한다.
- **엔진 실행 ID**: Airflow `dag_run_id`는 `udcp:{job_id}:{attempt}`로 한다. idempotency key를 그대로 쓰면 재시도할 때 기존 run과 충돌한다.
- **엔진 호출 멱등성**: 엔진 작업 생성 전에 `engine_refs`에서 기존 external_id를 조회한다. 응답이 유실된 경우에는 엔진 측 조회 API로 대사(reconcile)한다.
- **이벤트 소비**: `event_id`로 중복을 제거한다(`processed_events` 테이블, 7일 보관).

## 3. 체크포인트와 재개 (§15-5)
**커밋 순서 (S3와 PG는 한 트랜잭션으로 묶을 수 없다)**
1. 청크를 S3 `raw/…/{root_job_id}/{seq}`에 PUT한다.
2. **하나의 PG 트랜잭션**에서 `raw_objects` INSERT(키, sha256, 건수)와 `checkpoints` UPDATE를 함께 커밋한다. lease 펜싱 조건을 포함한다.
3. 2단계 전에 프로세스가 죽으면 S3에 "고아 객체"가 남는다. sweeper가 `raw_objects`에 없는 객체를 24시간 뒤 삭제한다.
4. manifest.json은 청크마다 다시 쓰지 않는다. job이 완료될 때 `raw_objects`로부터 한 번 생성한다.

| 소스 | 체크포인트 커서 | 비고 |
|---|---|---|
| DB 배치 | (updated_at, pk) 워터마크 | 늦게 커밋되는 트랜잭션을 놓치지 않도록 **lookback 창**(기본 5분)을 두고 다시 읽는다. 중복은 MERGE로 흡수한다 |
| API 페이지네이션 | cursor 또는 page 토큰 | 페이지 단위 |
| 파일 | 파일 sha256 + 바이트 오프셋 또는 행 번호 | 청크 단위 |
| CDC | Kafka (topic, partition, offset) | offset을 **MERGE와 같은 PG 트랜잭션**의 `stream_offsets` 테이블에 저장한다. 파티션을 할당받을 때 그 값으로 seek한다. Kafka의 consumer group offset은 참고값일 뿐이며, UDCP DB가 기준이다 |

재개 시 마지막 커밋 체크포인트부터 다시 읽는다.

### CDC 소스 보호 (지시서 누락, 운영 장애 위험 높음)
- Debezium 커넥터를 pause하거나 격리하면 replication slot이 WAL을 붙잡아 **소스 DB 디스크가 고갈**될 수 있다.
  - 소스에 `max_slot_wal_keep_size`를 설정하는 것을 연결 등록의 필수 조건으로 한다(연결 테스트에서 확인).
  - slot lag(`pg_replication_slots`의 retained WAL)를 수집해 임계치에서 알람한다.
- PAUSED 기간이 Kafka 보존 기간(7일)이나 slot 한도를 넘으면 스트림을 `RESNAPSHOT_REQUIRED`로 전이한다. 재스냅샷은 관리자 승인 후에만 한다.

## 4. Dead Letter Queue
- 레코드 DLQ: 실패 레코드 원문(마스킹하지 않은 원본은 RAW 경로만 참조)과 error_id를 `dead_letters`에 저장한다. 원본 payload는 S3 `dlq/`에 둔다.
- 메시지 DLQ: 처리에 실패한 이벤트를 5회 시도한 뒤 `udcp.dlq.<topic>`으로 보낸다.
- 재처리: UI에서 선택해 재처리한다. **권한(`job:replay`)과 감사 기록이 필요하다**. 재처리 결과는 원래 job에 연결한다.

## 5. 격리 (Circuit breaker · Quarantine)
- **엔진, Provider, 연결 단위 circuit breaker**: 연속 5회 실패 또는 30초 창 실패율 50%면 OPEN(60초, 지수 증가, 최대 15분) → HALF_OPEN(1건 시험).
- **반복 실패 자동 격리**: 같은 파이프라인이 24시간 안에 3회 연속 FAILED가 되면 `quarantined=true`로 설정하고 스케줄을 중지한다. 해제는 관리자 승인으로만 한다. 알림과 원인 리포트(최근 오류 코드 분포, 마지막 성공 이후 변경 사항)를 자동 생성한다.

## 6. 복구 목표와 백업 (지시서에 없음 → 추가)
| 대상 | RPO | RTO | 방법 |
|---|---|---|---|
| PostgreSQL 메타데이터 | 5분 | 1시간 | pgBackRest 또는 WAL-G로 WAL 아카이빙(S3) + 일 1회 full. PITR |
| RAW (S3) | 0 (불변) | — | 버전 관리 + Object Lock(가능한 경우), 교차 버킷 복제 |
| Vault 키(KEK) | — | 1시간 | KMS 또는 OpenBao 자체 백업. **DB 백업과 같은 위치에 두지 않음** |
| Valkey | 손실 허용(캐시·락) | 5분 | 재기동. SoT가 아님 |
| Kafka | 보존 7일 | 1시간 | 소비 offset은 UDCP DB `stream_offsets`가 기준(§3) |

**복구 검증(§15-13)**: 월 1회 `tests/recovery`가 최신 백업을 별도 컨테이너에 PITR 복구하고, 행 수와 체크섬, 마이그레이션 버전을 대조한다. 결과는 `docs/runbooks/restore.md` 기록과 알림으로 남긴다.

## 7. 원본 보존과 롤백 (§15-9)
- RAW는 append-only다. 가공 실패 시 STAGING 이하만 롤백한다.
- 계층 승격(STANDARD → DOMAIN 등)은 **새 dataset_version을 만든 뒤 포인터를 교체**한다(blue/green). 실패 시 포인터를 이전 버전으로 되돌린다.
- 적재 전후 검증(§15-10)을 수행하고, 불일치하면 `DATA.RECONCILIATION_MISMATCH`로 승격을 차단한다.
  - 소스 count와 RAW manifest count
  - RAW와 STAGING count(DLQ 건수 차감)
  - 키 집합 해시
  - 수치 합계 checksum
