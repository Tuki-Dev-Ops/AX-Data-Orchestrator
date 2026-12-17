# ADR-0011 내부 DB 선택과 외부 데이터 소스 범위 — 상태: **채택 (2026-12-17, 사용자 위임 결정)**

사용자 지시(2026-12-17): "내부 DB는 추천하는 DB로 진행하고, DB to DB 데이터 사용자들이 연결하는거는 어떤 DB든 전부다 연동 가능하게", "호환 서비스들 무료 서비스 위주로 일단 다 리서치 해서 연결까지 다 하자".

## 1. 내부 DB: PostgreSQL 17 유지 (추천)
| 후보 | 판단 |
|---|---|
| **PostgreSQL 17** | **채택.** 이미 메타데이터 RLS FORCE와 테넌트별 데이터 스키마(stg/std/dom/mart, ADR-0007)를 운영 중이다. JSONB로 반정형 원본을 그대로 받는다. 논리 복제(wal_level=logical)로 CDC 소스도 된다. 라이선스(PostgreSQL License)도 문제가 없다. |
| ClickHouse / DuckDB | 보류. 집계 쿼리가 PostgreSQL에서 느려지는 시점(테넌트 mart가 수억 행 이상)에 **mart 전용 분석 엔진**으로 추가를 검토한다. 그때 별도 ADR로 결정하고, ADR-0005의 "역할 중복 금지"를 따른다. |
| MySQL / MongoDB | 기각. RLS가 없거나 약해 ADR-0007의 격리 모델을 다시 만들어야 한다. |

## 2. 외부 소스: "어떤 DB든"을 프로토콜 계열로 푼다
대부분의 관리형·무료 DB는 기존 표준 프로토콜과 호환된다. 그래서 **프로토콜당 커넥터 1개 + 서비스별 프리셋(기본 포트, TLS, 주소 예시, 문서)**으로 넓게 덮는다.

| 계열 | 커넥터 | 프리셋(무료 플랜 우선) | 상태 |
|---|---|---|---|
| PostgreSQL wire | dbprobe(libpq) | PostgreSQL, Neon, Supabase, Aiven, CockroachDB, YugabyteDB | 2b-5 |
| MySQL wire | dbprobe(PyMySQL) | MySQL, TiDB Cloud, Aiven MySQL, MariaDB | 2b-5 |
| S3 API | s3probe(SigV4) | AWS S3, Cloudflare R2, Backblaze B2, Tigris, Wasabi, Google Cloud Storage(HMAC), Supabase Storage, Storj, MinIO | 2b-5 |
| Redis (RESP) | 신규 | Redis Cloud, Upstash, 자체 Redis/Valkey | 2b-6 |
| MongoDB wire | 신규 | MongoDB Atlas(M0) | 2b-6 |
| ClickHouse HTTP | 신규(egress HTTP) | ClickHouse Cloud | 2b-6 |
| SQL Server TDS | 신규 | Azure SQL, SQL Server | 2b-7 |
| Oracle Net | 신규 | Oracle Autonomous DB(Always Free) | 2b-7 |
| Elasticsearch/OpenSearch HTTP | 신규(egress HTTP) | Elastic Cloud, OpenSearch | 2b-7 |
| 클라우드 웨어하우스 | OAuth2/키 쌍 이후 | Snowflake, BigQuery, Redshift(PG wire) | OAuth2 다음 |

## 3. 공통 규칙
- 모든 연결은 egress 가드(IP 고정, 사설 주소와 평문은 allowlist만)를 통과한다.
- 연결 테스트는 로그인 또는 최소 1회 읽기로 끝낸다. 데이터는 바꾸지 않는다.
- **사설 CA 지원**: 자체 CA를 쓰는 관리형 DB(Aiven 등)를 위해 사용자가 CA 인증서(PEM, 공개 정보)를 넣을 수 있다. 인증서 검증을 끄는 선택지 대신 이 방식을 쓴다.
- **"연결 가능" 표시 기준(규칙 1)**
  - 프로토콜: 실제 서버(로컬 픽스처 또는 공개 엔드포인트)로 검증했으면 "연결 가능"이다.
  - 서비스 프리셋: 공개 엔드포인트가 정해진 서비스(B2, Wasabi, GCS, Tigris, Storj 등)는 일부러 틀린 키로 실제 호출해 AUTH_FAILED를 확인한다. 프로젝트마다 주소가 다른 서비스(Neon, Supabase 등)는 프로토콜 검증만 했다는 사실을 문서에 표시한다.
