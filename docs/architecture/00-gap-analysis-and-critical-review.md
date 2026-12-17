# 00. 현황 분석(P0/P1) · 목표 대비 차이 · 지시서 비판적 검토

작성일: 2026-12-16 · 상태: **검토 요청(설계 미확정)**

## 1. 현재 상태 (P0 · P1)

| 항목 | 상태 | 근거 |
|---|---|---|
| 기존 UDCP 코드 | **없음** | `/home/a11966/Documents/CDP` 최초 확인 시 빈 디렉터리. 홈 디렉터리 전체에 `*udcp*` 없음 |
| 기존 하네스 (CLAUDE.md, AGENTS.md, .claude/) | **없음** (프로젝트 수준) | 전역 `~/.claude`에는 ecc·ponytail·graphify 등 플러그인 존재 → 백업·이전 대상 아님 |
| 기존 Agent A1–A17 | **정의 문서 없음** | 지시서(Integration Hub)가 A18/A19를 "추가"라고 했으나 A1–A17 원문 미제공 |
| Git 저장소 | 없음 | `git init` 필요 (사용자 승인 후) |
| 이번 세션 산출물 | `prototypes/integration-hub-fastapi/` | Integration Hub·Secrets Vault 프로토타입 코드(FastAPI). **미실행·미테스트**. 스택 결정 전 참조용으로 격리 |
| 개발 환경 | Docker 29.10 / Compose v5.8, Python 3.12, Node 26, uv, psql | `docker ps`로 실행 가능 확인 |

### 프로토타입에서 재사용 가능한 설계 자산 (언어 무관)
- 환경별 키링 + AES-256-GCM + AAD(integration·env·version) 바인딩 Vault 설계 → [security-architecture](../security/security-architecture.md)
- 인증 방식별 동적 폼 스키마(secret 필드 분리) → Integration Hub 계약
- Connector 결과 분류 7종(SUCCESS/AUTH_FAILED/…) 및 DNS→TCP→HTTP 단계 테스트
- 로그 비밀정보 제거 패턴, Provider Preset(공식 문서 기준 엔드포인트)

## 2. 목표 대비 차이 (요약)

목표 아키텍처의 **거의 전 영역이 미구현**이다. 유일하게 설계가 진척된 영역은 Integration Hub/Vault이며 그것도 프로토타입 단계다.

| 계층 | 목표 | 현재 | 차이 |
|---|---|---|---|
| Control Center | 8개 화면 | 없음 | 전부 |
| Control Plane | Gateway·인증·오케스트레이터·정책·카탈로그·감사 | Vault/RBAC 프로토타입 | 상태머신·오류모델·감사·정책 엔진 |
| Adapter | Airbyte/NiFi/Airflow/Debezium/DB/API/File/Storage | DB·REST·GraphQL·MCP·S3 Connector 프로토타입 | 엔진 Adapter 전부, 파일 포맷 |
| Processing | 수집~Reconciliation | 없음 | 전부 |
| Storage | RAW→MART + Lineage | 없음 | 전부 |
| Distribution | Open API·Export | 없음 | 전부 |
| Cross-cutting | 상태·재시도·복구·관측·백업 | 로그 마스킹만 | 전부 |

## 3. 지시서 비판적 검토 — 그대로 구현하면 문제가 되는 지점

심각도: 🔴 착수 전 결정 필요 · 🟠 설계 반영 필요 · 🟡 권고

### 🔴 C1. Backend "Next.js API" + Frontend "React + Vite"의 불일치
- Next.js는 프론트엔드 프레임워크다. Vite SPA와 함께 쓰면 **두 개의 React 런타임/빌드 체계**를 유지하게 된다.
- Next.js Route Handler는 요청-응답 수명에 맞춰져 있어 장시간 작업, 워커, 큐 소비자, CDC 이벤트 소비, 스트리밍에 맞지 않는다. 결국 별도 워커 프로세스가 필요하다.
- 데이터 처리 요구(Parquet/ORC/Avro, 프로파일링, Excel, Airflow DAG 생성)는 Python 생태계(pyarrow, polars, openpyxl, Airflow)가 압도적이다.
- **제안**: [ADR-0002](../adr/ADR-0002-backend-runtime.md). 결정이 필요하다.

### 🔴 C2. Airbyte는 Docker Compose로 배포할 수 없다
- Airbyte 1.0부터 Docker Compose 배포가 deprecated되었고, 현재는 지원하지 않는다. 공식 경로는 `abctl`(kind 기반 Kubernetes) 또는 Helm이다. ([Airbyte 문서](https://docs.airbyte.com/platform/deploying-airbyte/migrating-from-docker-compose), [v1.0 릴리스 노트](https://docs.airbyte.com/release_notes/self-managed/v-1.0))
- 라이선스는 **Elastic License 2.0**이다. 고객에게 커넥터를 제공해 데이터를 반입시키는 플랫폼은 제약을 받을 수 있다. ([Airbyte 라이선스](https://docs.airbyte.com/community/licenses/)) UDCP를 사내용이 아닌 외부 서비스로 제공한다면 법무 검토가 필요하다.
- **제안**: Airbyte는 **선택 Adapter(Phase 3+)**로 둔다. 핵심 DB/API 커넥터는 UDCP 내장 Connector로 제공한다. [ADR-0005](../adr/ADR-0005-external-engines-scope.md)

### 🔴 C3. MinIO 커뮤니티판은 사실상 유지보수가 종료됐다
- 2025년 10월 커뮤니티판 Docker 이미지와 바이너리 배포가 중단되었고(소스 배포만 유지), 2025년 12월 maintenance mode로 전환되었다. 신규 기능은 없으며 보안 패치도 사안별로만 검토한다. ([InfoQ](https://infoq.com/news/2025/12/minio-s3-api-alternatives/), [GitHub minio/minio](https://github.com/minio/minio))
- **제안**: 저장소는 **S3 API로만 추상화**한다. 로컬 개발은 Apache-2.0인 SeaweedFS S3 게이트웨이, 운영은 AWS S3 또는 Ceph RGW를 쓴다. [ADR-0004](../adr/ADR-0004-object-storage.md)

### 🟠 C4. Redis 라이선스
- Redis 8은 RSALv2, SSPLv1, AGPLv3 중 선택하는 라이선스다. Valkey는 BSD-3이며 프로토콜이 호환된다. ([redis.io 라이선스](https://redis.io/legal/licenses/)) → **Valkey 사용**을 권장한다.

### 🟠 C5. Bitnami 이미지 사용 금지
- 2025년 8월 28일부터 Bitnami 이미지는 legacy 저장소로 이동했고 업데이트되지 않는다. ([Docker 블로그](https://www.docker.com/blog/broadcoms-new-bitnami-restrictions-migrate-easily-with-docker/)) → Kafka는 공식 `apache/kafka`(KRaft 전용, Kafka 4.0에서 ZooKeeper 제거)를 쓴다. 다른 서비스도 공식 이미지만 쓰고 digest로 고정한다.

### 🔴 C6. 엔진 중복: Airbyte · NiFi · Airflow · 자체 scheduler
- 네 가지 모두 스케줄링과 데이터 이동 기능을 가진다. 같은 작업을 두 엔진이 맡을 수 있으면 상태의 단일 진실원(SoT)이 무너진다.
- **제안 역할 분리**:
  - Airflow: 배치와 의존성 DAG만 담당한다.
  - NiFi: SFTP/FTP/NAS 파일 라우팅만 담당한다.
  - Debezium: CDC만 담당한다.
  - UDCP scheduler: Airflow를 호출하는 얇은 계층으로 두고, 독자 스케줄러는 만들지 않는다.
  - 상태 SoT: 항상 UDCP DB다. 엔진 상태는 관측값일 뿐이다.

### 🔴 C7. 서비스 14개 + Adapter 9개를 마이크로서비스로 시작하면 운영 불가
- 소규모 팀에서 처음부터 23개 배포 단위를 운영하면 분산 트랜잭션, 계약 버전, 장애 전파 문제가 기능 개발보다 커진다.
- **제안**: **모듈러 모놀리스**로 시작한다. §14의 `services/*` 이름은 모듈 경계로 그대로 쓴다. 배포 단위는 `api-server`, `worker`, `control-center` 3개다. 모듈 간 호출은 계약(`packages/contracts`)만 거치게 해서 나중에 분리할 수 있게 한다. [ADR-0003](../adr/ADR-0003-modular-monolith.md)

### 🟠 C8. "Redis = 작업 큐"와 "재시작 후 상태 복원"의 충돌
- 큐가 유일한 상태 저장소면 Valkey 장애나 AOF 설정 누락 시 작업이 유실된다.
- **제안**: 작업 상태의 SoT는 **PostgreSQL `jobs` 테이블**로 한다. 디스패치는 Phase 1에서 `FOR UPDATE SKIP LOCKED`를 쓰고, 처리량이 필요해지면 Valkey Streams로 바꾼다. 이벤트 발행은 **Transactional Outbox**로 한다. [ADR-0006](../adr/ADR-0006-state-and-events.md)

### 🟠 C9. Docker Compose "전체 기동"의 자원 현실
- 전체 스택(Airflow 3, NiFi, Kafka와 Connect, 관측 스택, Airbyte kind)은 **16GB RAM, 8 vCPU 이상**이 필요하다.
- **제안**: Compose **profiles**로 나눈다(`core`, `observability`, `cdc`, `airflow`, `nifi`). 기본 실행은 core만 한다. [infrastructure.md](../operations/infrastructure.md)

### 🟠 C10. 지시서에 빠진 요구사항
| 누락 | 왜 필요한가 | 반영 위치 |
|---|---|---|
| 테넌시 모델(단일·멀티) | 데이터 격리, 권한, 과금, Airbyte ELv2 해석 | ADR-0007(결정 대기) |
| 개인정보 분류와 보존·파기 정책(개인정보보호법) | 민감정보 탐지·마스킹만으로는 컴플라이언스가 성립하지 않음 | security-architecture §7 |
| SLO, RPO/RTO 수치 | "실제 복구 가능"을 검증하려면 목표치가 필요함 | retry-recovery §6 |
| 용량 목표(일 수집량, 최대 테이블 크기) | PostgreSQL을 MART로 쓸 수 있는 한계 판단 | ADR-0008(결정 대기) |
| 시간대 정책 | 저장은 UTC, 표시는 KST. CDC와 배치 경계 오류를 방지함 | erd §공통 |
| Kafka 스키마 레지스트리 | CDC 스키마 변경 차단(§15-6)의 실제 수단 | infrastructure, cdc profile(Apicurio, Apache-2.0) |
| Lineage 표준 | 독자 포맷은 Airflow 등과 호환되지 않음 | OpenLineage 이벤트 모델 채택 |
| IdP·MFA 구현 수단 | MFA를 직접 구현하면 위험함 | Keycloak(OIDC) 연동, ADR-0009 |
| KEK 보관소 | "키를 DB에 저장하지 않음"의 운영 수단 | 개발은 env, 운영은 KMS 또는 OpenBao(MPL-2.0) |
| AI 프롬프트 인젝션 | 수집 데이터 안의 문자열이 AI 지시로 해석될 위험 | security-architecture §8 |
| LLM 외부 전송 데이터 통제 | 원본 PII가 외부 AI API로 반출될 위험 | 전송 전 마스킹·샘플링, 데이터 분류 연동 |
| AI 비용 예산 | 무제한 호출 방지 | ai_runs.cost, 예산 정책 |
| Open API 소비자 인증과 쿼터 | 공개 배포 시 무단 반출 방지(§15-14) | api_clients, 키·스코프·쿼터 |
| 파이프라인 환경 승격(dev→prod) | 운영에서 직접 편집 금지 | config-as-code + 승인 |
| Promtail 지원 종료 | Loki 로그 수집 경로 | OTel Collector에서 OTLP로 Loki에 직접 전송 |

### 🟡 C11. 기타
- §5 연결 상태에 `CONNECTING`이 있으나 연결 테스트는 짧은 작업이다. 연결 상태와 테스트 작업 상태를 분리한다(state-machines 참고).
- §7 "반복 실패 시 자동 격리"는 기준이 정의되지 않았다. 연속 실패 N회 또는 실패율 X%를 정책 테이블로 정의한다.
- §11 Data Editor로 운영 DB를 직접 편집하는 기능은 위험도가 가장 높다. 승인 기반 Change Request로만 허용한다.
- AGPL 구성요소(Grafana, Loki): 내부 운영 용도로는 문제없으나, 수정 후 외부에 서비스하면 공개 의무가 생긴다.

## 4. 결정이 필요한 항목 (설계 확정 조건)

1. **ADR-0002 백엔드 런타임**: Next.js(지시서) / Python FastAPI(권장) / NestJS
2. **ADR-0007 테넌시**: 단일 조직 / 멀티 테넌트
3. **Airbyte 채택 여부**: ELv2와 Kubernetes 필요
4. **용량 목표**: 일 수집량, 최대 데이터셋 크기 → MART 저장소 선택
5. **Git 저장소 초기화와 원격 저장소**
