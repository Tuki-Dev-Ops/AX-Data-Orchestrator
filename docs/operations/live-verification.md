# 실제 계정·키가 있어야 확인할 수 있는 항목 (2026-12-17)

연결 방식(프로토콜)은 모두 로컬 실제 서버로 테스트했다(make test 213 PASS). 아래 항목은 **서비스별 실제 호출**이 아직 안 된 것이다.
규칙 1에 따라 화면과 문서에서 이 항목들을 "연결 완료"로 표시하지 않는다. progress.md에 흩어져 있던 미검증 목록을 한곳에 모았다.

## 확인하는 방법
- **서비스 연결(아래 1–3)**: 콘솔 → 데이터 소스 → 연결 추가 → 키 입력 → 테스트. 키는 Vault에 암호화되어 저장되고 화면·로그·채팅에 남지 않는다. `.env`에 넣지 않는다.
- **플랫폼 설정(아래 4)**: `.env`에 직접 넣고 `make keycloak-sync` 등을 실행한다. 키 값은 채팅에 붙여 넣지 않는다.
- 결과가 CONNECTED가 아니면 결과 코드(AUTH_FAILED, PERMISSION_DENIED 등)를 알려 주면 원인을 같이 본다.

가격·무료 한도는 서비스가 수시로 바꾼다. "무료"는 가입 시점에 조건을 다시 확인한다.

## 1. 데이터베이스 (계정과 DB 하나가 필요)
| 서비스 | 필요한 것 | 비용 | 테스트가 하는 일 |
|---|---|---|---|
| Neon | 프로젝트 1개, 호스트·DB·사용자·비밀번호 | 무료 플랜 | PostgreSQL 로그인만 |
| Supabase (Postgres) | 프로젝트 1개, DB 비밀번호 | 무료 플랜 | PostgreSQL 로그인만 |
| Aiven for PostgreSQL / MySQL / Valkey | 서비스 1개, 포트(서비스마다 다름), CA 인증서 | 무료 플랜 | 로그인(+PING) |
| CockroachDB Cloud | Basic 클러스터, SQL 사용자 | 무료 한도 | PostgreSQL 로그인만 |
| YugabyteDB Aeon | Sandbox 클러스터, CA 인증서 | 무료 Sandbox | PostgreSQL 로그인만 |
| TiDB Cloud | Serverless 클러스터 | 무료 한도 | MySQL 로그인만 |
| MongoDB Atlas | M0 클러스터, DB 사용자, Network Access에 서버 IP 허용 | 무료(M0) | SCRAM 로그인 + ping, SRV 조회 |
| Upstash Redis | DB 1개, 비밀번호 | 무료 플랜 | AUTH + PING |
| ClickHouse Cloud | 서비스 1개, default 사용자 비밀번호 | 체험 기간 | SELECT 1 |
| FerretDB | 직접 운영하는 서버(공개 주소 + TLS) | 오픈소스 | SCRAM 로그인 + ping |
| Azure SQL Database | 서버 + 데이터베이스, SQL 인증 사용자, 방화벽 규칙에 서버 IP 허용 | 무료 등급 | TDS 로그인(TLS) |
| SQL Server(직접 운영) | 공개 주소, 신뢰할 수 있는 인증서(또는 CA PEM) | Developer/Express 무료 | TDS 로그인(TLS) |

## 2. 파일 저장소 (S3 호환: 액세스 키 ID + 시크릿 키 + 버킷 1개)
| 서비스 | 필요한 것 | 비용 |
|---|---|---|
| AWS S3 | IAM 사용자 액세스 키(버킷 읽기 권한), 버킷 | 무료 체험(카드 필요) |
| Cloudflare R2 | R2 API 토큰(S3 호환 키), 계정 ID 엔드포인트 | 무료 한도(결제 수단 등록 필요) |
| Backblaze B2 | Application Key, 버킷 | 무료 저장 한도 |
| Google Cloud Storage | HMAC 키(서비스 계정), 버킷 | 무료 한도(결제 계정 필요) |
| Supabase Storage | S3 액세스 키(Storage 설정), 버킷 | 무료 플랜 |
| Tigris | 액세스 키, 버킷 | 무료 한도 |
| Storj | S3 호환 자격증명, 버킷 | 체험 |
| Oracle Cloud Object Storage | Customer Secret Key, 네임스페이스 엔드포인트, 버킷 | Always Free |
| Wasabi | 액세스 키, 버킷 | 체험. 이 네트워크에서 DNS 실패 이력 있음 |

테스트는 서명한 요청으로 버킷 목록을 1건만 읽는다. 읽기 전용 키면 충분하다.

## 3. API (키 또는 토큰 1개)
| 서비스 | 필요한 것 | 비용 | 테스트 호출 |
|---|---|---|---|
| Anthropic | API 키 | 유료 크레딧 | GET /v1/models |
| OpenAI | API 키 | 유료 크레딧 | GET /v1/models |
| Google Gemini | AI Studio API 키 | 무료 등급 | GET /v1beta/models |
| GitHub | Fine-grained 토큰(권한 없이도 됨) | 무료 | GET /user |
| Notion | 내부 통합(Internal integration) 토큰 | 무료 | GET /v1/users/me |
| Slack | Bot 토큰(xoxb-) | 무료 워크스페이스 | auth.test |
| Stripe | 테스트 모드 제한 키(Balance 읽기) | 무료(테스트 모드) | GET /v1/balance |
| Firecrawl | API 키 | 무료 크레딧 | GET /v2/team/credit-usage |
| Bright Data | API 토큰 | 체험 | GET /zone/get_active_zones |

참고: 이 개발 네트워크는 DNS64 환경이라 일부 외부 API(예: GitHub)는 egress 가드가 막을 수 있다. 그 경우 결과는 NET.EGRESS_BLOCKED이며 키 문제가 아니다.

## 4. 플랫폼 설정 (`.env`, 운영 전 필수)
| 항목 | 필요한 것 | 어디서 | 확인 방법 |
|---|---|---|---|
| Google 로그인 | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Cloud Console → API 및 서비스 → 사용자 인증 정보 → OAuth 클라이언트 ID(웹 애플리케이션). 승인된 리디렉션 URI: `http://127.0.0.1:18080/realms/udcp/broker/google/endpoint` | `make keycloak-sync`가 SKIP 대신 OK를 출력하고, /login에서 Google로 로그인됨 |
| 운영 메일 발송 | SMTP 호스트·포트·계정 | 메일 발송 서비스 | 초대 메일 실제 수신 |
| 운영 키 보관(KMS) | 클라우드 KMS 또는 OpenBao | 운영 환경 결정 후 | KMS 어댑터 구현 후(로드맵 Stage 2 남은 항목) |

## 5. 계정 없이 남은 확인
- 콘솔 연결 폼의 브라우저 E2E(저장 → 테스트 → 결과 표시). 로컬에서 진행할 수 있다.
- MongoDB TLS 성공 경로. 공통 소켓 코드(dbprobe._dial)는 Redis TLS 테스트로 검증했다.
