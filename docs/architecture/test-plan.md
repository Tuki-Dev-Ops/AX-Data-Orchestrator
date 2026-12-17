# 테스트 및 완료 기준서 — 산출물 12

## 1. 원칙
- **실제 연동만 "연동 완료"로 인정**한다. Mock 테스트는 단위 수준에서만 쓰고, 결과 보고서에서 `mock`으로 구분해 표시한다.
- 외부 SaaS 키가 없으면 해당 테스트를 `SKIPPED(no credential)`로 보고한다. 성공으로 집계하지 않는다.
- 로컬 실연동 대상은 compose core(Postgres, Valkey, S3)와 테스트용 HTTP·MCP 서버 컨테이너다.

## 2. 테스트 계층 (tests/*)
| 디렉터리 | 대상 | 도구 (ADR-0002 후 확정) |
|---|---|---|
| unit | 상태 전이 전수(속성 기반), 오류 분류, redact, 마스킹, 스키마 split | pytest/hypothesis 또는 vitest/fast-check |
| integration | 실제 Postgres, Valkey, S3. Connector 7종 결과 코드 | testcontainers 또는 compose core |
| e2e | Control Center 주요 흐름(연결 등록 → 테스트 → 승인 → 수집 → 데이터셋 → Open API) | Playwright |
| failure | 네트워크 단절(toxiproxy), DNS 실패, 401·403·429, 타임아웃, 엔진 중단 | toxiproxy, 테스트 서버 |
| recovery | 워커 kill 후 lease 만료 → reaper → 체크포인트 재개, PITR 복구 | compose + 스크립트 |
| security | SSRF, SQL guard 코퍼스, OAuth state, RBAC 매트릭스, canary 비밀값 유출 검사 | 위와 동일 |
| performance | jobs 디스패치 처리량, 대용량 MERGE, Open API p95 | k6 |
| chaos | 컨테이너 무작위 중지(postgres 제외) 중 데이터 정합성 유지 | 스크립트 |

## 3. 완료 기준 매핑 (지시서 2편 §15)
| # | 시나리오 | 테스트 | 판정 |
|---|---|---|---|
| 1 | API Key 오류 → AUTH_FAILED | integration: 401 서버, 실제 Provider 키 오류(키가 있을 때) | 결과 코드, 연결 상태, 재시도 0회 |
| 2 | DB 중단이 다른 연결에 영향 없음 | failure: toxiproxy로 소스 A 차단 중 소스 B 수집 | B 성공, A는 CONNECTION_FAILED |
| 3 | 엔진 장애 시 이력 보존 | failure: Airflow 컨테이너 중지 | jobs·runs 이력 유지, ENGINE.UNAVAILABLE |
| 4 | 중복 실행 방지 | integration: 동시 요청 2건, 같은 Idempotency-Key | run 1개, 적재 건수 1배 |
| 5 | 파일 적재 중단 후 재개 | recovery: 50% 지점에서 kill | 최종 건수 = 원본, 중복 0 |
| 6 | 스키마 변경 차단 | integration: 소스에 컬럼 추가 | SCHEMA.UNAPPROVED_CHANGE, 적재 0 |
| 7 | 원인과 재시도 가능 여부 구분 | unit + integration: 오류별 retryable | 표(05)와 일치 |
| 8 | AI SQL 승인 후 실행 | e2e: 승인 없이 실행 시도 | 403/409, DB 변경 0 |
| 9 | 가공 실패 시 원본 유지 | recovery: STANDARD 단계에서 강제 실패 | RAW sha256 불변 |
| 10 | 적재 전후 건수·정합성 | integration | reconciliation 결과 기록, 불일치 시 승격 차단 |
| 11 | Trace ID로 전 구간 추적 | e2e | Tempo와 Loki에서 같은 trace_id로 수집부터 API까지 조회 |
| 12 | AI 보고서에 근거와 데이터 버전 | unit + e2e | reports.dataset_version_id NOT NULL |
| 13 | 백업으로 실제 복구 | recovery: PITR 리허설 | 행 수와 체크섬 일치 |
| 14 | 무단 반출 차단 | security: analyst의 restricted export, Open API 스코프 밖 접근 | 403 + 감사 기록 |

지시서 1편(Integration Hub) §10 체크리스트 16항과 보안 S1–S7은 Phase 2 완료 기준으로 쓴다([roadmap](roadmap.md)).

## 4. 완료 보고 형식
Phase가 끝날 때마다 `docs/context/progress.md`에 다음을 기록한다.
- 실행한 명령
- PASS, FAIL, SKIPPED 수
- SKIPPED 사유
- mock 사용 여부

"완료" 표기는 FAIL 0일 때만 한다.
