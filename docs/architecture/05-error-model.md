# 05. 오류 코드 체계 · 예외처리 명세 (P5) — 산출물 6

## 1. 공통 오류 모델

```jsonc
{
  "error_code": "CONN.AUTH_EXPIRED",        // CATEGORY.DETAIL, 대문자 스네이크
  "error_category": "AUTH",                 // 아래 분류
  "error_message": "인증정보가 만료되었습니다. Integration Hub에서 키를 교체한 뒤 다시 시도하세요.", // 운영자용 한국어
  "technical_detail": "HTTP 401 from api.github.com: Bad credentials", // 개발자용, 비밀정보 제거 후 저장
  "source_id": "…", "connection_id": "…", "pipeline_id": "…", "job_id": "…", "step_id": "…",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "retryable": false,
  "retry_count": 0,
  "occurred_at": "2026-12-16T01:02:03Z",
  "recovery_action": "ROTATE_SECRET"        // 아래 복구 액션 목록
}
```
- `error_message`는 메시지 카탈로그(`packages/shared/errors/ko.json`, `en.json`)에서 코드로 조회한다. 예외 문자열을 사용자에게 그대로 노출하지 않는다.
- `technical_detail`은 반드시 `redact()`를 거친 뒤 저장한다. 원본 예외와 스택은 로그(Loki)에만 남기며, 로그에도 redaction filter를 적용한다.
- HTTP 응답은 RFC 9457 `application/problem+json`을 따른다: `type`(=문서 URL/코드), `title`(한국어 메시지), `status`, `detail`(technical_detail, 권한 있는 사용자만), `instance`(trace_id), 확장 필드는 위 모델.

## 2. 분류 · 코드 · 재시도 여부 · 복구 액션

| 분류 | 코드 | retryable | 기본 복구 액션 | 대응 요구(지시서 §6) |
|---|---|---|---|---|
| AUTH | AUTH.INVALID_CREDENTIALS, AUTH.EXPIRED, AUTH.MFA_REQUIRED, AUTH.OAUTH_REFRESH_FAILED | ❌ (OAUTH_REFRESH_FAILED는 1회) | ROTATE_SECRET / REAUTHORIZE | 인증·만료 |
| PERMISSION | PERM.DENIED, PERM.SCOPE_MISSING, PERM.DATA_EXPORT_BLOCKED | ❌ | REQUEST_ACCESS | 권한 부족, 무단 반출 |
| NETWORK | NET.DNS_FAILED, NET.CONNECT_REFUSED, NET.TLS_FAILED, NET.RESET | ✅ (DNS·TLS는 3회 후 격리) | RETRY_BACKOFF / CHECK_ENDPOINT | 네트워크·DNS |
| TIMEOUT | TIMEOUT.CONNECT, TIMEOUT.READ, TIMEOUT.JOB_DEADLINE | ✅ | RETRY_BACKOFF / INCREASE_TIMEOUT | 응답 지연 |
| RATE_LIMIT | RATE.LIMITED, RATE.QUOTA_EXCEEDED, RATE.TEST_LIMITED(워크스페이스별 연결 확인 횟수) | ✅ (Retry-After 준수) / QUOTA는 ❌ | WAIT_RETRY_AFTER / RAISE_QUOTA | Rate limit |
| DB | DB.CONNECTION_FAILED, DB.QUERY_ERROR, DB.DEADLOCK, DB.SERIALIZATION_FAILURE, DB.TX_FAILED | 연결·교착·직렬화는 ✅ / QUERY_ERROR는 ❌ | RETRY_TX / FIX_QUERY | DB·트랜잭션 |
| SCHEMA | SCHEMA.MISMATCH, SCHEMA.UNAPPROVED_CHANGE, SCHEMA.INCOMPATIBLE_CDC | ❌ | APPROVE_SCHEMA_CHANGE (적재 차단) | 스키마 변경 |
| DATA | DATA.TYPE_ERROR, DATA.REQUIRED_MISSING, DATA.DUPLICATE, DATA.INTEGRITY_VIOLATION, DATA.RECONCILIATION_MISMATCH | ❌ (레코드 단위로 DLQ, 임계치 초과 시 job 실패) | QUARANTINE_RECORDS / FIX_SOURCE | 타입·NULL·중복·정합성 |
| FILE | FILE.UNSUPPORTED_FORMAT, FILE.ENCODING, FILE.CORRUPT, FILE.TOO_LARGE, FILE.MALICIOUS | ❌ | FIX_FILE | 파일 형식·인코딩 |
| RESOURCE | RES.STORAGE_FULL, RES.MEMORY, RES.CPU_THROTTLED, RES.QUEUE_BACKLOG | ✅ (지연 재시도, 백프레셔) | SCALE / FREE_SPACE | 저장공간·메모리·큐 |
| ENGINE | ENGINE.UNAVAILABLE, ENGINE.JOB_FAILED, ENGINE.CIRCUIT_OPEN, ENGINE.STATE_UNKNOWN | UNAVAILABLE·CIRCUIT_OPEN은 ✅ (지연) | WAIT_ENGINE / RECONCILE | 엔진 중단 |
| AI | AI.AUTH_FAILED(❌), AI.DATA_CLASSIFICATION_BLOCKED(❌), AI.PROVIDER_UNAVAILABLE, AI.RATE_LIMITED, AI.CONTEXT_OVERFLOW, AI.CONTENT_FILTERED, AI.INVALID_OUTPUT, AI.BUDGET_EXCEEDED | 처음 두 개는 ✅ (다른 Provider로 대체 가능), 나머지 ❌ | FALLBACK_PROVIDER / SHRINK_CONTEXT / APPROVE_BUDGET | AI Provider 오류 |
| SQL | SQL.SYNTAX, SQL.FORBIDDEN_STATEMENT, SQL.TIMEOUT, SQL.MULTI_STATEMENT | TIMEOUT만 ✅ (1회) | FIX_QUERY | SQL 실행 오류 |
| CONFLICT | CONFLICT.CONCURRENT_UPDATE, CONFLICT.STATE_CHANGED, CONFLICT.DUPLICATE_RUN, STATE.INVALID_TRANSITION | 동시성 계열은 ✅ (재조회 후) / INVALID_TRANSITION은 ❌ | RELOAD / NONE | 동시 실행 충돌 |
| VALIDATION | VAL.INVALID_INPUT, VAL.INVALID_CONFIG | ❌ | FIX_INPUT | 입력 검증 |
| INTERNAL | INTERNAL.UNEXPECTED | ❌ (자동 재시도하지 않고 알림) | CONTACT_ADMIN | — |

## 3. 처리 규칙
1. **경계에서 변환**: Adapter와 Connector가 외부 예외를 `UdcpError`로 변환한다(`normalizeError`). 그 안쪽 코드는 UdcpError만 다룬다.
2. **무한 재시도 금지**: `retryable=false`면 즉시 FAILED로 전이하고 `recovery_action`을 알린다. AUTH, PERMISSION, SCHEMA, DATA, VALIDATION 계열은 항상 재시도하지 않는다(지시서 §7).
3. **레코드 오류와 작업 오류 분리**: 레코드 단위 DATA 오류는 DLQ로 보내고 job을 계속 진행한다. 오류율이 정책 임계치(기본 1%)를 넘으면 job을 FAILED로 전이한다.
4. **오류 저장**: 모든 오류를 `errors` 테이블에 기록하고 OTel span의 `status=ERROR`, `error.code` 속성과 연결한다.
5. **5xx 응답 금지 영역**: 사용자 입력 오류를 500으로 응답하지 않는다. 처리되지 않은 예외는 Gateway에서 `INTERNAL.UNEXPECTED`로 변환해 trace_id와 함께 반환한다.
6. **스택트레이스 비노출**: 운영 환경 응답에 스택을 넣지 않는다. `technical_detail`은 `audit:read`나 개발자 롤에만 보인다.
