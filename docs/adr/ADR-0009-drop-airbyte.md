# ADR-0009 Airbyte 제외 — 상태: 승인 (2026-12-16, 사용자 결정)

## 맥락
- Airbyte는 ELv2 라이선스다. ELv2는 제3자에게 관리형 서비스로 제공하는 것을 제한한다.
- UDCP는 외부 사용자가 가입해 각자 워크스페이스를 쓰는 서비스다(ADR-0008). 그래서 Airbyte를 고객 기능 경로에 둘 수 없다.
- 로컬 설치도 비용이 컸다. abctl이 이 네트워크에서 실패해 helm으로 직접 설치했고, kind 클러스터 하나가 별도로 돈다.

## 결정
- **Airbyte를 UDCP에서 뺀다.** 설치, Makefile 타깃, 설정 파일, 엔진 어댑터 목록, 테넌트 매핑에서 모두 제거한다.
- **롱테일 커넥터는 내장 Connector로 만든다**(07 문서의 Connector 계약).
  - 허용 라이선스 라이브러리를 보조로 쓸 수 있다. 후보는 dlt(Apache-2.0)이며, 채택 전에 라이선스와 보안을 검토한다.
- 이 ADR은 ADR-0005의 "갱신(Airbyte 채택)", ADR-0007의 Airbyte 매핑과 위험 항목, ADR-0008의 Airbyte 보류 항목을 대체한다.

## 결과
- `make airbyte-ui`와 `infrastructure/airbyte/`를 제거했다.
- 로컬 kind 클러스터(`airbyte-abctl-control-plane`)는 멈추기만 했다. 삭제는 사용자 승인 후 한다. 삭제 명령은 `kind delete cluster -n airbyte-abctl`이고, `~/.airbyte`와 `.local/airbyte-*`도 함께 지운다.
- CDC(Debezium)와 오케스트레이션(Airflow)은 Apache-2.0이므로 영향이 없다(ADR-0005).
