# ADR-0006 상태 SoT와 이벤트 — 상태: 제안

- **상태 SoT**: 작업과 상태는 PostgreSQL(`jobs`, `runs`, `streams`, `state_transitions`)이 기준이다. Valkey는 캐시, 락 보조, rate limit, live 진행률(TTL)에만 쓴다. 장애가 나도 손실을 허용하는 데이터만 둔다.
- **디스패치**: Phase 1은 `FOR UPDATE SKIP LOCKED`에 lease와 펜싱을 더하고, LISTEN/NOTIFY로 워커를 깨운다. 처리량이 초당 수백 job을 넘으면 Valkey Streams 디스패치로 전환한다(SoT는 그대로 유지).
- **이벤트**: Transactional Outbox → relay(aggregate 단위로 순서 유지) → SSE / Kafka(CloudEvents)로 보낸다. 전달은 at-least-once이며 소비자는 event_id로 멱등 처리한다.
