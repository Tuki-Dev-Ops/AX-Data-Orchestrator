# Docker Compose 인프라 구성도 (P8) — 산출물 9

구성 파일: [infrastructure/docker/compose.yaml](../../infrastructure/docker/compose.yaml) · 실행: `make env && make up` (core) / `make up-obs` (core + 관측) · 검증: `make verify`

## 1. 프로필별 구성

```mermaid
flowchart LR
  subgraph core["profile: core ✅ 구축·검증 완료"]
    PG[(postgres:17<br/>wal_level=logical<br/>127.0.0.1:15432)]
    VK[(valkey:8<br/>requirepass, AOF<br/>:16379)]
    S3[(seaweedfs S3<br/>:18333)]
  end
  subgraph obs["profile: observability ✅ 구축·검증 완료"]
    OT[otel-collector<br/>:14317/14318] --> PR[prometheus :19090] & LK[loki :13100] & TP[tempo]
    PR & LK & TP --> GF[grafana :13000]
  end
  subgraph app["profile: app ⏳ ADR-0002 결정 후"]
    API[api-server] & WK[worker] & UI[control-center]
  end
  subgraph cdc["profile: cdc ⏳ Phase 6"]
    KF[apache/kafka KRaft] --- KC[kafka-connect + Debezium] --- AP[apicurio registry]
  end
  subgraph eng["profile: airflow / nifi ⏳ Phase 6+"]
    AF[Airflow 3 LocalExecutor] & NF[NiFi]
  end
  app --> core
  app -. OTLP .-> OT
  cdc --> PG
```

## 2. 구성 결정
| 항목 | 결정 | 이유 |
|---|---|---|
| 포트 | 모두 `127.0.0.1` 바인딩, 1xxxx 대역 | 호스트에서 5432, 6379, 3306을 이미 사용 중. 외부 노출 금지 |
| 비밀 | `scripts/bootstrap-env.sh`가 무작위로 생성해 `.env`(gitignore, 600)에 둔다 | 저장소에 평문을 두지 않는다. 운영은 KMS나 OpenBao를 쓴다 |
| Postgres 롤 | 관리자(`udcp_admin`)는 부트스트랩 전용이다. 앱은 `udcp_app`, 조회는 `udcp_reader`(mart SELECT 전용, 롤 수준 read-only, 30초 statement_timeout)를 쓴다 | 보안 리뷰 S2: DB 권한으로 강제한다 |
| 스키마 | platform, audit, stg, std, dom, mart | ERD 계층과 일치 |
| `wal_level=logical` | 켬 | UDCP 자체 DB를 CDC 소스로 시험하기 위한 준비 |
| 객체 저장소 | SeaweedFS(개발용) | MinIO 커뮤니티판 유지보수 종료(ADR-0004) |
| 로그 수집 | OTel Collector → Loki OTLP | Promtail 지원 종료. redaction processor를 거치도록 이중 방어 |
| 자원 상한 | postgres 2g, valkey 384m, s3 1g | 한 서비스가 호스트 자원을 독점하지 않게 함 |

## 3. 검증 결과 (2026-12-16, 실제 실행)
`make verify` 17/17 PASS:
- **Postgres**: app 접속, platform DDL, logical WAL, reader의 mart 조회 가능, reader의 mart 쓰기 **거부**, reader의 platform 조회 **거부**, reader의 read-only 해제 시도 **거부**, 잘못된 비밀번호 **거부**
- **Valkey**: 인증 PING, 무인증 **거부**
- **S3**: 버킷 생성, put/get/delete, 잘못된 secret **거부**
- **관측**: Grafana, Prometheus, Loki ready, OTLP 로그가 collector를 거쳐 **Loki에 실제 도착**(쿼리로 확인)

## 4. 남은 작업 (이 문서 범위)
- [ ] 이미지 digest 고정(현재 `:latest`, `:17`, `:8` 태그)
- [ ] 백업: pgBackRest 또는 WAL-G 컨테이너와 복구 리허설 스크립트(retry-recovery §6)
- [ ] cdc 프로필: `apache/kafka`(KRaft), Debezium Connect, Apicurio
- [ ] Airflow 3 프로필: LocalExecutor. 메타데이터 DB는 UDCP DB와 분리한다(별도 database)
- [ ] 자원 추정(전체 프로필): 약 10–14GB RAM. 이 호스트는 31GB이므로 수용 가능하다
