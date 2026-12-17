# 10. AI Provider 실제 지원 범위 조사 (멀티 AI 지시서 §16 · P0)

조사일: 2026-12-16 · 방법: 로컬 설치 상태 직접 확인 + 공식 문서 웹 조사
표기: ✅ 공식 지원 확인 · ⚠️ 제한·조건부 · ❌ 미지원 또는 확인 불가 · 🔍 이 PC에서 직접 확인함

## 1. 이 PC의 실제 설치·연동 상태 🔍

| 도구 | 설치 | 인증 상태 | 비고 |
|---|---|---|---|
| Claude Code | VS Code 확장으로 실행 중(`claude` CLI는 PATH에 없음) | 구독 로그인 추정(확인 안 함) | 이 세션 자체 |
| Codex CLI | ✅ `codex-cli 0.174.0` | **ChatGPT 로그인**(`codex login status`) | `exec --json --output-schema --worktree --sandbox`, `review`, `mcp`, `app-server` 제공 |
| Gemini CLI | ❌ 미설치 | — | |
| Antigravity (앱 / `agy` CLI) | ❌ 미설치 | — | |
| Grok, Perplexity | CLI 없음(API 전용) | — | |
| API 키 환경변수 (ANTHROPIC/OPENAI/GEMINI/XAI/PERPLEXITY) | 없음 | — | 서버 연동을 하려면 사용자가 발급해야 함 |

→ **현재 실제로 연결 가능한 것은 Codex(구독 인증, 로컬 대화형·개인 용도)뿐**이다. 나머지는 "미연동"으로 표시해야 한다.

## 2. Provider별 지원 범위

| Provider | ① API | ② 공식 CLI | ③ MCP | ④ 사용자 인증 필요 | ⑤ 별도 유료 사용량 | ⑥ 자동화 제한 |
|---|---|---|---|---|---|---|
| **Anthropic Claude** | ✅ Messages API, Claude Agent SDK | ✅ Claude Code (`claude -p` headless) | ✅ 클라이언트·서버 모두 | API 키(Console) 또는 구독 로그인 | API는 종량제 | ⚠️ **제품이나 서버에서 쓰려면 API 키 인증**이 공식 경로다. 구독 로그인을 제3자 제품에 제공하거나 대리하는 것은 금지되어 있다. SDK와 `claude -p`의 구독 한도 정책은 2026년에 여러 번 바뀌었다 ([Legal & compliance](https://code.claude.com/docs/en/legal-and-compliance), [Help center](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan)) |
| **OpenAI GPT** | ✅ Responses API (도구 호출, 구조화 출력) | — | ✅ Responses API의 remote MCP 도구 | API 키 | 종량제 | ChatGPT 웹 구독은 API 사용권이 **아니다** |
| **OpenAI Codex** | (모델은 API로 호출) | ✅ `codex exec` (JSON 이벤트, `--output-schema`, `--sandbox`, `--worktree`) 🔍 | ✅ 클라이언트(`codex mcp add`) 🔍 | 자동화는 **API 키(`CODEX_API_KEY`) 권장**. ChatGPT 로그인은 신뢰된 러너의 엔터프라이즈 용도 등에 한정 ([Non-interactive mode](https://developers.openai.com/codex/noninteractive)) | API 키는 종량제, ChatGPT 로그인은 플랜 한도 | ⚠️ 저장소 코드를 실행하는 작업 전체에 키를 환경변수로 노출하지 말 것(문서 경고) |
| **Google Gemini** | ✅ Gemini API (AI Studio 키) / Vertex AI | ✅ Gemini CLI (`-p`, `--output-format json/stream-json`) ([Headless](https://geminicli.com/docs/cli/headless/)) | ✅ 클라이언트(`settings.json mcpServers`) | API 키 또는 Google 로그인 | 종량제 | ⚠️ 무료와 Google One 사용자는 Gemini CLI가 Antigravity CLI로 대체될 예정(공지 기준) |
| **Google Antigravity** | ❌ 공개 작업 제출 API는 확인되지 않음 | ✅ `agy` CLI: `agy -p` headless, `text/json/stream-json` 출력 ([CLI 문서](https://antigravity.google/docs/cli/commands/agents/)) · ✅ `agy acp`(Agent Client Protocol) | ✅ 클라이언트(stdio + Streamable HTTP, `mcp_config.json`) ([MCP 문서](https://antigravity.google/docs/mcp/)) | Google 로그인 또는 Gemini API 키(`modelProvider=gemini` 설정 필요). ADC 지원 | API 키 사용분은 구독 쿼터와 별도 | ⚠️ **headless에서 API 키 인증이 실패한다는 커뮤니티 이슈가 다수**([#78](https://github.com/google-antigravity/antigravity-cli/issues/78), [#223](https://github.com/google-antigravity/antigravity-cli/issues/223)). AI Pro 구독은 headless OAuth를 지원하지 않는다. headless에는 승인 프롬프트가 없으므로 권한 설정이 필수다 → **고정 버전에서 실제 검증 전까지 "조건부"** |
| **xAI Grok** | ✅ `https://api.x.ai/v1/responses` (OpenAI Responses와 유사), 서버 측 도구(web_search, x_search, code_execution) ([xAI 문서](https://docs.x.ai/developers/rest-api-reference/inference/responses.md)) | ❌ 공식 CLI 확인 안 됨 | ⚠️ remote MCP 도구 지원 여부는 확인하지 못함 | API 키 | 종량제 | 모델 ID가 자주 바뀐다 → 하드코딩 금지, 모델 목록 API로 동기화 |
| **Perplexity** | ✅ Sonar API (Chat Completions 호환, 인용 포함), Search API, Agent API, Embeddings ([Quickstart](https://docs.perplexity.ai/docs/getting-started/quickstart)) | ❌ | ⚠️ 공식 MCP 서버 여부는 확인하지 못함 | API 키 | 토큰 + 요청당 검색 요금 | Perplexity Pro 웹 구독과 API 크레딧은 별개 |
| **Custom** | OpenAI 호환 또는 자체 규격 | — | MCP | 설정에 따름 | — | Adapter 계약을 준수해야 함 |

## 3. 결론: 연동 방식 결정

| 역할(지시서) | 연동 경로 | 상태 |
|---|---|---|
| A01 Claude Chief Orchestrator | **UDCP 서버 안에서 Anthropic API(API 키)로 Planner·Integrator 모델 호출**. 사용자의 Claude Code는 `mcp-udcp`를 통해 작업을 제출하고 조회하는 **클라이언트** | 키 발급 필요 |
| A02 Antigravity | **Execution Environment Adapter**: 워커 호스트에서 `agy -p --output-format stream-json`을 격리된 git worktree에서 실행한다. 또는 Antigravity가 `mcp-udcp`에 접속해 작업을 가져가는(pull) 방식 | 설치와 headless 인증 검증 필요 |
| A03 Gemini | Gemini API (Adapter) | 키 필요 |
| A04 GPT / Codex | GPT는 Responses API, Codex는 `codex exec --json --output-schema --sandbox workspace-write` (자동화는 API 키) | Codex는 설치됨, 자동화용 키 필요 |
| A05 Grok | xAI Responses API | 키 필요 |
| A06 Perplexity | Sonar API(인용 필수 필드) | 키 필요 |

**하지 않는 것**: 웹 구독 세션 쿠키나 브라우저 자동화로 ChatGPT, Claude, Perplexity 웹을 조작하지 않는다(약관 위반, 불안정). 구독 로그인을 UDCP 서버에서 다중 사용자 용도로 공유하지 않는다.
