# 11. Multi-AI Agent Orchestration 아키텍처 (멀티 AI 지시서 P1–P3)

상태: 초안 · 선행 문서: [10-ai-provider-capability-matrix](10-ai-provider-capability-matrix.md)

## 1. 지시서 비판적 검토와 수정안

| # | 지시서 내용 | 문제 | 수정안 |
|---|---|---|---|
| M1 | "Claude Chief Orchestrator"와 "UDCP Orchestration Engine"이 모두 총괄 | 총괄이 둘이면 작업 상태의 주인이 불명확하다. 또한 "Claude 총괄"과 "단일 AI 비종속"이 서로 모순된다 | **Engine(결정론적 코드)이 상태의 주인(SoT)**이다. "Chief"는 Engine이 호출하는 **역할(role)**로 둔다. 기본 모델은 Claude이고 설정으로 바꿀 수 있다. LLM은 계획을 *제안*하고, Engine이 검증·실행·기록한다 |
| M2 | 모든 중요 결정에 Primary → Reviewer → Research → Challenger | 호출 수가 4~6배로 늘어난다. 비슷한 데이터로 학습한 모델들은 **같은 방향으로 틀리는 경향(상관 오류)**이 있어 표면적 합의가 근거를 대신하지 못한다 | **위험 등급별 검증**(§5). 사실 판단은 *테스트 결과 > 공식 문서 > 재현 가능한 실행 > 모델 의견* 순으로 가중한다 |
| M3 | 작업 상태 17개를 하나의 목록으로 정의 | Task 상태(TASK_*)와 Agent 실행 상태(AGENT_*)가 한 열거형에 섞여 있다 | **Task 상태와 Assignment 상태를 분리**(§4) |
| M4 | services 13개 + adapters 8개 + mcp 10개 신설 | UDCP 본체 지적(C7)과 같은 문제가 반복된다 | `services/ai-orchestrator` **한 모듈 안의 하위 패키지**로 둔다. 배포 단위는 worker에 포함한다. 디렉터리 이름은 지시서를 따른다 |
| M5 | MCP 서버 10개를 각각 운영 | 대부분 공개된 공식/참조 MCP 서버(filesystem, git, browser 등)로 충분하다 | **자체 구현은 `mcp-udcp`, `mcp-memory` 두 개만** 한다. 나머지는 검증된 서버를 **게이트웨이(정책 프록시)** 뒤에 둔다 |
| M6 | Antigravity를 작업 실행 환경으로 통합 | 작업 제출용 공개 API가 없다. headless API 키 인증이 불안정하다는 이슈가 열려 있다 | `agy -p` subprocess Adapter + `mcp-udcp` pull 방식. **실제 검증 전까지 Provider 상태를 `UNVERIFIED`로 둔다** |
| M7 | `.claude/`, `.agents/`, `.codex/` 각각 agents·skills·rules | 세 벌을 따로 관리하면 반드시 내용이 어긋난다 | **단일 원본 `AGENTS.md` + `agents/*/AGENT.md`**. 도구별 디렉터리는 `scripts/sync-harness`로 생성한다(손으로 편집 금지) |
| M8 | Chief가 프로젝트 Memory 관리 | LLM이 Memory를 직접 쓰면 추론이 사실로 굳어진다 | Memory 쓰기는 Engine의 Memory Manager만 한다. 모든 항목에 `epistemic_status`(claim/verified/rejected)와 근거를 필수로 둔다 |
| M9 | 웹 구독(ChatGPT·Claude·Perplexity Pro) 활용 암시 | 웹 구독에는 API 사용권이 없다. 서버에서 구독 로그인을 다중 사용자용으로 쓰는 것은 약관상 금지되어 있다 | 서버는 **Provider API 키만** 쓴다. 개인 CLI(Codex·Claude Code)는 사용자 로컬 실행 Adapter로 한정하고 "개인 인증" 표시를 붙인다 |

## 2. 구조

```mermaid
flowchart TB
  U[사용자] -->|Control Center / Claude Code via mcp-udcp| API[api-server /api/v1/ai/tasks]
  API --> ENG
  subgraph ENG["AI Orchestration Engine (services/ai-orchestrator · 결정론적, 상태 SoT)"]
    TA[Task Analyzer] --> TP[Task Planner<br/>Chief 역할 LLM이 DAG 제안 → 스키마 검증]
    TP --> DM[Dependency Manager<br/>DAG 검증·위상정렬]
    DM --> RT[Agent Router<br/>역할·능력·비용·건강도로 Provider 선택]
    RT --> DIS[Task Dispatcher<br/>병렬/순차·bulkhead·timeout]
    DIS --> RC[Result Collector] --> EV[Result Evaluator<br/>스키마·테스트·인용 검증]
    EV --> CR[Conflict Resolver] --> CS[Consensus Engine<br/>근거 가중]
    CS --> AM[Approval Manager] --> FIN[Finalizer → Memory Manager]
    CM[Cost Manager<br/>사전 견적·예산] -.-> RT & DIS
    CTX[Context Manager<br/>관련 Memory 검색·비밀 제거·분량 제한] -.-> DIS
    MON[Execution Monitor] -.-> DIS
  end
  DIS --> PR[Provider Router] --> AD
  subgraph AD["adapters/* (ProviderAdapter 계약)"]
    ANT[anthropic] & GEM[google-gemini] & OAI[openai] & CDX[codex CLI] & XAI[xai-grok] & PPX[perplexity] & AGY[google-antigravity CLI] & CUS[custom]
  end
  AD -->|도구 호출| GW[MCP Gateway<br/>Provider·Agent·Task별 허용목록, 감사]
  GW --> M1[mcp-udcp] & M2[mcp-memory] & M3[filesystem*] & M4[git*] & M5[browser*] & M6[search*]
  ENG --> DB[(PostgreSQL ai_* 테이블)]
```
\* 표시는 외부 검증 서버를 게이트웨이 뒤에 둔 것이다.

### 2.1 실행 흐름 (지시서 예시 "아키텍처 분석·개선")
1. **Analyze**: Chief 역할이 요청을 분석해 산출물, 완료 조건, 위험 등급을 정한다.
2. **Plan**: Chief가 작업 DAG를 JSON으로 제안한다. Engine이 스키마, 순환 여부, 예산, 권한을 검증한다.
3. **Estimate**: Cost Manager가 노드별 예상 토큰과 비용을 계산한다. 예산을 넘으면 `APPROVAL_REQUIRED`로 보낸다.
4. **Dispatch**: 의존성이 없는 노드는 병렬로 실행한다.
   - Research(Perplexity)
   - Architecture(Gemini)
   - Codebase(Codex, 읽기 전용 sandbox)
   - Challenge(Grok)는 Architecture 결과를 입력으로 받으므로 순차로 실행한다.
5. **Evaluate**: 출력 스키마를 검증한다. Research는 인용이 필수다. 코드 산출물은 테스트를 실행해 검증한다.
6. **Conflict**: 주장이 상충하면 `ai_conflicts`를 만들고 검증 작업(추가 조사나 테스트)을 자동으로 배정한다. 최대 2회까지 한다.
7. **Consensus**: 근거 가중으로 판정한다. 근거가 부족하면 **확정하지 않고** `needs_user_confirmation`으로 둔다.
8. **Approve**: 사용자가 승인한다. 파일 변경, push, 배포, 운영 DB 변경은 각각 별도로 승인받는다.
9. **Finalize**: 결과를 저장하고 Memory에 반영한다. 검증된 사실과 주장(claim)을 구분해서 저장한다.

## 3. ProviderAdapter 계약 (packages/contracts)

```ts
interface ProviderAdapter {
  id: string;                                  // "anthropic", "openai", "codex-cli", "antigravity-cli"
  kind: "api" | "cli" | "mcp";
  capabilities(): Capability[];                // text, tool_use, web_search, code_exec, vision, long_context, citations, worktree
  listModels(): Promise<ModelInfo[]>;          // 하드코딩 금지, 동기화 후 ai_models에 캐시
  healthCheck(): Promise<HealthResult>;        // 실제 호출로 확인. 성공해야 CONNECTED
  estimate(req: AgentRequest): Promise<CostEstimate>;
  execute(req: AgentRequest, signal: AbortSignal): AsyncIterable<AgentEvent>; // started|delta|tool_call|artifact|usage|completed|failed
  cancel(executionId: string): Promise<void>;
  normalizeError(e: unknown): UdcpError;        // AI.AUTH_FAILED, AI.RATE_LIMITED, AI.CONTEXT_OVERFLOW, AI.CONTENT_FILTERED, AI.PROVIDER_UNAVAILABLE …
}
interface AgentRequest {
  projectId; taskId; parentTaskId; assignmentId; traceId;
  purpose; scope; inputs: ContextItem[];       // Context Manager가 선별·비밀 제거한 항목만
  decisions: string[]; relatedFiles: string[];
  constraints: { maxTokens; timeoutMs; sandbox: "read-only"|"workspace-write"; allowedTools: string[] };
  outputSchema: JSONSchema; acceptance: string[]; doneWhen: string;
}
```
새 AI를 추가하려면 `adapters/<new>`에 계약 구현을 넣고 `ai_providers`와 `ai_agents`에 등록만 하면 된다. Engine 코드는 바꾸지 않는다(A07).

## 4. 상태 (Task와 Assignment 분리)

**Task 상태**

| from | to |
|---|---|
| TASK_CREATED | TASK_ANALYZING · CANCELLED |
| TASK_ANALYZING | TASK_PLANNED · FAILED |
| TASK_PLANNED | APPROVAL_REQUIRED [예산·위험] · IN_PROGRESS · CANCELLED |
| IN_PROGRESS | RESULT_COLLECTING · FAILED [필수 노드 최종 실패] · CANCELLED · PAUSED |
| PAUSED | IN_PROGRESS · CANCELLED |
| RESULT_COLLECTING | CROSS_REVIEWING · FINALIZING [위험 등급 L0] |
| CROSS_REVIEWING | CONFLICT_DETECTED · FINALIZING |
| CONFLICT_DETECTED | CROSS_REVIEWING [재검증, 최대 2회] · APPROVAL_REQUIRED [근거 부족 → 사용자 판단] |
| RESULT_COLLECTING | FAILED [결과 스키마 검증 실패 + 재배정 한도 초과] |
| APPROVAL_REQUIRED | IN_PROGRESS · FINALIZING [guard: 실행 노드가 1개 이상 COMPLETED. 실행 없이 확정 불가] · CANCELLED · EXPIRED [72시간] |
| FINALIZING | COMPLETED · PARTIAL_SUCCESS · FAILED |

지시서의 `AGENT_ASSIGNED`, `AGENT_RUNNING` 등은 **Assignment 상태**로 옮겼다. `RETRYING`도 Assignment 수준 상태다.

**Assignment 상태**

| from | to |
|---|---|
| ASSIGNED | RUNNING · CANCELLED |
| RUNNING | WAITING [도구 승인 대기 또는 선행 작업] · COMPLETED · FAILED · CANCELLED |
| WAITING | RUNNING · CANCELLED |
| FAILED | RETRYING [retryable] · (종료) |
| RETRYING | RUNNING · FAILED |

부분 성공: Task의 필수 노드가 모두 COMPLETED이면 성공이다. 선택 노드가 실패하면 PARTIAL_SUCCESS로 끝난다.

## 5. 교차 검증 정책 (위험 등급)

| 등급 | 예 | 검증 |
|---|---|---|
| L0 | 요약, 초안 | Primary만 + 스키마 검증 |
| L1 | 기술 조사, 설계 제안 | Primary + 인용 검증(링크 실재 여부, 공식 도메인 여부) |
| L2 | 아키텍처 결정, 코드 변경 | Primary + 다른 Provider의 Reviewer 1명 + 테스트 실행 |
| L3 | 보안, 운영 데이터 변경, 비용이 큰 결정 | L2 + Challenger + 사용자 승인 필수 |

**근거 가중치**: `test_passed`(1.0) > `official_doc`(0.9, 버전·날짜 일치 시) > `reproducible_run`(0.8) > `reputable_secondary`(0.5) > `model_opinion`(0.2). 다수결은 쓰지 않는다.

`ai_conflicts`에 남기는 항목: 원 주장, 반대 주장, 근거 출처, 근거 신뢰도, 검증 결과, 최종 판단, 판단 사유, 추가 확인 필요 여부.

## 6. ERD (ai_* 테이블)

```mermaid
erDiagram
  ai_providers ||--o{ ai_models : offers
  ai_providers ||--o{ ai_provider_credentials : "secret_ref → secrets"
  ai_providers ||--o{ ai_provider_health : probed
  ai_agents }o--|| ai_models : default_model
  ai_agents ||--o{ ai_agent_tools : may_use
  ai_agents ||--o{ ai_agent_permissions : scoped
  ai_tasks ||--o{ ai_tasks : parent
  ai_tasks ||--o{ ai_task_dependencies : depends
  ai_tasks ||--o{ ai_task_assignments : assigned
  ai_task_assignments }o--|| ai_agents : to
  ai_task_assignments ||--o{ ai_task_executions : attempts
  ai_task_executions ||--o{ ai_agent_messages : transcript
  ai_task_executions ||--o{ ai_tool_calls : calls
  ai_task_executions ||--o{ ai_agent_results : produces
  ai_agent_results ||--o{ ai_reviews : reviewed
  ai_tasks ||--o{ ai_conflicts : has
  ai_conflicts ||--o| ai_consensus_records : resolved_by
  ai_tasks ||--o{ ai_approvals : gated
  ai_task_executions ||--o{ ai_usage_metrics : meters
  ai_usage_metrics ||--o| ai_cost_records : priced
  ai_task_executions ||--o{ ai_execution_logs : logs
  ai_memory ||--o{ ai_memory_versions : history
```

| 테이블 | 핵심 컬럼 (공통: id uuid PK, created_at, updated_at) | 인덱스 |
|---|---|---|
| ai_providers | key UNIQUE, name, kind(api/cli/mcp), endpoint, auth_method, state(연결 상태 + `UNVERIFIED`), enabled, timeout_ms, retry_policy jsonb, rate_limit jsonb, last_used_at | (state) |
| ai_models | provider_id FK, model_id, version, context_window, max_output, capabilities text[], price_in/out_per_mtok, price_per_request, valid_from/to | UNIQUE(provider_id, model_id, version) |
| ai_provider_credentials | provider_id FK, environment, secret_id FK→secrets, scope(server/personal), owner_user_id | UNIQUE(provider_id, environment, scope, owner_user_id) |
| ai_agents | key(chief-orchestrator…), role, instructions_ref(파일 경로+해시), default_model_id, fallback_model_ids, risk_ceiling, enabled | |
| ai_agent_tools / ai_agent_permissions | agent_id, mcp_server, tool_name, mode(allow/ask/deny), path_scope, max_calls | (agent_id) |
| ai_tasks | project_id, parent_task_id, title, request, risk_level, state, budget_limit, est_cost, actual_cost, trace_id, created_by | (state), (parent_task_id) |
| ai_task_dependencies | task_id, depends_on_task_id, kind(hard/soft) | PK(task_id, depends_on) |
| ai_task_assignments | task_id, agent_id, role(primary/reviewer/research/challenger), state, attempt | (task_id, state) |
| ai_task_executions | assignment_id, provider_id, model_id, started_at, finished_at, status, error_id, idempotency_key | (assignment_id) |
| ai_agent_messages | execution_id, seq, direction(in/out), content_ref(S3, 마스킹), tokens | (execution_id, seq) |
| ai_agent_results | execution_id, output jsonb, artifacts uri[], schema_valid, test_status, citations jsonb | |
| ai_reviews | result_id, reviewer_assignment_id, verdict(approve/request_changes/reject), findings jsonb | |
| ai_conflicts | task_id, claim, counter_claim, evidence jsonb(출처·신뢰도), verification, decision, rationale, needs_followup | (task_id) |
| ai_consensus_records | conflict_id, method(evidence_weighted/user), score jsonb, decided_by | |
| ai_approvals | task_id, kind(budget/file_change/push/deploy/prod_db/finalize), requested_by, approver_id, decision, at | (task_id, kind) |
| ai_memory / ai_memory_versions | type(project/architecture/requirement/decision/codebase/task/agent/research/error/review/approval), subject, content, epistemic_status(claim/verified/rejected), confidence, sources jsonb, author_agent_id, valid_until, acl, version | (type, subject), GIN(content tsvector) |
| ai_tool_calls | execution_id, mcp_server, tool, args_redacted jsonb, decision(allowed/asked/denied), result_ref, at | (execution_id) |
| ai_usage_metrics | execution_id, tokens_in, tokens_out, cached_tokens, requests, at | (at) |
| ai_cost_records | usage_id, estimated_cost, actual_cost, currency, is_retry, is_failed | (at) |
| ai_execution_logs | execution_id, level, message(마스킹), at | (execution_id, at) |
| ai_provider_health | provider_id, state, latency_ms, error_code, checked_at | (provider_id, checked_at desc) |

## 7. 권한 체계

- **3중 허용 목록**: Agent 역할 × Provider × Task 위험 등급. 셋의 교집합만 허용한다.
- MCP Gateway에서 도구별로 `allow/ask/deny`를 적용한다.
  - filesystem은 git worktree 경로로 제한한다.
  - git은 push를 금지한다.
  - database는 읽기 전용 롤만 허용하고, 쓰기는 Change Request(승인)로만 한다.
  - terminal 명령은 허용 목록에 있는 것만 실행하고, 위험 패턴(`rm -rf`, `curl | sh`, `git push`, `DROP`, `TRUNCATE`)은 차단한다.
- **에이전트 간 메시지는 데이터일 뿐 명령이 아니다**. 다른 Agent의 출력은 `<agent_output source=… trust=untrusted>` 봉투로 감싸서 전달한다. 시스템 지시는 Engine만 만든다. 출력 안의 "다음을 실행하라" 같은 문장은 도구 호출로 바뀌지 않는다.
- Context Manager가 전달 전에 비밀값 스캐너(Vault 키 패턴, 알려진 토큰 형식)를 돌리고 PII를 마스킹한다. 전달 분량은 관련 Memory top-k와 토큰 예산 이내로 제한한다.

## 8. 비용 정책

- **사전 견적**: 노드마다 (입력 추정 토큰 × 단가) + (max_output × 단가) + 요청당 요금(검색형)을 계산한다. Task 합계가 예산의 80%를 넘으면 승인이 필요하고, 100%를 넘으면 실행을 차단한다.
- **모델 계층 라우팅**:
  - 분류·요약·포맷 변환: 경량 모델
  - 계획·통합·L2 이상 검증: 고성능 모델
  - 라우터 규칙은 `ai_agents.default_model_id`와 등급별 오버라이드로 정한다.
- **실측**: Provider 응답의 usage 필드를 기준으로 기록한다. 실패 호출과 재시도 비용도 따로 집계한다(`is_failed`, `is_retry`).
- **집계 축**: Provider, 모델, 일, 프로젝트, Task별로 집계한다. 예산 초과 알림을 보낸다.
- **단가 관리**: 단가는 `ai_models`에 유효기간과 함께 저장한다. 코드에 상수로 넣지 않는다. 단가표 갱신은 Research Agent가 제안하고 사람이 승인한다.

## 8b. 1차 리뷰 반영 (아키텍처 리뷰 #9·18)
- **CLI 에이전트는 MCP Gateway를 거치지 않는다.** `codex exec`와 `agy -p`에 내장된 shell과 파일 도구는 §7의 허용 목록 밖에서 동작한다. 또한 git worktree는 샌드박스가 아니다. 그래서 CLI Adapter 실행 단위마다 **일회용 컨테이너**를 쓴다.
  - 마운트: 대상 worktree만 마운트한다.
  - 네트워크: Provider API 도메인만 egress allowlist로 열어 둔다.
  - 비밀값: 컨테이너에는 그 실행에 필요한 Provider 키 하나만 넣는다. UDCP DB나 Vault 비밀은 넣지 않는다.
  - CLI 자체 sandbox: `read-only`를 기본값으로 하고, `workspace-write`는 L2 이상에서 승인받은 경우에만 쓴다.
- **데이터 분류 기반 fallback guard**: Provider마다 허용하는 최대 데이터 분류 등급(`ai_providers.max_data_classification`)을 둔다. RATE_LIMITED 등으로 다른 Provider로 대체할 때도 이 등급을 넘는 데이터는 보내지 않는다. 대체 Provider가 없으면 실패로 처리한다.
- **비용 hard cutoff**: CLI 에이전트는 사전 견적을 신뢰할 수 없다. 실행 중에 들어오는 usage 이벤트를 합산해서 Task 예산을 넘으면 즉시 cancel한다.

## 9. Antigravity 통합 설계 (검증 전 상태: UNVERIFIED)
- **방식 A (push)**: worker가 `git worktree add`로 격리 디렉터리를 만든다. 그 안에서 `agy -p "<task>" --output-format stream-json`을 실행하고, NDJSON 이벤트를 AgentEvent로 변환한다. 산출물은 worktree diff다. 병합은 승인 후에만 한다.
- **방식 B (pull)**: Antigravity(사람이 쓰는 IDE나 CLI)가 `mcp-udcp`의 `udcp.tasks.claim`과 `udcp.tasks.submit_result` 도구로 작업을 가져가고 결과를 제출한다. headless 인증 문제를 우회하고 사람 감독을 유지한다.
- **장애 격리**: Antigravity Adapter의 circuit breaker가 OPEN이면 Router가 해당 능력(browser_verify, worktree_code)을 다른 Provider(Codex `--worktree`, Playwright MCP)로 대체한다.
- **검증 항목**:
  - `agy` 설치
  - headless 인증 방식(API 키와 ADC)
  - stream-json 스키마
  - MCP 접속
  - 취소 신호 처리
