# 04. 상태관리 구조 · 상태 전이표 (P4) — 산출물 5

## 1. 구조

```mermaid
flowchart LR
  CMD[명령: start/stop/retry/approve…] --> SM{state-machine.transition<br/>entity, from, event, actor}
  SM -- 허용 --> TX[(단일 트랜잭션<br/>UPDATE entity SET state, row_version+1<br/>WHERE id=? AND state=from AND row_version=?<br/>INSERT state_transitions<br/>INSERT outbox)]
  SM -- 거부 --> ERR[409 STATE.INVALID_TRANSITION<br/>+ state_transitions에 거부 기록 안 함, audit에 기록]
  TX --> RELAY[outbox relay] --> SSE[UI SSE] & KAFKA[udcp.events.state]
```

- **전이 정의의 단일 원본**: `packages/state-machine/definitions/*.json`. 서버 검증과 UI 버튼 활성화가 같은 정의를 쓴다.
- **서버 측 검증**: 상태 컬럼을 직접 UPDATE하는 코드를 금지한다(lint rule과 리뷰 체크리스트). `transition()`만 사용한다.
- **경쟁 조건**: `WHERE state = :from AND row_version = :v`로 처리한다. 영향 행이 0이면 `CONFLICT.STATE_CHANGED`를 반환하고 호출자가 다시 읽는다.
- **기록**: 이전 상태, 신규 상태, 사유 코드와 텍스트, 주체(user/system/engine/ai), 시각, trace_id를 `state_transitions`에 append-only로 남긴다.
- **최종 상태와 실시간 상태 구분**:
  - `state`: 확정 상태(DB, 전이 규칙 적용)
  - `live`: 진행률, 처리 건수 등 휘발성 값. Valkey에 TTL 30초로 두며 전이 규칙은 적용하지 않는다.
  - UI는 둘을 따로 표시한다.
- **엔진 상태 분리**: `jobs.engine_status`에 Airflow나 NiFi가 보고한 원문 값을 둔다. 매핑 함수가 UDCP 이벤트로 변환한 뒤 전이 규칙을 통과해야 상태가 바뀐다.
- **Lease와 펜싱**: 워커는 job을 점유한 동안 `lease_until`을 20초마다 60초 뒤로 갱신(heartbeat)한다. **job에 대한 모든 쓰기**(상태, checkpoint, 적재 완료 표시)에는 `WHERE lease_owner = :me AND lease_until > now()` 조건을 붙인다. 영향 행이 0이면 즉시 중단한다. lease를 잃은 좀비 워커가 결과를 덮어쓰지 못하게 하기 위해서다.
- **재시작 복원(reaper)**: 워커 기동 시점만이 아니라 **30초 주기 reaper**가 `lease_until < now()`인 `INITIALIZING`, `RUNNING` job을 찾아 `RETRYING`으로 전이한다(사유 `RECOVERY.LEASE_EXPIRED`). 시도 횟수가 남아 있지 않으면 `FAILED`로 전이한다. 체크포인트가 있으면 다음 시도에서 그 지점부터 재개한다.
- **종료 상태는 불변**: 종료 상태에서 나가는 전이는 없다. 사용자 수동 재실행은 새 job으로 만들고 `jobs.retry_of`로 연결한다. 자동 재시도는 같은 job 안에서 `attempt`를 올린다(RETRYING 경유).

## 2. 상태 전이표

표기: `현재 → 다음 [이벤트] (주체)`. 표에 없는 전이는 모두 **거부**한다.

### 2.1 시스템 상태 (구성요소별: api-server, worker, postgres, valkey, s3, airflow…)
| from \ to | HEALTHY | DEGRADED | UNAVAILABLE | MAINTENANCE | UNKNOWN |
|---|---|---|---|---|---|
| UNKNOWN | probe ok | probe partial | probe fail | admin | — |
| HEALTHY | — | 지연·오류율 임계 초과 | 연속 3회 probe 실패 | admin | 30초 무보고 |
| DEGRADED | 5분 정상 | — | 연속 3회 실패 | admin | 30초 무보고 |
| UNAVAILABLE | 2회 연속 정상 | 부분 회복 | — | admin | — |
| MAINTENANCE | admin 종료 + probe ok | — | — | — | — |

### 2.2 연결 상태
지시서의 `CONNECTING`은 테스트 **작업**의 상태로 옮겼다(C11). 연결 자체는 아래 상태를 가진다.

"테스트 가능 상태"는 CONFIGURED, CONNECTED, DEGRADED와 실패 5종(AUTH_FAILED, CONNECTION_FAILED, TIMEOUT, RATE_LIMITED, PERMISSION_DENIED)을 말한다.

| from | 허용 to [이벤트] |
|---|---|
| NOT_CONFIGURED | CONFIGURED [config.saved, guard: 필수 비밀값 존재] |
| 테스트 가능 상태 전부 | test 결과 7종에 따라 일괄 전이한다: SUCCESS→CONNECTED, 실패 5종→같은 이름 상태, INVALID_CONFIG→NOT_CONFIGURED. 실패 상태 사이의 전이도 허용한다 |
| 테스트 가능 상태 전부 | **NOT_CONFIGURED [secret.revoked · secret.expired(만료 스케줄러가 발화)]** · CONFIGURED [config 또는 secret 변경, 재테스트 필요] · DISABLED [admin] |
| CONNECTED | DEGRADED [최근 15분 오류율 > 20% 또는 p95 > SLA] · AUTH_FAILED [운영 중 401 발생] |
| DEGRADED | CONNECTED [15분 정상] |
| DISABLED | CONFIGURED [admin enable, guard: 필수 비밀값 존재] · NOT_CONFIGURED [enable했으나 비밀값 없음] |

secret이 폐기되면 실행 중인 job은 다음 secret 조회 시점에 `AUTH.INVALID_CREDENTIALS`로 실패한다(재시도 없음).

### 2.3 파이프라인 상태
지시서는 정의 상태와 실행 상태를 한 목록에 섞었다. 둘을 분리한다.

**정의 상태(`pipeline_versions.state`)**

| from | to |
|---|---|
| DRAFT | VALIDATING |
| VALIDATING | READY · DRAFT [검증 실패] |
| READY | DRAFT [정의 변경 → 새 버전] |

**실행 상태(`runs.state`, READY인 버전만 실행할 수 있음)**

| from | to |
|---|---|
| RUNNING | SUCCESS · PARTIAL_SUCCESS [일부 job 실패 + 정책 허용] · FAILED · PAUSED · CANCELLED |
| PAUSED | RUNNING [resume] · CANCELLED |
| SUCCESS / PARTIAL_SUCCESS / FAILED / CANCELLED | (종료. 재실행은 새 run) |

PAUSED는 **신규 job 디스패치만 중지**한다는 뜻이다. 실행 중인 job은 끝까지 진행한다.

같은 파이프라인의 동시 run은 부분 UNIQUE 인덱스 `runs(pipeline_id) WHERE state IN ('RUNNING','PAUSED')`로 차단한다. advisory xact lock은 트랜잭션이 끝나면 풀리므로 장시간 run 보호에 쓰지 않는다.

### 2.4 작업(job) 상태 — 배치·유한 작업
| from | 허용 to |
|---|---|
| QUEUED | INITIALIZING [lease 획득] · WAITING_APPROVAL [정책상 승인 필요] · CANCELLED |
| WAITING_APPROVAL | QUEUED [승인] · CANCELLED [거절 또는 만료] |
| INITIALIZING | RUNNING · RETRYING [lease 만료 또는 retryable 오류] · FAILED · CANCELLED |
| RUNNING | COMPLETED · RETRYING [retryable 오류 + attempt < max, 또는 lease 만료] · FAILED [non-retryable 또는 한도 초과] · TIMEOUT [deadline_at 초과] · CANCELLED |
| TIMEOUT | RETRYING [정책 허용 + attempt < max] · FAILED |
| RETRYING | QUEUED [next_attempt_at 도래] · CANCELLED · FAILED [격리 정책] |
| COMPLETED / FAILED / CANCELLED | (종료) |

TIMEOUT은 **비종료 상태**다(반드시 RETRYING이나 FAILED로 간다).

### 2.4b 스트림 상태 — CDC·상시 실행 (`streams` 엔티티, job과 분리)
| from | to |
|---|---|
| PROVISIONING | RUNNING · FAILED |
| RUNNING | LAGGING [consumer lag 또는 replication slot lag가 임계 초과] · PAUSED · FAILED |
| LAGGING | RUNNING · PAUSED · FAILED |
| PAUSED | RUNNING · RESNAPSHOT_REQUIRED [중지 기간이 Kafka 보존 기간 또는 소스 `max_slot_wal_keep_size` 초과] |
| FAILED | RUNNING [재시작] · RESNAPSHOT_REQUIRED |
| RESNAPSHOT_REQUIRED | PROVISIONING [관리자 승인 후 재스냅샷] |

### 2.5 데이터 품질 상태 (dataset_version 단위)
NOT_CHECKED → PASSED · WARNING · FAILED. 규칙이 변경되면 NOT_CHECKED로 되돌린다(새 평가). FAILED 버전은 **게시하거나 MART로 승격할 수 없다**.

### 2.6 AI 작업 상태와 변경 실행
- AI 작업은 **하나의 모델(`ai_tasks`)**로 통합한다. 상태표는 [11 §4](11-multi-ai-orchestration.md)에 있다. 이전 초안의 `ai_runs`는 `ai_tasks`로 대체한다.
- 지시서 데이터 플랫폼 편(§5)의 AI 상태(QUEUED → ANALYZING → APPROVAL_REQUIRED → TRANSFORMING → VERIFYING → COMPLETED)는 `ai_tasks`의 `kind=data_transform` 뷰 이름으로 노출한다.
- **데이터 변경 실행의 SoT는 `change_requests` 하나**다. AI는 change request를 *제안*만 한다.

| change_requests from | to |
|---|---|
| DRAFT | PENDING_APPROVAL [영향 분석·미리보기 완료] · REJECTED |
| PENDING_APPROVAL | APPROVED [요청자와 다른 승인자] · REJECTED · EXPIRED [72시간] |
| APPROVED | EXECUTING |
| EXECUTING | APPLIED [검증 통과 후 COMMIT] · FAILED [트랜잭션 ROLLBACK 완료] |
| APPLIED | ROLLING_BACK [사후 문제 발견, 승인 필요] |
| ROLLING_BACK | ROLLED_BACK · ROLLBACK_FAILED |
| ROLLBACK_FAILED | NEEDS_MANUAL |

- **실행 원칙**: 가능하면 실행과 검증 쿼리를 **한 트랜잭션** 안에서 수행하고, 검증을 통과한 경우에만 COMMIT한다.
- 사후 롤백은 사람이 쓴 `rollback_sql`을 믿지 않는다. 다음 중 하나로만 한다.
  - 실행 전 대상 행의 before-image를 S3에 스냅샷해 두고 그것으로 복원한다.
  - dataset_version 포인터를 되돌린다.

## 3. 이벤트 계약
`udcp.state.changed` (CloudEvents): `{entity_type, entity_id, from, to, reason_code, actor, trace_id, occurred_at, row_version}`. 소비자는 `(entity_id, row_version)`으로 순서와 중복을 판정한다.

## 4. 검증 테스트 (tests/unit/state-machine)
- 정의 파일의 모든 (from, event) 조합을 생성해 **표에 없는 전이는 거부**하는지 속성 기반으로 테스트한다.
- 동시 전이 2건 중 정확히 1건만 성공한다.
- 종료 상태에서 나가는 전이는 0건이다.
