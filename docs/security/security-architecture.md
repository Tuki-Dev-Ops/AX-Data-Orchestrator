# 보안 · 권한 아키텍처 — 산출물 10

상태: 초안 · 근거: 지시서 3편 + 프로토타입 보안 리뷰(2026-12-16, ecc:security-reviewer)

## 1. 신원과 인증
- **사용자**: Keycloak(OIDC, Apache-2.0)에 위임한다. MFA는 운영 환경에서 필수로 켠다(TOTP/WebAuthn). UDCP는 액세스 토큰만 검증하며 비밀번호를 저장하지 않는다.
- **서비스와 Open API 소비자**: `api_clients`에 키 해시(SHA-256, 256비트 랜덤 원문)와 만료일, 폐기 상태, 스코프, 쿼터를 둔다. 비교는 상수 시간으로 한다.
- 세션은 짧은 액세스 토큰(15분)과 refresh 토큰으로 운영한다. 브라우저에는 HttpOnly·Secure·SameSite=Lax 쿠키를 쓰고 CSRF 토큰을 함께 둔다.

## 2. 권한 (RBAC + 리소스 grant)
| 롤 | 핵심 권한 |
|---|---|
| admin | 전체 |
| integration_engineer | 연결 생성·수정·테스트, secret **입력**(조회 불가), 파이프라인 작성 |
| security_officer | secret reveal·회전·폐기, 연결 승인, 감사 조회, rekey, grant 관리 |
| data_engineer | 파이프라인 실행, 데이터셋, Change Request 작성 |
| analyst | SQL Studio(읽기 전용 롤), 데이터셋 조회, export(분류 등급 제한) |
| viewer | 조회 |

- **복호화 권한 분리**: "사용(use)"은 커넥터 내부 메모리에서만 일어나고 평문이 밖으로 나가지 않는다. "열람(reveal)"은 security_officer만 할 수 있으며 사유 입력이 필수다. 모든 열람은 감사 기록에 남는다.
- **4-eyes**: 연결 승인, Change Request, 운영 환경 secret 회전은 요청자와 승인자가 달라야 한다.
- 데이터 접근: `datasets.classification`과 사용자 clearance를 비교한다. restricted 열은 마스킹된 뷰로만 노출한다.

## 3. Secrets Vault (봉투 암호화)
- **암호화 구조**: secret 버전마다 DEK(AES-256-GCM, 96비트 랜덤 nonce)를 새로 만든다. DEK는 KEK로 wrap한다.
  - KEK는 개발 환경에서 `.env` 키링을 쓴다.
  - 운영 환경에서는 클라우드 KMS나 OpenBao(MPL-2.0)의 Transit을 쓴다.
  - **KEK는 DB와 DB 백업 어디에도 두지 않는다.**
- **AAD**: `tenant:connection:environment:version`. 행을 복사하거나 다른 환경으로 옮기면 복호화가 실패한다.
- **환경 분리**: 각 서버 프로세스는 자기 `APP_ENV`의 키링만 로드한다. 개발 서버는 운영 secret을 복호화할 수 없다.
- **회전**: 새 버전을 만들면 이전 버전은 superseded가 된다.
- **폐기**: ciphertext와 wrapped DEK를 파기하고(crypto-shred), 연결 상태를 NOT_CONFIGURED로 바꾼다.
- **rekey**: KEK 교체 시 DEK만 다시 wrap한다.
- **동시성**: secret 쓰기는 연결 단위 `SELECT … FOR UPDATE` 아래에서 한다. 회전형 refresh_token이 유실되는 것을 막기 위해서다(리뷰 M5).
- **마스킹**: 기본은 `••••••••`이고, 끝 4자리는 길이가 32자 이상일 때만 표시한다(리뷰 L1).

## 4. 프로토타입 보안 리뷰 → 구현 필수 요구사항
리뷰 대상은 `prototypes/integration-hub-fastapi`다. 프로토타입 자체는 스택 결정 전이라 수정하지 않는다. 아래 항목은 **어떤 스택으로 구현하든 Phase 2 완료 조건**이다.

| ID | 위협 | 필수 대책 | 검증 테스트 |
|---|---|---|---|
| S1 (Critical) | **SSRF와 자격증명 유출**: secret 입력 권한만 있는 사용자가 endpoint, token_url, DB host를 공격자 서버로 바꾸면 저장된 키가 그 서버로 전송된다. 이는 reveal 권한 분리를 우회하는 것이다 | ① endpoint, token_url, host를 바꾸면 **승인을 해제하고 secret을 다시 입력**받는다. ② 연결 시점에 resolve한 IP를 검증하고 그 IP로 고정한다(DNS rebinding 방지). HTTP는 global IP만 허용하고, 내부 DB와 Redis는 `egress_allowlist`(host:port)로 허용한다. ③ redirect를 따라가지 않는다. ④ precheck 결과에 resolve한 IP를 노출하지 않는다 | `tests/security/ssrf_*`: 169.254.169.254, 127.0.0.1, `[::ffff:127.0.0.1]`, DNS rebinding, 302 redirect |
| S2 (Critical) | **SQL read-only 우회**: 문자열 파서는 주석, `$$` 인용, `E'\''`로 우회할 수 있다. 세션 단위 read-only는 `SET … off`로 해제된다. 부작용이 있는 함수도 막지 못한다 | **DB 권한으로 강제**한다. SELECT 전용 롤을 쓰고, 롤 수준의 read-only를 설정한다(로컬 환경 `udcp_reader`로 검증 완료). 문장 수 제한은 파서 라이브러리(pglast 등)로 하고 단일 SELECT만 허용한다. 서버 측 LIMIT, named cursor, statement_timeout을 건다. MySQL은 SELECT 전용 계정, `START TRANSACTION READ ONLY`, `max_execution_time`을 쓴다 | `tests/security/sql_guard_*` 우회 코퍼스 |
| S3 (High) | 승인과 RBAC 우회: 미승인 연결도 test가 가능하다. analyst가 dataset params로 임의 SQL, DELETE, 다른 bucket에 접근할 수 있다 | 서비스 계층에서 권한을 재확인한다(라우터에만 의존하지 않는다). REST 수집은 GET/HEAD만 허용하고, GraphQL은 mutation을 거부한다. bucket과 prefix는 연결 설정의 allowlist로 제한한다 | 권한 매트릭스 테스트 |
| S4 (High) | OAuth state 재사용과 login CSRF | nonce를 서버에 저장하고 한 번만 쓰게 한다. state의 user와 콜백의 세션 user가 같은지 확인한다. PKCE를 쓴다. `authorize_params`가 state와 redirect_uri를 덮어쓰지 못하게 한다. authorization_url은 https만 허용한다 | 재사용·교차 사용자 테스트 |
| S5 (High) | 로그 redaction 누락: traceback, httpx URL 쿼리, 필터가 없는 handler | logger 수준이 아니라 **record factory 수준에서 redact**한다(`exc_text` 포함). HTTP 클라이언트 로그는 WARNING 이상만 남긴다. query string으로 키를 보내는 방식은 Provider가 요구할 때만 허용한다 | 비밀값을 심어 둔 canary 문자열이 로그와 DB 전체에서 0건 검색되어야 함 |
| S6 (Medium) | 응답 크기 DoS, MCP 도구 무제한 호출, Redis 전체 키 덤프 | 바이트 상한을 두고 스트리밍으로 받는다. MCP는 연결별 tool allowlist를 두고 기본은 deny로 한다. Redis는 key prefix를 강제한다 | 상한 테스트 |
| S7 (Low) | 평문 config에 Authorization 헤더가 들어갈 수 있음 | 민감한 헤더 이름은 config에 넣지 못하게 거부하고 custom auth(secret)로 유도한다 | 스키마 검증 |

## 5. 네트워크와 인프라
- 모든 인프라 포트는 `127.0.0.1`에만 바인딩한다(compose에 적용됨). 외부 노출은 리버스 프록시(TLS) 하나로 한다.
- 컨테이너는 공식 이미지만 쓰고 digest로 고정한다. 이미지 스캔(Trivy)과 SBOM을 만든다. Bitnami 이미지는 쓰지 않는다.
- 워커 egress: 기본은 deny이고, 연결별 allowlist만 연다(S1과 연동).

## 6. 애플리케이션 보안
- **입력**: 모든 API 입력은 스키마로 검증한다(OpenAPI 계약). 파일 업로드는 확장자가 아니라 magic byte로 형식을 판정한다. 크기 상한, zip bomb 방어, CSV formula injection 방어(내보낼 때 `=`, `+`, `-`, `@`로 시작하는 셀 앞에 `'`를 붙임)를 적용한다.
- **XSS/CSRF**: React의 기본 이스케이프를 쓰고 `dangerouslySetInnerHTML`을 금지한다. CSP, CSRF 토큰, SameSite를 적용한다.
- **Rate limit**: 사용자, API client, IP 단위로 Valkey token bucket을 둔다. Open API는 스코프별 쿼터를 둔다.
- **반출 통제(§15-14)**: export와 Open API는 데이터 분류와 사용자 clearance를 확인한다. 대량 export는 승인을 받아야 하고 감사 기록에 남는다.

## 7. 개인정보 (지시서 누락 → 추가)
- 수집할 때 민감정보 탐지기(정규식과 사전: 주민등록번호, 전화번호, 이메일, 계좌번호, 카드번호)로 열 단위 분류를 제안하고, 사람이 승인한다.
- 보존 기간을 데이터셋별로 설정한다. 기간이 지나면 파기 job이 RAW(S3 객체)와 하위 계층을 함께 파기하고 파기 증적을 남긴다(개인정보보호법상 파기 의무).
- AI Provider로 보낼 때는 분류 등급이 confidential 이상인 열을 마스킹하거나 샘플링한다. Provider별 최대 허용 등급을 넘으면 차단한다(11 §8b).

## 8. AI 보안
- **AI 권한**: AI는 운영 DB에 DDL이나 DML을 직접 실행할 수 없다. Change Request만 만들 수 있다(04 §2.6).
- **프롬프트 인젝션**: 수집 데이터, 웹 결과, 다른 Agent의 출력은 모두 `untrusted` 봉투에 담아 전달한다. 그 안의 문장은 도구 호출 권한을 만들지 못한다. 도구 권한은 Engine이 Task 위험 등급으로 미리 정한다.
- **Memory**: 저장 전에 비밀값 스캐너를 통과해야 한다. 추론은 `claim`으로 저장하고 `verified`와 구분한다.
- **CLI 에이전트**: 일회용 컨테이너, egress allowlist, worktree만 마운트한다(11 §8b).

## 9. 감사
- `audit.audit_events`는 append-only다. 애플리케이션 롤은 INSERT 권한만 가지고, 해시 체인으로 변조를 탐지한다.
- 감사 대상: secret의 모든 접근, 권한 변경, 승인, Change Request, export, SQL 실행, AI 도구 호출, 파이프라인 실행과 중지.
