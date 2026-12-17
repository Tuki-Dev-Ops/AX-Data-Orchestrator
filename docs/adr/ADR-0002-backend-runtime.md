# ADR-0002 백엔드 런타임 — 상태: **채택 (2026-12-16, 사용자 결정: B. Python FastAPI)**

## 맥락
지시서는 Backend를 "Next.js API"로, Frontend를 "React + Vite"로 지정했다. 요구 기능은 다음과 같다.
- 장기 실행 워커, 큐 소비, CDC 소비, SSE
- Parquet, ORC, Avro, Excel 처리, 데이터 프로파일링
- Airflow DAG 생성
- AI SDK

## 선택지
| | A. Next.js Route Handlers (지시서) | B. Python FastAPI + 워커 (권장) | C. NestJS(Fastify) + BullMQ |
|---|---|---|---|
| 장기 작업·워커 | ❌ 별도 프로세스가 필요하다. Next.js의 장점이 사라짐 | ✅ 같은 코드베이스로 worker 프로세스 운영 | ✅ |
| 데이터 포맷·처리 | ⚠️ JS 생태계가 빈약함 | ✅ pyarrow, polars, openpyxl | ⚠️ |
| Airflow·DAG | ❌ | ✅ 같은 언어 | ❌ |
| 프론트엔드 타입 공유 | ✅ 직접 | ⚠️ OpenAPI에서 TS 타입 자동 생성 | ✅ 직접 |
| React 런타임 | ❌ Vite와 Next 이중 | ✅ Vite 하나 | ✅ Vite 하나 |
| 기존 자산 | — | 프로토타입(Python)을 재사용할 수 있으나 보안 수정(S1–S7)이 필요 | — |

## 제안
**B**: Control Plane과 worker는 Python 3.12, FastAPI, SQLAlchemy 2, Alembic으로 만든다. Control Center는 React, Vite, TS, Tailwind로 만든다. `packages/types`는 OpenAPI에서 생성한다.

`packages/state-machine`의 전이 정의는 JSON으로 두고, 서버(Python)와 UI(TS)가 같은 파일을 읽는다.

## 결과
A를 선택하면 worker는 Node 별도 프로세스로 만들고, 데이터 처리 부분은 Python 사이드카가 필요하다(복잡도 증가).
