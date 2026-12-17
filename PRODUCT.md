# Product

<!-- impeccable:product-schema 1 -->

> Written without an interview round (the session ran on the user's standing brief). Facts marked *(inferred)* come from the repository and the user's chat requests, not from a confirmed answer. Confirm or correct them.

## Platform

web

## Users
- Operators in small and mid-size teams who already pay for SaaS services (Stripe, Notion, GitHub, Slack, AI providers) and want answers from that data without writing code. *(inferred from the user's product vision)*
- Workspace owners and admins who invite members, grant roles, and are accountable for the keys their team connects.

## Product Purpose
UDCP (Unified Data Control Platform) is a multi-tenant, public-signup data platform that is not tied to any particular service. Confirmed by the user (2026-12-16): it connects every kind of source through standard APIs and DB-to-DB links (all the communication methods a source supports), gathers them into one data platform, and processes the data into the shape the user asks for. A team connects its sources, asks in plain Korean, picks from processing options the AI proposes, and receives one result table. The table leaves as Excel, a team API, or a recipe URL that holds only the method, never keys or data. Success: a non-developer gets a correct table from several services in minutes and trusts where the keys went.

## Positioning
Keys and data are handled like infrastructure, not a chat toy: per-version envelope encryption with keys kept outside the database, row-level tenant isolation that fails closed, a tamper-evident audit chain, and an outbound guard that only calls public addresses. These are implemented and tested (docs/context/progress.md); a neighbouring "AI spreadsheet" product cannot truthfully claim the same.

## Operating Context
- Korean UI and Korean operator messages; errors redact technical detail and carry a trace code.
- Sign-in via Keycloak (Google in production; local email/password only in development).
- Roles: owner, admin, editor, viewer.

## Capabilities and Constraints
- Live today: workspaces, invites and roles, audit log, data connections with a real connection test (10 presets plus custom REST).
- Live: PostgreSQL, MySQL (login test only), S3-compatible storage (signed list of 1 key) — 2026-12-17. Planned connectors, not live (label 곧 열려요): GraphQL, webhooks, MCP (roadmap Stage 2b).
- Not live yet (must be labelled "곧 열려요" wherever shown): the AI assistant, processing-option selection, result tables, Excel/API/recipe-URL export.
- Never mark an unconnected feature as connected; mock or sample content is labelled as such.

## Brand Commitments
- Name: **Nexus** (product brand, 2026-12-17; the codebase, DB roles and realm id keep the internal name `udcp`). Logo: an N drawn as one route from a source node to a destination node, wordmark in Pretendard Bold outlined to paths. Source of truth: `apps/control-center/src/lib/icons.tsx`; files in `apps/control-center/public/brand/`.
- Visual direction pinned by the user: white theme, Toss-like restraint in font, colour, button size and spacing; n8n-style explanation of how data flows; a hero that conveys managing the world's data (3D globe or video); must not look AI-generated.
- Voice: Toss-style 해요체, short sentences, plain words.

## Evidence on Hand
- No customers, testimonials, benchmarks, pricing, or uptime figures exist. Do not invent them.
- Demonstration data (company names, amounts, counts) is authored sample data and must be labelled "예시".
- Security claims are limited to what the code and tests prove (AES-256-GCM envelope encryption, RLS FORCE, audit hash chain, SSRF guard).

## Product Principles
1. Show the real state. A connection is "연결됨" only after a real call passed.
2. Keys are write-only from the browser's point of view.
3. Plain Korean over jargon; technical detail lives behind a trace code.
4. One workspace never sees another's data, and failure is closed by default.

## Accessibility & Inclusion
WCAG 2.2 AA contrast for all text pairs; keyboard focus visible; motion respects `prefers-reduced-motion`.
