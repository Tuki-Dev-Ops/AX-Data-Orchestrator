# ADR-0005 외부 엔진 범위 — 상태: 제안

| 엔진 | 역할 (중복 금지) | 도입 | 비고 |
|---|---|---|---|
| Airflow 3 | 배치 DAG, 의존성, 스케줄 | Phase 6 | Apache-2.0. LocalExecutor로 시작 |
| Debezium + Kafka(KRaft) | CDC 전용 | Phase 6 | Apache-2.0. 공식 `apache/kafka` 이미지 |
| NiFi | SFTP, FTP, NAS 파일 라우팅 전용 | 선택 | Apache-2.0. JVM 2–4GB |
| ~~Airbyte~~ | ~~롱테일 SaaS 커넥터~~ | **제외 (ADR-0009)** | **ELv2**. Docker Compose를 지원하지 않음(abctl/kind/Helm만 지원). 외부 서비스로 제공 시 법무 검토 필요 |

- **상태 SoT**: 엔진 상태는 관측값일 뿐이고, 기준은 UDCP DB다(01 문서, 07 문서의 대사 루프).
- **스케줄러**: UDCP 자체 스케줄러는 cron 트리거만 담당한다. 의존성이 있는 배치는 Airflow에 위임한다.

## 갱신 (2026-12-16, 사용자 결정) — ADR-0009로 대체됨: Airbyte 제외
- **Airbyte 채택.** `abctl local install --port 18000`(kind 클러스터, UDCP compose와 별도)으로 설치한다. 텔레메트리는 `DO_NOT_TRACK=1`로 끈다.
- 역할: DB와 API 동기화의 기본 엔진. 내장 Connector는 연결 테스트, 미리보기, 소량 수집, MCP처럼 Airbyte가 다루지 않는 영역에 쓴다.
- 멀티 테넌트 매핑과 라이선스 위험은 ADR-0007을 따른다.
