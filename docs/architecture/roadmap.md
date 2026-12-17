# 로드맵 — 완제품 범위 (ADR-0008)

**목표**: 공개 가입형 하이엔드 AI 데이터 비서 CDP다. MVP가 아니다. 단계는 **기능 의존 순서**이며, 단계마다 기능을 줄이지 않는다. 각 단계는 ADR-0008의 품질 기준(보안, 격리, 관측, 한국어 UX, 테스트)을 충족해야 완료로 표시한다. 완료는 **실제로 동작하고 테스트가 통과한 것만** 표시한다(AGENTS.md Hard rule 1).

| 단계 | 범위 (완제품 기준) | 완료 조건 | 상태 |
|---|---|---|---|
| **0. 토대** | 설계 12종, 로컬 인프라, 롤 분리(owner, migrator, app, system), fail-closed RLS, 공통 오류 모델, 상태 머신 | `make verify`, `make test` 전부 PASS | ✅ (verify 24, test 45) |
| **1. 계정·워크스페이스** | Keycloak 가입, 이메일 인증, 비밀번호 정책, 무차별 대입 방어 · 테넌트 생성, 멤버십, 역할(owner, admin, editor, viewer) · **팀 초대**, 역할 변경, 탈퇴, 워크스페이스 전환 · MFA(TOTP, WebAuthn), 소셜 로그인 · 콘솔 로그인 UI(PKCE) · 감사 로그 · 세션과 토큰 회수 | 테넌트 간 침범 불가 e2e, 미인증 이메일 차단, 모든 비공개 라우트 401, 감사 로그 해시 체인 검증 | ✅ (Google E2E만 자격증명 대기) Google 전용 SSO + 개발용 로컬 로그인, 초대·역할, 감사 해시 체인, 랜딩·콘솔 UI, MFA·세션 정책(ADR-0010), CI. 53 PASS, verify 25 PASS |
| **2. Vault·Integration Hub** | 봉투 암호화(테넌트 DEK, KEK는 KMS/OpenBao), 마스킹, 회전, 폐기, 만료, 접근 로그, 4-eyes reveal · Provider Preset 13종, 동적 인증 폼(API Key, Bearer, OAuth2, Basic, DB, Custom) · 연결 테스트 결과 코드 7종 · SSRF/egress 통제 | 지시서 1편 §10 체크리스트 16항, S1–S7 보안 테스트, 실제 외부 연결(키가 없으면 SKIPPED) | 🟡 2a 완료(봉투 암호화·회전·shred, 프리셋 10종, 결과 7종, egress 가드, 104 PASS). 2b 진행: PostgreSQL ✅ · MySQL ✅ · S3 ✅ · 테스트 제한 ✅ · 호환 프리셋 30종 + 사설 CA ✅ (ADR-0011) · Redis·Valkey·ClickHouse ✅ · MongoDB(Atlas SRV 포함) ✅ · SQL Server·Azure SQL ✅ (213 PASS). 남음: OAuth2, GraphQL·MCP·웹훅, 4-eyes reveal, 만료, Oracle·Elasticsearch 커넥터, KMS 어댑터 |
| **3. 데이터 코어** | job 디스패처(`udcp_system`), lease와 fencing, reaper, outbox relay · RAW(S3 불변) → STAGING → STANDARD · 체크포인트, DLQ, 대사 · 테넌트별 데이터 스키마와 롤 · 스키마 추론, 품질 규칙, 계보 | §15 시나리오 1, 2, 4, 5, 7, 9, 10, 11 | |
| **4. AI 데이터 비서** | 채팅 UI(스트리밍) · Claude 기반 에이전트 + 도구(소스 미리보기, 스키마, SQL 읽기 롤, 웹 조사, 문서 검색) · **가공 제안 N개 → 다중 선택 → 결과 표** · 프롬프트 인젝션 방어, 비밀 비노출, 비용 한도 · 대화와 결과의 데이터 버전 기록 | AI 쓰기 작업은 승인 없이 실행 불가, 비밀 canary 미노출, 평가 세트 통과율 기준 | |
| **5. 결과 제공** | Excel, CSV, Parquet 내보내기 · **테넌트 전용 REST API**(API Key, 스코프, 레이트리밋, OpenAPI) · **레시피 URL**(정의만 압축 인코딩, 열 때 권한 재검사) · 예약 실행, 웹훅, 알림 | 공유 URL 재현 e2e, API 키 스코프, 레이트리밋 테스트 | |
| **6. 멀티 AI** | Provider 추가(OpenAI, Gemini, xAI, Perplexity) · 라우팅, 폴백, 교차 검증 L2/L3 · MCP Gateway · CLI 에이전트 컨테이너 격리 · AI Control Center | 각 Provider는 실제 호출 healthCheck 성공 전까지 UNVERIFIED | |
| **7. 대규모 수집** | CDC(Kafka, Debezium), 오케스트레이션(Airflow), 롱테일 커넥터(내장 Connector, Airbyte 제외: ADR-0009) | §15-3, 6 + slot lag 알람 | |
| **8. 상용 운영** | 과금(플랜, 사용량), 테넌트 쿼터 · CI/CD, IaC, 무중단 배포 · 이미지 digest와 스캔 · 백업과 복구 리허설(RPO 5분, RTO 30분) · 부하·카오스 테스트 · SLO 대시보드와 알람 · 보안 점검(ASVS L2) | §15-13 + SLO 충족 | |

**모든 단계에 공통으로 계속 적용**: CI(단계 1 중 도입), OTel 계측, 한국어 오류 안내, 접근성, 문서와 progress 기록.

## 순서의 이유
- **계정과 워크스페이스가 맨 앞이다.** 가입형 SaaS에서 테넌트를 판별할 수단이 없으면 다른 모든 기능이 격리를 보장할 수 없다. 기존 계획은 Keycloak을 Phase 8에 두었는데, 앞으로 옮겼다.
- **Vault가 AI보다 먼저다.** AI 비서는 사용자 키로 데이터를 가져온다. 키를 안전하게 다루는 경로가 먼저 있어야 AI가 키를 보지 않는 구조를 만들 수 있다.
- **데이터 코어가 AI보다 먼저다.** "가공 제안 → 표"는 job, 스키마, 품질, 계보 위에서만 재현할 수 있다.
- **멀티 AI는 범위에서 빼지 않는다.** 단일 Provider로 평가 기준을 먼저 세운 뒤 붙인다. 기준이 없으면 어느 AI가 나은지 판단할 수 없다.
