# 진행 기록

## 2026-12-16 — Phase 0 설계 · Phase 1a 환경

**한 일**
- P0 분석: 프로젝트 폴더가 비어 있었다. 기존 UDCP 코드, 하네스, A1–A17 정의가 없었다.
- 지시서 3편을 비판적으로 검토했다(docs/architecture/00, 11 §1).
- 설계 산출물 12종을 작성했다. AI Provider 실제 지원 범위를 웹 조사와 로컬 확인으로 정리했다(10).
- 독립 리뷰 2회를 받았다.
  - ecc:architect: HIGH 9건 → 04, ERD, retry-recovery, 11에 반영
  - ecc:security-reviewer: Critical 3건, High 3건 → security-architecture §4 S1–S7 필수 요구사항으로 반영
- 초기 환경을 구축했다: compose core와 observability, 최소 권한 Postgres 롤과 스키마, 비밀 자동 생성 스크립트.

**검증**
- `make verify`: 17 PASS / 0 FAIL / 0 SKIPPED. mock은 쓰지 않았다(실제 컨테이너 접속).

**결정 대기**
- ADR-0002 백엔드 런타임
- ADR-0007 테넌시
- Airbyte 채택 여부
- 용량 목표(ADR-0008)
- git init

**미검증 또는 미착수**
- 애플리케이션 코드(api-server, worker, control-center)
- 모든 AI Provider 실제 호출: API 키가 없다. Codex만 ChatGPT 로그인으로 설치되어 있다.
- Antigravity CLI는 미설치다.

## 2026-12-16 (2) — 결정 반영 · Phase 1b 골격

**사용자 결정**: 권장안(FastAPI)으로 진행한다. 멀티 테넌트로 간다(ADR-0007 채택). Airbyte를 진행한다. API Key 발급은 사용자가 별도로 진행한다. git init을 수행한다(커밋은 하지 않았다).

**한 일**
- `apps/api-server` 골격을 만들었다.
  - config: APP_ENV 검증
  - redact: LogRecord factory 방식
  - errors: 05 공통 모델, problem+json
  - db: `tenant_session`
  - state_machine: 낙관적 잠금, 이력, outbox, lease fencing용 `extra_where`
  - main: traceparent → X-Trace-Id, health, meta
- `database/migrations` 0001을 추가했다.
  - 테이블: platform.tenants, jobs, state_transitions, outbox, idempotency_keys
  - 모든 테이블에 RLS ENABLE과 FORCE를 걸었다. 정책은 `nullif(current_setting('app.tenant_id', true), '')::uuid`이며, 테넌트 미설정 시 fail-closed다.
- Makefile에 `migrate`, `api`, `test`를 추가했다.

**검증 (실제 로컬 Postgres, mock 없음)**
- `make migrate`: 0001 head. 5개 테이블 모두 relrowsecurity와 relforcerowsecurity가 true다. udcp_app은 superuser도 BYPASSRLS도 아니다.
- `make test`: **27 PASS / 0 FAIL / 0 SKIPPED**. 검증한 항목:
  - 상태 머신 정의 닫힘(10개 머신)
  - job 전이 전수 비교
  - 이력과 outbox 동시 기록
  - 동시 전이 중 정확히 하나만 성공(실제 행 잠금 경합)
  - lease fencing
  - 테넌트 간 조회, 수정, 삽입 차단
  - 테넌트 미설정 시 0행 및 쓰기 거부
  - 풀링된 커넥션에 테넌트 컨텍스트 누수 없음
  - 500 응답에 원문 예외와 비밀 미노출, trace_id 전파
  - 로그 redaction canary

**Airbyte: 설치됨, 실제 HTTP 확인**
- abctl은 `airbytehq.github.io`가 차단되어 실패했다. 대신 helm v3.19.0과 kubectl을 체크섬 검증 후 `~/.local/bin`에 설치했다. 그 뒤 검증된 로컬 chart(`.local/airbyte-2.6.1.tgz`)를 abctl이 만든 kind 클러스터 `airbyte-abctl`에 직접 설치했다.
  - values: `infrastructure/airbyte/values.yaml`(tracking off)
- 첫 설치는 Docker CDN 연결 리셋으로 이미지 pull이 지연되어 helm `--wait` 25분 제한을 넘겼다. 호스트에서 이미지를 받아 `ctr import`로 노드에 넣은 뒤 `helm upgrade`를 했고, 릴리스는 revision 2 `deployed`다.
- 파드 10개가 모두 Running 또는 Completed다.
- `make airbyte-ui`: 127.0.0.1:18001 port-forward. `GET /`는 200, `GET /api/v1/health`는 200 `{"available":true}`.
- 관리자 비밀번호는 클러스터 Secret에만 있다. 문서와 로그에는 남기지 않는다.
- 남은 위험: kind가 호스트 `0.0.0.0:18000`에 바인딩되어 있다. 현재 ingress가 없어 응답은 없지만 LAN에 노출되는 포트다. 다시 설치할 때 `127.0.0.1`로 바꿔야 한다.
- ELv2 라이선스 법무 검토는 그대로 미해결이다(ADR-0007).

**Control Center 골격**
- 위치: `apps/control-center`
  - 공식 Vite react-ts 템플릿: React 19, TS 7
  - Tailwind 4
  - health 화면 1개
  - 오류 시 05 모델의 `error_message`(한국어)와 trace_id를 표시한다.
- `make types`: FastAPI `app.openapi()`를 `packages/types/openapi.json`으로 내보낸 뒤 `api.ts`를 생성한다.
  - 서버 없이 동작한다.
  - openapi-typescript가 TS 7과 peer 충돌을 일으켜, 강제 설치 대신 `npx`로 격리 실행한다.
- 검증
  - `npm run build`(tsc 포함) 통과
  - 실제 기동 후 `127.0.0.1:5173/api/v1/health`가 Vite 프록시 → API → Postgres를 거쳐 200 HEALTHY를 반환하고 X-Trace-Id를 전파한다.
  - 브라우저 렌더링은 확인하지 않았다.

**남은 일**
- 0001 이후 connections, secrets(vault) 테이블
- 이미지 digest 고정

## 2026-12-16 (3) — 에이전트 도구 연동

| 도구 | 출처, 고정 버전 | 범위 | 상태 |
|---|---|---|---|
| grill-me (mattpocock-skills 1.3.1) | 공식 마켓플레이스 anthropics/claude-plugins-official, sha 49dd158 | user | 설치됨. `/grill-me`는 사용자만 호출할 수 있다 |
| prompt-master 1.8.2 | github.com/nidhinjs/prompt-master @b9f82f6, 마크다운만 | `~/.claude/skills` | 설치됨. 내용 검토 완료 |
| archify | github.com/tt-a1i/archify @694919b | `~/.claude/skills` | 설치됨. 외부 전송은 명시적 PR attach(gh)뿐이다 |
| Spec Kit (`specify` v1.5.1) | github/spec-kit 태그 v1.5.1, `uv tool` | 프로젝트 `.specify/`, `.claude/skills/speckit-*` | 설치됨. 기존 파일 충돌 0건. constitution은 AGENTS.md Hard rules에 연결했다 |
| ECC 2.2.3 | affaan-m/ECC | user | 이미 전체 활성화 상태: skill 427개, agent 72개, hook 8개 |
| gstack 1.112.0.0 (“gasack”) | github.com/garrytan/gstack @eb51608. Bun 1.4.5는 GitHub 릴리스에서 sha256을 검증해 받았다 | `~/.claude/skills/gstack`, `--prefix`(`/gstack-*`, 내장 `/ship`과 충돌 회피), Core pack 10개 | 설치됨. telemetry off. Chromium과 sudo 폰트 설치는 생략(`--no-browser`). hook 2개 추가: PreToolUse destructive-guard, Stop timeline. **codex_reviews=enabled**: gstack 리뷰 skill을 실행하면 코드가 Codex(OpenAI)로 전송된다 |

- 위 도구는 실제 호출 결과를 검증하지 않았다. 설치와 등록만 확인했다(skill 목록에 노출됨).

## 2026-12-16 (4) — 비판적 점검 · 롤 분리(리뷰 §3.1·§3.2 반영)

**점검**
- 리포트: `docs/reviews/2026-12-16-critical-review.md`
- 근거: 실제 실행 + 독립 리뷰 3회(아키텍처, 보안, DB)
- 결론: 토대 P0 4개 — DB 롤, 인증, job 처리, 수집 경로.

**구현**
- `infrastructure/postgres/init/roles.psql`: 멱등 롤 모델. 첫 부팅과 `make db-roles`가 같은 파일을 쓴다. 비밀번호는 `\getenv`로 읽는다(argv 노출 없음).
  - 롤 5개: owner, migrator, app, system, reader
  - 롤 타임아웃: app은 statement 15s, lock 5s, idle-in-tx 30s
- 기존 DB 이전: `REASSIGN OWNED BY udcp_app TO udcp_owner`.
- `.env`: 기존 비밀번호를 회전하지 않고 `PG_MIGRATOR_PASSWORD`, `PG_SYSTEM_PASSWORD`만 추가했다(`bootstrap-env.sh`가 누락 키만 추가).
- Alembic은 migrator로 접속해 `SET ROLE udcp_owner`로 실행한다.
- 마이그레이션 0002
  - `platform.current_tenant()`: 테넌트 미설정 시 raise
  - tenants는 SELECT 전용 정책. 생성은 `udcp.provisioning.create_tenant`(system 롤)로만 한다.
  - 테이블별 최소 권한
  - lease 쌍 CHECK, tenants.state CHECK
  - 인덱스 교정: 디스패치, tenant-leading, FK, 만료
- API: SQLSTATE `UT001` → `TENANT.CONTEXT_MISSING`.

**검증 (실제 실행)**
- `alembic` 0002 upgrade → downgrade → upgrade 왕복 성공
- `make test`: **36 PASS / 0 FAIL**. 추가한 검증:
  - 앱 롤로 RLS 해제, 정책 삭제, DDL, 이력 수정, outbox 삭제가 모두 거부된다.
  - 앱 롤의 GRANT는 무효다.
  - 앱 롤은 테넌트를 생성할 수 없다.
  - 테넌트 미설정 시 오류가 난다.
  - DB state CHECK가 definitions.json과 일치한다.
  - API 오류 매핑이 동작한다.
- `make verify`: **20 PASS / 0 FAIL**. 추가: system 접속, migrator DDL, 앱 DDL 거부, 앱 RLS 해제 거부.
- 빈 볼륨 첫 부팅: 일회용 컨테이너로 확인. 롤 5개 생성, 스키마 소유자 udcp_owner.

**남은 P0**: 인증(Principal 의존성), `transition()` 확장과 디스패처, outbox relay, 수집 경로 ADR

## 2026-12-16 (5) — 제품 범위 확정(ADR-0008) · 단계 1 계정·워크스페이스 백엔드

**결정**: 사용자 지시에 따라 MVP가 아닌 완제품 범위의 공개 가입형 SaaS로 간다(ADR-0008). 로드맵을 다시 썼다. 인증을 Phase 8에서 단계 1로 옮겼다. Airbyte는 ELv2 법무 결론 전까지 고객 경로에서 보류한다(사용자 결정 대기).

**구현**
- Keycloak 26.8.3(공식 이미지)과 Mailpit v1.35.1(개발용 SMTP)을 compose core에 추가했다. 둘 다 127.0.0.1에만 바인딩한다.
  - Keycloak 전용 DB와 롤을 만들었다. UDCP 스키마에는 접근할 수 없다.
  - realm `udcp`: 가입, 이메일 인증 필수, 비밀번호 12자 이상, 무차별 대입 방어, refresh 회수, 한국어 기본.
  - `udcp-console`: public + PKCE S256, password grant 꺼짐.
  - `udcp-dev-tests`: 개발 전용 confidential 클라이언트. 운영 realm에는 존재하면 안 된다.
- 마이그레이션 0003
  - `memberships`(RLS)
  - `provision_tenant` / `memberships_of`: SECURITY DEFINER. 앱 롤은 이 두 함수로만 테넌트를 만들고 조회한다.
- API
  - `udcp/auth.py`: JWKS 기반 RS256 검증(iss, aud, exp, sub 필수, alg 고정), email_verified 요구, `X-Tenant-Id`는 멤버십으로만 허용.
  - `udcp/tenants.py`: `GET /me`, `POST /tenants`(사용자당 10개 제한), `GET /tenants/current`.
- 오류 모델
  - 404/405와 DB 오류(23505, 22023, 40001/40P01, UT001)를 공통 코드로 매핑했다.
  - 검증 오류에서 입력값 반향을 제거했다(리뷰 H3).
  - 500 응답에도 X-Trace-Id를 단다.
  - catalog에 5개 코드를 추가했다(70개).

**검증 (실제 Keycloak, 실제 Postgres, mock 없음)**
- `make test`: **45 PASS / 0 FAIL**
  - 신규 인증 테스트
    - 모든 비공개 라우트가 401을 반환한다.
    - 위조 RS256 토큰과 HS256 토큰을 거부한다.
    - 미인증 이메일에는 토큰이 발급되지 않는다.
  - 신규 워크스페이스 테스트
    - 가입부터 워크스페이스 생성, 현재 워크스페이스 조회까지의 흐름이 동작한다.
    - 중복 slug는 409다.
    - 다른 사용자의 워크스페이스에 들어가면 403이다.
    - 워크스페이스가 여럿이면 선택해야 한다.
  - 그 외: 422 응답에 입력한 비밀이 반향되지 않는다.
  - 테스트 사용자는 매번 삭제한다(잔여 0).
- 0003 upgrade → downgrade → upgrade 왕복 성공.
- `make verify`: **24 PASS / 0 FAIL**(Keycloak issuer, JWKS, console password grant 거부, Mailpit 추가).

**단계 1 남은 일**
- 팀 초대와 역할 관리
- MFA, 소셜 로그인
- 콘솔 로그인 UI(PKCE)
- 감사 로그(해시 체인)
- 토큰과 세션 회수 흐름
- CI

## 2026-12-16 (6) 단계 1: Google 전용 SSO, 초대·역할, 감사 로그, 콘솔 UI

**결정**: 가입과 로그인은 Google 소셜 로그인만 쓴다(사용자 결정).

**구현**
- Keycloak `make keycloak-sync`
  - 자체 가입과 비밀번호 재설정을 끈다.
  - 브라우저 흐름은 Identity Provider Redirector(google)만 쓴다.
  - Google IdP는 `.env`의 GOOGLE_CLIENT_ID/SECRET이 있을 때만 등록하고, 없으면 SKIP한다.
- 마이그레이션 0004
  - 멤버 email 컬럼, 마지막 소유자 보호 트리거(UT002)
  - 초대 테이블: 토큰은 sha256만 저장, 수락은 SECURITY DEFINER 함수로만 한다(UT003).
  - 감사 로그: 테넌트별 해시 체인, `audit.first_broken_seq()`로 위변조를 검출한다.
- API
  - 멤버 조회, 초대(Mailpit 메일, 링크의 토큰은 URL fragment에만 담긴다), 초대 취소·수락
  - 역할 변경, 내보내기·나가기
  - 감사 로그 조회(체인 무결성 포함)
- 콘솔(apps/control-center)
  - oidc-client-ts PKCE, 토큰은 메모리에만 둔다.
  - 화면: 랜딩(Google로 시작), /callback, /invite, 첫 워크스페이스 생성, 워크스페이스 전환, 멤버·초대, 감사 로그
  - 시작 시 iframe silent 로그인은 쓰지 않는다. Keycloak CSP(frame-ancestors 'self')가 막기 때문이다. 토큰 갱신은 refresh token으로 한다.

**검증 (실제 Keycloak, 실제 Postgres, 실제 Mailpit, mock 없음)**
- `make test`: **50 PASS / 0 FAIL**(초대·수락·역할 규칙·감사 체인 위변조 검출 포함)
- 0004 upgrade → downgrade → upgrade 왕복 성공
- `make verify`: **24 PASS / 0 FAIL**
- 콘솔: `npm run build` 성공, oxlint 오류 0(경고 3)
- 브라우저: 랜딩 화면이 콘솔 오류 없이 렌더링된다.
- Keycloak authorize(kc_idp_hint=google)는 400을 반환한다. Google IdP가 아직 없어서 막힌 것으로, 의도한 fail-closed 동작이다.

**미검증 (UNVERIFIED)**
- Google 로그인 E2E: GOOGLE_CLIENT_ID/SECRET 입력과 `make keycloak-sync` 후 확인한다.
- 로그인 후 콘솔 화면: 실제 브라우저로 확인하지 않았다. API 흐름은 테스트로 검증했다.

**단계 1 남은 일**
- MFA: Google 2단계 인증에 의존하므로 정책을 문서화해야 한다.
- 토큰과 세션 회수
- CI
- BFF 전환(공개 출시 전)
- 테스트 잔여 데이터 정리

## 2026-12-16 (7) 개발용 로그인, 랜딩·콘솔 디자인, Airbyte 제외, 1단계 마무리

**사용자 결정**
- 개발 서버에서는 Google 로그인을 건너뛴다.
- 랜딩 사이트를 만들고, Datadog 느낌으로 디자인한다.
- Airbyte는 뺀다.
- gstack codex_reviews는 끈다.
- 2단계 인증은 권장안대로 한다.

**구현**
- 개발용 로그인(ADR-0010)
  - `APP_ENV=development`이고 Google 자격증명이 없을 때만 Keycloak 이메일·비밀번호 가입과 로그인을 켠다.
  - 인증 메일은 Mailpit으로 간다.
- 디자인
  - ui-ux-pro-max 추천에서 가져온 것: 앱 셸, 고밀도 대시보드 구조, 대비 4.5:1 이상.
  - 사용자 요청으로 바꾼 것: 어두운 잉크 바탕과 보라 강조색.
  - 토큰은 `src/index.css` `@theme`에 있다.
  - 대비 계산값: 본문 16:1, 보조 글자 7.2:1, 흐린 글자 4.75:1, 보라 버튼 위 흰 글자 5.3:1.
- 랜딩(`/`): 히어로(예시 데이터로 표시한 제품 화면), 작동 방식 3단계, 기능(사용 가능과 준비 중 구분), 보안, CTA.
- 콘솔(`/app`)
  - 사이드바와 상단 경로 표시. 모바일에서는 가로 메뉴.
  - 화면: 개요(실제 데이터 KPI, 시작하기 체크리스트, 최근 활동), 멤버, 감사 로그(로그 테이블)
  - 경로마다 주소가 따로 있어 링크로 바로 열린다.
- 로그인 버그 수정: React StrictMode에서 인가 코드를 두 번 교환해 400이 나던 문제를 고쳤다.
- 세션 정책
  - access token 5분, refresh token 1회 사용, 세션 유휴 30분·최대 10시간
  - 로그아웃 시 토큰 폐기
  - 사용자가 Keycloak 계정 콘솔에서 기기를 직접 관리
- Airbyte 제외(ADR-0009)
  - 문서, Makefile, `infrastructure/airbyte/`를 정리했다.
  - kind 컨테이너는 멈추기만 했다. 삭제는 승인 대기다.
- gstack: `codex_reviews disabled`. 외부로 코드를 보내지 않는다.
- 테스트 데이터
  - 테스트 slug 접두사를 `zz_test_`로 바꿨다.
  - `make test-clean`(개발 DB 전용)을 `make test` 끝에 자동 실행한다.
  - 기존 잔여 워크스페이스 253개를 정리했다.
- 테스트가 잔여 데이터에 기대던 문제를 고쳤다.
  - 빈 테이블에서는 RLS 정책 함수가 평가되지 않는다.
  - 보안 영향은 없다. 행이 없어 보여 줄 데이터가 없고, 쓰기는 행마다 검사되기 때문이다.
- CI: `.github/workflows/ci.yml`(web build·lint, api는 실제 compose 스택으로 verify, test, 타입 동기화 확인)과 `make ci`.

**검증 (실제 서비스, mock 없음)**
- `make test`: **53 PASS**. 깨끗한 DB에서 테스트 파일 6개를 각각 단독으로 돌려도 모두 PASS.
- 추가 테스트: refresh 1회 사용, 폐기 후 갱신 불가, 내보낸 멤버의 기존 토큰 거부
- `make verify`: **25 PASS**(개발 로그인 정책 검사 추가)
- `make ci` 로컬 실행 PASS
- 브라우저 E2E(실제 Keycloak 폼 로그인)
  - 진행: 랜딩 → 로그인 → 첫 워크스페이스 생성 → 개요 KPI → 멤버 초대
  - 결과: 모두 성공
  - 정리: E2E 계정과 워크스페이스는 삭제했다.
- GitHub Actions: 아직 push하지 않았다. 원격에서 실행된 적이 없다(UNVERIFIED).

**남은 일**
- Google 로그인 E2E: 자격증명 대기
- Keycloak 로그인 화면 테마: 현재 기본 테마
- BFF 전환(공개 출시 전)
- 2단계(Vault·Integration Hub)

## 2026-12-16 (8) 단계 2a: Vault·연결 허브, 랜딩·콘솔 재디자인

**한 일**
- Vault (`udcp/vault.py`)
  - AES-256-GCM 봉투 암호화를 쓴다. 키 버전마다 DEK를 따로 만들고, 그 DEK를 환경별 KEK 키링(`UDCP_VAULT_KEYS_<ENV>`)으로 감싼다.
  - AAD는 `tenant:connection:env:version`이다.
  - 재래핑(KEK 교체), 마스킹 힌트(32자 이상일 때만 끝 4자), crypto-shred를 지원한다.
  - production 키링은 거부한다. KMS/OpenBao 어댑터는 TODO다.
- Egress 가드 (`udcp/egress.py`)
  - 주소는 한 번만 확인하고 IP를 고정한다.
  - 공인 주소만 허용한다. NAT64, 6to4, Teredo, IPv4-mapped 주소는 막는다.
  - 리다이렉트는 따라가지 않는다. 응답은 64KB, 전체 15초로 제한한다.
  - Host 헤더는 위조할 수 없다.
- 연결 API (`udcp/connections.py`)
  - 프리셋 10개와 사용자 지정 REST를 지원한다.
  - 연결을 저장하면 실제로 호출해 보고, 결과(7가지)는 상태 기계로만 반영한다.
  - S1: 엔드포인트나 헤더를 바꾸면 키를 파기하고 `NOT_CONFIGURED`로 되돌린다.
  - S7: 전송용 헤더와 민감 헤더는 거부한다.
  - 테스트 도중 키나 설정이 바뀌면 결과를 반영하지 않는다(superseded).
- 마이그레이션
  - 0005: connections, secret_versions, RLS FORCE.
  - 0006 하드닝:
    - 복합 FK
    - app 역할의 키 자료 UPDATE/DELETE 권한 회수
    - SECURITY DEFINER shred/delete 함수
    - `guard_state` 트리거(UT004)
  - 왕복(down 0005 → up head) 확인.
- 보안 리뷰(ecc:security-reviewer)
  - Critical: 없음.
  - Medium 4건 모두 수정: Host 헤더 위조, 낡은 결과 덮어쓰기, 전체 데드라인, 터널 주소.
- 디자인
  - Toss풍 화이트 테마, Pretendard, SVG 로고.
  - Emil Kowalski 스킬(@8660ace, MIT)을 `~/.claude/skills`에 설치했다.
  - Impeccable 흐름을 따랐다: PRODUCT.md(인터뷰 없이 작성, 추정 표시), `.impeccable/surfaces/` 방향 계약.
- 랜딩
  - 히어로: cobe 2(MIT) WebGL 지구본. 드래그로 돌릴 수 있고, 데이터 흐름 아크와 앵커 라벨이 있으며, 모션 줄이기 설정을 따른다.
  - 사용자 요청 반영: 입체감 강화, 흐름 예시를 각진 선으로, "모든 데이터(API·DB to DB) 연동 플랫폼" 포지셔닝.
  - DB·S3·GraphQL·웹훅·MCP는 `곧 열려요`로 표시한다.

**검증**
- `make test`: **104 PASS**
- 실제 공급자에 잘못된 키로 호출(anthropic, openai, github): AUTH_FAILED 3 PASS
- `npm run build` PASS, oxlint 에러 0
- `impeccable detect`: 지적 0건
- first-viewport 검사(1440, 390) 모두 PASS

**남은 일 (2b)**
- OAuth2 연결
- DB·S3 커넥터
- GraphQL, MCP, 웹훅
- 키 열람 4-eyes 승인
- 키 만료 관리
- 테넌트별 `/test` 호출 제한
- KMS 어댑터
- SNI 불일치 테스트
- 환경 간 키링이 다른지 시작 시 확인

**추가 (8-1) 사용자 피드백 반영**
- 히어로
  - "예시 화면" 칩을 뺐다.
  - 지구본 라벨에는 숫자를 넣지 않는다.
  - PostgreSQL·S3 라벨은 "곧 열려요"로 표시한다(규칙 1).
- 지구본 입체감
  - 조명 shading 1, 블루 그림자, 마커 높이를 적용했다.
  - 회전은 ±0.45rad로만 흔들고, 드래그한 뒤에는 제자리로 돌아온다.
  - 경로마다 옅은 트랙을 깔고 그 위로 펄스가 흐른다.
- 흐름도
  - 둥근 노드로 되돌렸다.
  - 연결선은 90도로 꺾이고 모서리를 10px 둥글렸다.
  - 모바일은 세로 레이아웃으로 바꿨다.
- 콘솔 문구: "서비스 연결"을 "데이터 연결"로 바꿨다.
- Impeccable finish review
  - 남은 지적은 모두 처리했다.
  - 땅 점 색은 사용자의 입체감 요청에 따라 유지한다.
  - DESIGN.md와 `.impeccable/design.json`을 작성했다.
- 콘솔 E2E(테스트 계정)
  - 워크스페이스 생성
  - GitHub 잘못된 키 → AUTH_FAILED("키가 맞지 않아요"), 힌트는 끝 4자리만 표시
  - 이후 계정, 워크스페이스, 자격증명 파일을 삭제했다.

## (8-2) 2026-12-17 Airbyte 잔여물 삭제 · 랜딩 평면 지도/애니메이션
- Airbyte 잔여물 삭제(사용자 승인): abctl 컨테이너, kind 네트워크, ~/.airbyte, .local/airbyte-*, abctl 바이너리, airbyte/kindest 이미지 → 약 17GB 회수. `docker images | grep -E 'airbyte|kindest'` 결과 0건.
- 히어로: 3D 지구본 → 평면 점 지도(cobe flatten)를 전면 배경으로. 마스크로 가장자리를 페이드.
  - 경로를 펄스로 표현하고, 펄스가 허브에 도착하면 허브가 커진다.
  - 출처 위치는 극지방과 서울 대척점을 피했다. 평면 투영에서 선이 찢어지기 때문. 남극 조각이 보이지 않도록 하단을 일찍 페이드했다.
- 애니메이션
  - 스크롤 등장(순차), 연결선 그리기, 체크 표시 그리기, 단계 구분선 채우기
  - 연결 서비스 마키
  - reduced-motion을 존중한다.
- 흐름도: 포트 원을 끝점에 두고 행을 노드 중심에 맞췄다. 선 마감 문제를 고쳤다.
- 검증: tsc, oxlint 0 error, build OK. 브라우저(1854px)에서 육안 확인: 엇나간 선 없음, 핀 4개가 읽힘, 흐름도 정상.

## (8-3) 2026-12-17 GitHub 첫 푸시 · CI 통과
- 원격: github.com/Tuki-Dev-Ops/AX-Data-Orchestrator (public). `main`에 푸시했다(사용자 승인).
  - 커밋 작성자는 Tuki-Dev-Ops의 noreply 주소다.
  - `.env`와 `.local/`은 제외했다. `.env.example`은 키 이름만 담는다.
- 깨끗한 DB에서 CI가 실패해 고쳤다.
  - 0006: FK 검증이 FORCE RLS 아래에서 current_tenant()를 호출해 예외가 났다. 마이그레이션 트랜잭션 안에서 FK를 추가하는 동안만 FORCE를 해제하고 다시 켰다.
  - 확인: 임시 DB(udcp_cifresh, 확인 후 삭제)에서 0001→0006 OK. FORCE=t 두 테이블 모두. 로컬 make test 104 PASS.
- packages/types: 2a 연결 엔드포인트에 맞춰 OpenAPI 타입을 다시 생성했다(추가분만).
- CI run 49944921696: api ✓ / web ✓.
- 남은 일: Actions의 Node 20 지원 종료 경고 → checkout/setup-node/setup-uv 버전 업.

## (9) 2026-12-17 2b-1 PostgreSQL 연결 · CI Node 24
- CI: actions를 Node 24 메이저로 올렸다(checkout v7, setup-node v7, setup-uv v10.4.2). run 49945587065에서 api ✓ web ✓, Node 20 경고 0건.
- PostgreSQL 연결 (프리셋 `postgresql`, kind=postgres, 인증은 기존 basic을 재사용해 마이그레이션 없음)
  - 설정: host / port / database / sslmode. sslmode는 verify-full(기본) / require / disable.
  - 연결 테스트는 로그인만 하고 쿼리는 보내지 않는다.
  - egress.pin으로 IP 고정(hostaddr). 사설 주소와 sslmode=disable은 allowlist에 있을 때만 허용한다.
  - libpq 하드닝: sslcertmode=disable, passfile=/dev/null, gssencmode=disable, require_auth=scram(md5는 verify-full일 때만), PG* 환경변수 제거.
  - host·port·sslmode가 바뀌면 비밀번호를 파기한다(SECRET_BOUND).
  - 결과 분류는 libpq 메시지로 한다. 영어 메시지만 지원하고, 그 외는 DB.CONNECTION_FAILED로 떨어진다(shortcut으로 표시).
- 보안 리뷰(ecc:security-reviewer)
  - High 2건 수정: 로그인 후 쿼리 무기한 대기, 서버가 인증 방식을 고르는 문제.
  - Medium 1건 수정: PG* 환경변수.
  - Low(테넌트별 /test 제한)는 2b 다음 항목으로 남겼다.
- UI: 연결 추가 폼에 DB 입력란을 추가했다. 랜딩, 소스 화면, PRODUCT.md에서 PostgreSQL을 '곧 열려요'에서 '연결 가능'으로 바꿨다.
- 검증: make test **117 PASS**, 1 SKIPPED(anthropic 네트워크). 실제 로컬 Postgres 로그인 결과 5종(CONNECTED, AUTH_FAILED, VAL.INVALID_CONFIG, PERM.DENIED, TLS_FAILED)과 egress 차단 4종을 확인했다. tsc와 build OK.
  - github 실호출 테스트는 이 네트워크의 DNS64(64:ff9b::/96) 응답 때문에 가드가 차단해 SKIPPED였다. 설계대로의 동작이다.
- 미검증: 브라우저에서 DB 폼으로 실제 저장·테스트해 보는 E2E. 외부 TLS(verify-full) DB에 실제로 연결해 보는 것(접근 가능한 외부 DB가 없음).
- 2b 남은 일: MySQL, S3, GraphQL, MCP, 웹훅, OAuth2, 4-eyes reveal, 만료, 테넌트별 /test 제한, KMS 어댑터, SNI 불일치 테스트, 키링 환경 분리 확인.

## (9-1) 2026-12-17 2b-2 테넌트별 연결 확인 횟수 제한
- `/connections/{id}/test`: 워크스페이스당 60초에 10회까지 허용한다. 초과하면 429와 새 코드 `RATE.TEST_LIMITED`("연결 확인을 너무 자주 했어요…")를 돌려준다.
  - 기존 RATE.LIMITED는 "자동으로 재시도"라는 안내 문구가 맞지 않아 새 코드를 만들었다. catalog.json과 05 문서를 갱신했다.
- shortcut: 프로세스 안에서 세는 창이다. API 워커가 N개면 실제 한도는 N배가 된다. 수평 확장할 때 Valkey로 옮긴다.
- 검증: make test **118 PASS**(제한 초과 429, 다른 워크스페이스는 영향 없음).

## (9-2) 2026-12-17 2b-3 MySQL 연결
- 프리셋 `mysql`(kind=mysql). 드라이버는 PyMySQL(MIT)이다. sslmode는 verify-full(기본)과 disable(allowlist에서만)만 허용한다.
  - require 모드는 받지 않는다. caching_sha2의 전체 인증 경로가 TLS 안에서 비밀번호 원문을 보내므로, 인증서 확인 없는 TLS에서는 중간자가 비밀번호를 얻을 수 있다.
- 보안 장치
  - egress.pin으로 고정한 IP에 소켓을 직접 열어 넘긴다(재조회 없음). TLS는 시스템 CA로 호스트명까지 확인한다.
  - mysql_clear_password, dialog, old_password 플러그인을 거부한다.
  - TLS가 아닐 때 서버가 준 공개키로 비밀번호를 암호화하는 경로를 거부한다.
  - local_infile=False.
  - 로그인 교환은 최대 1MB.
  - 10초 벽시계 데드라인. TLS가 원래 소켓을 detach해도 dup 소켓으로 끊을 수 있다.
- 결과: 평문(disable)에서는 서버 캐시가 비었거나 비밀번호가 틀리면 공개키 경로로 넘어가 거부된다. 그래서 둘 다 VAL.INVALID_CONFIG로 보인다. 평문에서는 둘을 구분할 수 없어 감수한다.
- 테스트 픽스처: compose `fixtures` 프로필에 `mysql-fixture`(공식 mysql:8.4, tmpfs, 127.0.0.1:13306)를 추가했다. `make fixtures`로 띄우고 CI에서도 실행한다.
  - .env에 MYSQL_FIXTURE_* 키를 추가했다(bootstrap-env가 랜덤 생성). .env.example은 키만 담는다.
- 보안 리뷰
  - High 1건 수정: TLS 이후 데드라인이 무효가 되는 문제.
  - Medium 2건 수정: 평문에서 공개키 경로, 메모리 상한.
  - Low: DNS 조회가 데드라인 밖에 있는 문제는 HTTP·PG와 같은 방식이라 그대로 두었다.
- UI: MySQL 폼(포트 3306, 보안 연결 선택지 2개). 랜딩, 소스 화면, PRODUCT.md에서 MySQL을 '연결 가능'으로 바꿨다.
- 검증: make test **129 PASS**, 1 SKIPPED(anthropic 네트워크). 실제 MySQL 8.4로 확인한 것: 결과 코드, 캐시가 빈 상태의 평문 로그인 거부, 캐시가 찬 상태의 fast path CONNECTED, 자체 서명 인증서에서 verify-full 시 TLS_FAILED, 조금씩 보내는 서버를 1.5초에 끊는 데드라인.

## (9-3) 2026-12-17 2b-4 S3 호환 저장소 연결
- 프리셋 `s3`(kind=s3). 인증은 basic을 재사용한다(username=액세스 키 ID, password=시크릿 키).
  - 설정: bucket, region(기본 us-east-1, UI 기본 ap-northeast-2), endpoint(선택). endpoint가 비면 AWS virtual-hosted, 있으면 path-style.
- 연결 테스트: SigV4로 서명한 `GET ?list-type=2&max-keys=1` 1회. 드라이버는 추가하지 않았다(s3probe.py, 직접 구현).
  - egress.get을 쓴다: IP 고정, 리다이렉트 없음, 64KB 상한.
  - 응답에서는 `<Code>`만 읽는다. 객체 이름은 반환하지 않는다. SigV4는 시크릿 키를 보내지 않는다.
- 검증
  - AWS 문서의 서명 예시값(known-answer)이 일치한다.
  - 로컬 SeaweedFS에 실제 서명 요청: CONNECTED, 시크릿 오류 → AUTH_FAILED, 키 ID 오류 → AUTH_FAILED, 버킷 없음 → VAL.INVALID_CONFIG.
  - 사설 endpoint 차단, 설정 검증.
  - make test **137 PASS**.
- UI: S3 폼(버킷, 리전, 엔드포인트, 액세스 키 ID/시크릿 키 라벨). 랜딩, 지도, 소스 화면, PRODUCT.md에서 S3를 '연결 가능'으로 바꿨다.
- 미검증: 실제 AWS S3 호출(자격증명 없음, SKIPPED), PERMISSION_DENIED(읽기 권한이 제한된 계정이 없음, 단위 테스트로만 확인).
- 보안 리뷰(S3): Critical·High 없음.
  - Medium 2건 수정: 2xx라도 ListBucketResult가 없으면 연결로 치지 않는다(규칙 1). AWS에서 bucket·region을 바꾸면 키를 파기한다.
  - Low 수정: endpoint의 `?`·`#` 거부, RequestTimeTooSkewed 매핑.
  - 재검증: make test **138 PASS**.

## (9-4) 2026-12-17 2b-5 무료 플랜 호환 서비스 프리셋 · 내부 DB 결정 · 사설 CA
- 결정: ADR-0011. 내부 DB는 PostgreSQL 17을 유지한다. 사용자 소스는 서비스별이 아니라 프로토콜 계열(PG wire, MySQL wire, S3 API, HTTP)로 지원한다.
- 프리셋 30종으로 확장. 실제 구현은 기존 PG, MySQL, S3 프로브를 재사용한다.
  - PG 계열: Neon, Supabase, Aiven, CockroachDB, YugabyteDB.
  - MySQL 계열: MariaDB, TiDB, Aiven.
  - S3 계열: AWS, R2, B2, Tigris, GCS, Supabase Storage, Storj, OCI, Wasabi, MinIO.
  - 프리셋마다 기본값(포트, sslmode, endpoint, region), 입력 힌트, 안내 문구를 둔다.
- egress: DNS64/NAT64 환경에서 `64:ff9b::/96`은 내장된 IPv4로 판정한다. 그전에는 AWS, Tigris, Storj, GitHub가 막혀 있었다.
- 사설 CA(ca_pem, 6000자 이하): PG는 임시 파일을 쓰고, require일 때 verify-ca로 명시한다. MySQL은 cadata를 쓴다. CA를 바꾸면 비밀번호를 파기한다.
- 검증
  - make test **151 PASS**, 0 SKIPPED.
  - 실제 잘못된 키로 6개 S3 서비스(AWS, B2, GCS, Tigris, Storj, OCI)를 호출해 모두 AUTH_FAILED를 받았다.
  - 브라우저 E2E로 Supabase 폼(5432, 암호화만, 풀러 안내, CA 입력란)과 GCS 폼(endpoint와 auto 리전 자동 채움)을 확인했다.
- 미검증
  - R2, Wasabi 실제 호출: 이 네트워크에서는 R2는 실제 계정이 있어야 하고, Wasabi는 DNS가 실패한다.
  - Neon, Supabase 같은 실제 외부 DB 로그인: 프로토콜만 로컬 PG와 MySQL로 검증했다.
- 보안 리뷰: Critical·High 없음.
  - Medium 수정: SIIT `::ffff:0:0:0/96`을 터널 범위에 추가했다.
  - Low 수정: CA가 있으면 verify-ca를 명시한다. S3 endpoint 경로에서 `..`, `%`, `\`, 공백을 거부한다.
- 다음: 2b-6 Redis, MongoDB, ClickHouse. 2b-7 SQL Server, Oracle, Elasticsearch/OpenSearch.

## (9-5) 2026-12-17 브랜드 Nexus · 공개 사이트를 페이지별로 분리
- 이름: 제품 브랜드를 **Nexus**로 바꿨다(사용자 지정). 코드, DB 역할, realm id는 내부 이름 `udcp`를 그대로 쓴다.
  - Keycloak realm displayName과 메일 발신자 이름을 Nexus로 바꿨다(realm-udcp.json, 로컬 realm).
- 로고: N 한 획이 출발 노드(왼쪽 아래)에서 도착 노드(오른쪽 위)로 이어지는 마크를 블루 그라데이션 타일 위에 올렸다.
  - 워드마크는 Pretendard Bold(OFL)를 윤곽선 path로 변환했다. 텍스트 노드는 없다.
  - 파일: lib/icons.tsx(Logo, Wordmark), public/favicon.svg, public/brand/nexus-{mark,logo}.svg.
- 공개 사이트를 경로별 페이지로 나눴다(pages/site/*, Landing.tsx가 경로에 따라 페이지를 고른다).
  - `/` 홈, `/services/connect` 데이터 연결, `/services/agent` AI Agent(곧 열려요), `/services/automation` 데이터 가공 자동화(곧 열려요), `/integrations` 연결 서비스, `/security` 보안, 그 밖의 경로는 404.
  - 헤더: 서비스 드롭다운(데이터 연결 · AI Agent · 데이터 가공 자동화), 연결 서비스, 보안. 모바일 메뉴가 있다.
  - 푸터: 4열(브랜드 · 서비스 · 알아보기 · 시작하기)과 하단 바.
  - 연결 서비스 섹션: 카테고리 아이콘과 연결 방식을 표시한 타일을 두 줄 마키로 반대 방향으로 흘리고, 곧 열려요 목록을 둔다.
- 규칙 1: 준비 중인 기능에는 모두 '곧 열려요'를 붙였다. 연결 서비스 문구는 "연결 방식을 실제 서버로 검증"으로 한정했다(R2, Wasabi, 호스팅 DB는 서비스별 실제 호출 미검증).
- 검증: tsc와 vite build 통과, oxlint 신규 경고 0. 브라우저에서 1440px(홈, 드롭다운, AI Agent, 데이터 연결)과 390px(모바일 메뉴, 연결 서비스)를 확인했고 가로 넘침은 없었다.

## (9-6) 2026-12-17 로그인 테마 · 서비스 페이지 다듬기
- Keycloak 로그인 테마 `nexus`(infrastructure/keycloak/themes/nexus): 공식 keycloak.v2를 상속하고 CSS, 이미지, 문구만 덮어쓴다.
  - 1024px 이상에서는 왼쪽에 브랜드 패널(블루 그라데이션, 흰 로고, 경로 그림, 태그라인)을 두고, 오른쪽에 폼을 둔다. 모바일은 한 열.
  - Pretendard 서브셋(OFL, 라이선스 동봉), 56px 소프트 입력란, 16px 라운드 버튼을 쓴다. darkMode는 끈다.
  - compose에 테마를 읽기 전용으로 마운트했다. keycloak-sync가 realm에 loginTheme=nexus와 displayName=Nexus를 적용한다.
  - 사고와 복구: kcadm `-s smtpServer.fromDisplayName=...`가 smtpServer 맵 전체를 덮어쓴 것처럼 보여, 저장소 realm 파일의 값으로 즉시 다시 넣었다. 전체 realm JSON에서 host mailpit, port 1025, 발신자 Nexus를 확인했다. 앞으로 맵 필드는 전체 값으로만 갱신한다.
- 서비스 페이지(홈 제외): 가운데 정렬 히어로에 은은한 블루 워시를 깔고, 예시 화면을 창 프레임에 담았다.
  - 헤어라인 기능 그리드(Features), 단계(Steps), 블루 CTA 패널을 공통 블록으로 만들었다.
  - 보안 페이지에 보관소와 활동 기록 예시를 추가하고, 연결 서비스 페이지에 카테고리 바로가기를 넣었다.
  - 홈은 사용자 요청대로 그대로 두었다.
- 검증: tsc와 vite build 통과. 로그인 화면은 1440px과 390px, AI Agent 페이지는 1440px 전체를 캡처해 확인했다.

## (9-7) 2026-12-17 2b-6 Redis(Valkey) · ClickHouse 연결
- Redis 계열(kind=redis): Redis, Upstash Redis, Valkey, Aiven for Valkey.
  - 프로브는 RESP를 직접 구현했다(dbprobe.probe_redis). egress.pin으로 고정한 IP에 우리 소켓으로 접속한다. TLS는 호스트 이름을 검증하고, 자체 CA(ca_pem)를 쓸 수 있다.
  - 보내는 명령은 `AUTH user pass`와 `PING` 두 개뿐이다. 응답이 정확히 `+OK`와 `+PONG`일 때만 CONNECTED로 본다.
  - 10초 전체 데드라인(타이머가 dup한 소켓을 끊는다), 응답 한 줄 4096바이트 상한을 둔다. 평문 서버에 TLS로 접속하면 TLS_FAILED로 분류한다.
  - Redis Cloud 무료 플랜은 TLS가 없어 평문 금지 규칙(허용 목록 밖)에 걸리므로 프리셋에서 뺐다.
- ClickHouse 계열(kind=clickhouse): ClickHouse, ClickHouse Cloud.
  - HTTP 인터페이스로 `SELECT 1`을 보낸다. 자격증명은 헤더(X-ClickHouse-User/Key)에 넣고 URL에는 넣지 않는다. 공용 egress.get을 쓴다.
  - 본문이 정확히 `1`일 때만 CONNECTED로 본다. Code 516/192/194 → AUTH_FAILED, 497 → PERMISSION_DENIED, 81 → VAL.INVALID_CONFIG.
- MongoDB는 보류했다. pymongo는 고정 IP 접속과 SNI 분리를 지원하지 않아 DNS 재바인딩 방어(egress 규칙)를 지킬 수 없다. 자체 OP_MSG와 SCRAM 구현으로 별도 단계에서 진행한다.
- 픽스처: clickhouse/clickhouse-server:25.8(공식 이미지, fixtures 프로필, tmpfs). Redis는 core의 Valkey를 쓴다.
- 보안 리뷰(ecc:security-reviewer, Critical/High 없음) 반영:
  - M1 공용 egress.get: httpx 타임아웃은 동작별이라 느린 TLS·헤더로 데드라인을 넘길 수 있었다. trace 훅으로 소켓을 잡아 15초 타이머가 끊는다. 끊긴 뒤의 EOF도 타임아웃으로 본다.
  - M2 `Accept-Encoding: identity`와 iter_raw로 압축 폭탄이 64KB 상한 전에 풀리지 않게 했다.
  - M3 비밀번호 없는 Redis(`without any password configured`)는 CONNECTED가 아니라 VAL.INVALID_CONFIG다. 키를 검증한 것이 아니기 때문이다.
  - L1·L3 Redis 데드라인을 DNS 전에 시작하고, 접속 직후부터 try로 감싸 fd 누수를 막았다.
  - L4 헤더에 실을 수 없는 ClickHouse 자격증명(제어문자·비ASCII) → VAL.INVALID_CONFIG.
  - L5 CONNECTED는 `X-ClickHouse-*` 응답 헤더가 있을 때만(아무 HTTP 서버나 `1`을 돌려줄 수 있다).
  - 남은 Low: L6 포트 스캔 오라클(테스트 제한 10회/분으로 완화), L7 Redis 6 미만 AUTH username.
- 검증: make test **171 PASS**, 0 SKIPPED.
  - egress: 느린 헤더 → 데드라인 안에 타임아웃, gzip 응답은 풀지 않고 원본 바이트만 받는다.
  - 실제 Valkey: CONNECTED, 잘못된 비밀번호 → AUTH_FAILED, 평문 서버에 TLS → TLS_FAILED.
  - TLS 가짜 서버(자체 서명, IP SAN): ca_pem이 있으면 CONNECTED, 없으면 TLS_FAILED.
  - 오작동 서버: 응답 없음 → TIMEOUT, 끝없는 줄 → 상한, HTTP 응답 → UNEXPECTED.
  - 실제 ClickHouse: CONNECTED, AUTH_FAILED, 없는 DB → VAL.INVALID_CONFIG.
- 미검증: Upstash, Aiven, ClickHouse Cloud 실제 호출(계정 없음). 콘솔 폼의 브라우저 E2E.

## (9-8) 2026-12-17 2b-6b MongoDB 연결
- MongoDB 계열(kind=mongodb): MongoDB, MongoDB Atlas, FerretDB.
  - pymongo는 접속 주소를 스스로 정해(IP 고정·SNI 분리 불가) egress 규칙을 지킬 수 없다. 그래서 필요한 명령 세 개(saslStart, saslContinue, ping)만 OP_MSG로 직접 만든다(udcp/mongoprobe.py).
  - BSON은 보내는 데 필요한 타입만 쓰고, 응답 읽기는 길이·깊이(8)·메시지 64KB 상한으로 막았다.
  - 인증은 SCRAM-SHA-256이다. 서버 서명(v=)이 맞아야만 CONNECTED다. 비밀번호를 모르는 서버는 통과할 수 없다(규칙 1). 반복 횟수는 4096–100000으로 제한해 CPU 폭탄을 막는다. 비ASCII 비밀번호는 SASLprep을 거친다(bidi 규칙은 미적용, 코드에 shortcut 표기).
  - 소켓·TLS·데드라인은 Redis와 같은 dbprobe._dial을 쓴다(이번에 Redis 프로브에서 공통으로 뽑았다).
  - mongodb+srv(Atlas): `srv` 설정이면 `_mongodb._tcp.<host>` SRV를 조회한다. 대상은 조회한 이름의 상위 도메인 아래여야 한다(SRV 규격의 하이재킹 방지). 그 대상을 egress.pin으로 고정한다. srv는 SECRET_BOUND에 넣었다.
  - database는 인증 데이터베이스다(기본 admin). 결과 코드: 18/11 → AUTH_FAILED, Atlas 8000 bad auth → AUTH_FAILED, 13 → PERMISSION_DENIED, 334(SHA-1 전용 사용자) → VAL.INVALID_CONFIG.
- 픽스처: mongo:8.0(공식 이미지, fixtures 프로필, tmpfs, 포트 27018). MONGO_FIXTURE_PASSWORD는 make env가 만든다.
- dnspython을 명시 의존성으로 올렸다. email-validator가 이미 끌어오던 것이라 새 패키지는 없다.
- 콘솔 폼: MongoDB 종류, mongodb+srv 토글(켜면 포트 칸이 숨는다), 인증 데이터베이스(선택). 사이트 Connect·연결 서비스 페이지에 MongoDB 방식을 추가하고 '곧 지원'에서 뺐다.
- 보안 리뷰(ecc:security-reviewer): Critical/High 없음. 거짓 CONNECTED 경로도 없음.
  - 반영 M1: getaddrinfo가 데드라인을 무시했다. egress.pin이 DNS를 별도 스레드로 돌리고 최대 5초(DNS_TIMEOUT)만 기다리게 했다. 모든 DB 프로브와 REST에 적용된다.
  - 반영 L3: 자격증명의 짝 없는 서로게이트 → UNEXPECTED가 아니라 VAL.INVALID_CONFIG.
  - 보류: 공개 접미사 상위 도메인(x.co.uk) SRV — 호스트는 테넌트가 직접 고른 곳이라 자격증명이 테넌트가 지목한 곳 밖으로 가지 않는다. SRV 조회로 내부 DNS 존재 여부를 알 수 있는 점 — 기존 호스트 조회와 같은 수준이다. 사용자 이름 SASLprep — MongoDB 드라이버 규격은 사용자 이름을 prep하지 않는다.
- 검증: make test **191 PASS**, 0 SKIPPED.
  - 실제 MongoDB 8.0: CONNECTED, 틀린 비밀번호·없는 사용자·다른 인증 DB → AUTH_FAILED, 평문 서버에 TLS → TLS_FAILED.
  - 가짜 서버: 무응답 → TIMEOUT, HTTP 응답 → UNEXPECTED, SCRAM 없는 ok → UNEXPECTED, 위조한 서버 서명 → UNEXPECTED, 반복 1억 → 거절.
  - 단위: SRV 상위 도메인 규칙, SASLprep(RFC 4013 예), BSON 왕복, 무작위 바이트 300건(hypothesis)에서 정해진 예외로만 실패.
- 미검증: Atlas·FerretDB 실제 호출(계정 없음), 실제 SRV 조회, TLS 성공 경로(dbprobe._dial은 Redis TLS 테스트로 검증), 콘솔 폼의 브라우저 E2E.

## (9-9) 2026-12-17 서비스 로고 · 페이지 디자인 · Google 전용 로그인 페이지
- 로고: Simple Icons 16.41.0(CC0 데이터)에서 필요한 25개 경로만 src/lib/brands.ts로 옮겼다(새 의존성 없음). 상표는 각 소유자의 것이고, "연결된다"는 표시로만 쓴다.
  - Simple Icons에 없는 브랜드는 기억으로 다시 그리지 않고 중립 이니셜 타일로 둔다: AWS(S3), Oracle, OpenAI, Slack, Microsoft(SQL Server), Valkey, Aiven, YugabyteDB, Tigris, Storj, Firecrawl, Bright Data. 공식 로고를 쓰려면 각 브랜드 가이드에서 받은 파일과 사용 조건을 확인해야 한다.
  - 흰 바탕 대비가 3:1 미만인 색(Neon, Supabase, Cloudflare, Upstash, ClickHouse)은 짙은 타일 위에 둔다.
  - 적용: 사이트 서비스 타일(홈 마키, 연결 서비스), Connect 방식별 서비스 칩, 곧 열려요 목록(회색조), 콘솔의 연결 목록과 서비스 선택 목록.
- 페이지: 공통 Features를 같은 크기 카드 격자에서 "왼쪽 고정 제목 + 오른쪽 줄 목록"으로 바꿨다. Connect·Agent·Automation·Security에 함께 적용되고, 7개 방식의 외톨이 카드도 사라졌다.
- 로그인: /login 페이지(왼쪽 브랜드 패널, 오른쪽 "Google로 계속하기" 하나). 헤더의 로그인·무료로 시작하기, 로그인 없이 /app 진입은 모두 이 페이지로 온다. next는 /app 경로만 허용한다(열린 리디렉트 방지).
  - 서버 쪽 정책은 그대로다(ADR-0008, keycloak-sync): 운영은 Google만, 개발에서 Google 키가 없을 때만 Keycloak 비밀번호 폼이 보인다.
- 검증: tsc·vite build 통과, oxlint 경고 4건(기존). 브라우저 확인: /login 1440·390, Connect 전체 화면.
- 미검증: 실제 Google 로그인(GOOGLE_CLIENT_ID/SECRET 없음 → SKIPPED).

## (9-10) 2026-12-17 실제 계정·키 확인 목록 · 2b-7 SQL Server
- 계정·API 키가 있어야 확인할 수 있는 항목을 docs/operations/live-verification.md 한곳에 모았다(DB 11, 파일 저장소 9, API 9, 플랫폼 설정 3). 서비스 키는 콘솔(Vault)로, 플랫폼 키(Google OAuth 등)는 `.env`로 넣는다.
- SQL Server 계열(kind=sqlserver): SQL Server, Azure SQL Database.
  - 드라이버(pymssql, pytds, ODBC)는 소켓을 스스로 열어 egress 규칙을 지킬 수 없다. 그래서 TDS 7.4 PRELOGIN과 LOGIN7만 직접 만든다(udcp/mssqlprobe.py).
  - TLS는 TDS 방식대로 PRELOGIN 패킷 안에서 핸드셰이크한다(ssl.MemoryBIO). 검증은 다른 프로브와 같은 기본 컨텍스트(시스템 루트 또는 연결의 CA, 호스트 이름)다. dbprobe._dial에 tls=False를 추가해 소켓·데드라인만 공유한다.
  - verify-full에서 서버가 암호화를 못 하면(NOT_SUP/OFF) 비밀번호를 보내지 않고 TLS_FAILED다. disable은 허용 목록의 내부 주소만이고, 그때 서버가 암호화를 요구하면 VAL.INVALID_CONFIG다.
  - CONNECTED는 LOGINACK이 있고 ERROR가 없으며 DONE 상태에 오류 비트가 없을 때만이다. 오류 번호: 18456 등 → AUTH_FAILED, 4060·40532 → VAL.INVALID_CONFIG, 916·40615(Azure 방화벽) → PERMISSION_DENIED.
  - 알려진 한계(코드에 shortcut): Azure SQL의 Redirect 라우팅 응답은 따라가지 않는다(Azure 안의 클라이언트에만 해당). 지금은 NET.UNEXPECTED_RESPONSE다.
- 픽스처: mcr.microsoft.com/mssql/server:2022-latest(Microsoft 공식 이미지, Developer 에디션, fixtures 프로필). compose에 ACCEPT_EULA=Y를 넣었다. Developer 에디션은 개발·테스트 용도로만 쓸 수 있다. 비밀번호는 SQL Server 복잡도 규칙에 맞게 make env가 만든다.
- 보안 리뷰(ecc:security-reviewer): Critical/High 없음. 반영: DONE 토큰 길이 확인과 오류 비트 검사, 18486(계정 잠김) 매핑. 보류: _dial(tls=False) 호출자 강제(호출자는 mssqlprobe 하나뿐), 핸드셰이크 중 레코드 분할 시 데드라인까지 대기(이미 10초로 제한).
- 검증: make test **213 PASS**, 0 SKIPPED.
  - 실제 SQL Server 2022: CONNECTED, 틀린 비밀번호·없는 사용자 → AUTH_FAILED, 없는 DB → VAL.INVALID_CONFIG(4060), 자체 서명 인증서 → TLS_FAILED.
  - TDS 안 TLS 핸드셰이크 + 암호화된 LOGIN7: 인증서 신뢰만 테스트에서 풀고 CONNECTED·AUTH_FAILED 확인.
  - 가짜 서버: 무응답, TDS 아님, 암호화 강요, 암호화 불가(다운그레이드 거부), LOGINACK 없음, DONE 오류, 잘린 DONE, Azure 방화벽 40615. 단위: LOGIN7 배치, 긴 비밀번호 패킷 분할, 토큰 파서 무작위 300건.
- 콘솔 폼·사이트: SQL Server 종류(데이터베이스 선택, 비우면 master), Connect·연결 서비스 페이지에 SQL Server 방식 추가, '곧 열려요'에서 뺐다. 로고는 Simple Icons에 없어 이니셜 타일이다.
- 미검증: Azure SQL 실제 호출(계정 없음), 공인 인증서를 쓰는 SQL Server에 verify-full로 접속.
