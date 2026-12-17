# ADR-0007 멀티 테넌시 — 상태: **채택 (2026-12-16, 사용자 결정)**

## 결정
| 영역 | 격리 방식 | 이유 |
|---|---|---|
| 메타데이터(`platform`, `audit`) | 공유 스키마 + `tenant_id` + **RLS(FORCE)** | 애플리케이션이 생성한 SQL만 실행되는 영역이다 |
| 데이터 계층(stg/std/dom/mart) | **테넌트별 스키마**(`t_<slug>_mart` 등) + **테넌트별 DB 롤** | SQL Studio와 BI는 사용자가 쓴 SQL을 실행한다. RLS의 GUC(`app.tenant_id`)는 사용자가 `SET`으로 바꿀 수 있어 우회된다. 롤 권한은 사용자가 바꿀 수 없다 |
| 객체 저장소 | `tenants/{tenant_id}/…` prefix + 테넌트별 접근 정책 | |
| Valkey | 키 prefix `t:{tenant_id}:` | |
| Vault | AAD에 tenant 포함, 테넌트별 DEK | 다른 테넌트로 행을 복사하면 복호화 실패 |
| 쿼터 | 테넌트별 동시 job 수, 저장 용량, AI 예산, Open API rate | 한 테넌트가 자원을 독점하지 못하게 함 |

## 구현 규칙
- 요청의 테넌트는 OIDC 토큰의 `tenant_id` 클레임으로만 정한다. 요청 본문이나 헤더 값은 믿지 않는다.
- 트랜잭션마다 `set_config('app.tenant_id', …, true)`(SET LOCAL)로 테넌트를 설정한다. 정책은 `(select platform.current_tenant())`를 쓴다. 이 함수는 미설정이면 SQLSTATE `UT001`로 raise한다. 그래서 **조회 결과가 0건이 아니라 쿼리 실패**가 되고(fail-closed), API는 이를 `TENANT.CONTEXT_MISSING`으로 매핑한다(마이그레이션 0002).
- DB 롤(`infrastructure/postgres/init/roles.psql`, 2026-12-16)
  - `udcp_owner`: NOLOGIN, 모든 객체를 소유한다.
  - `udcp_migrator`: Alembic 전용이다. `SET ROLE udcp_owner`로 객체를 만든다.
  - `udcp_app`: 테이블별 DML만 갖는다. DDL, RLS 해제, 테넌트 생성은 불가하다. state_transitions와 outbox에는 INSERT만 할 수 있다.
  - `udcp_system`: BYPASSRLS다. 디스패처, relay, reaper, 테넌트 provisioning에 쓴다. API 프로세스에는 자격증명을 주지 않는다.
  - `udcp_reader`: mart 읽기 전용이다.

## 위험 (사용자 확인 필요)
~~**Airbyte ELv2 + 멀티 테넌트**~~ (해소: ADR-0009에서 Airbyte 제외): 테넌트가 **외부 고객**이고 Airbyte 커넥터를 통한 데이터 반입을 서비스로 제공한다면 ELv2의 "managed service 제공 금지" 조항에 걸릴 수 있다. 테넌트가 사내 조직이면 문제가 없다. 외부 고객에게 서비스하기 전에 법무 검토가 필요하다.
