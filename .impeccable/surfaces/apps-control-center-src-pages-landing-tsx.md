---
version: 1
slug: "apps-control-center-src-pages-landing-tsx"
primary_target: "apps/control-center/src/pages/Landing.tsx"
related_targets: []
---

# Landing (apps/control-center/src/pages/Landing.tsx)

Scope: public marketing landing at `/`. Mode: Persuade.
Audience and job: team operators deciding whether to hand their SaaS API keys to UDCP. Action: 무료로 시작하기 (sign-up through Keycloak). Proof: the live security mechanisms (envelope encryption, RLS, audit chain, egress guard) and a labelled sample of the flow. Constraints: white theme, Toss restraint, Korean 해요체, no invented customers or metrics, unreleased steps marked 곧 열려요.

## Direction contract

THESIS: The page is a quiet control room for data that lives all over the world: one white world map where your services' data travels into your platform. It refuses the category default of a dark neon "data platform" hero and the split copy-left/screenshot-right template.

OWN-WORLD: White ground, grey-50 fields, ink #191f28 text, one blue #2A6DE6 that only ever means data in motion or the primary action. Pretendard Variable at tight tracking, 해요체 copy. A flat, unlit dotted world map, grey land dots on white, faded into the page by masks; blue great-circle arcs, pulses and markers; small white pills with a soft navy shadow anchored to markers. Rounded 24-32px fields, no gradient fills (gradients only as masks), no glass.

STORY: Within one viewport the visitor understands that UDCP gathers data from services wherever they run, into one workspace, safely. Scrolling, they see how (n8n-style flow: sources, AI 비서, 결과 표, outputs), what is live versus 곧 열려요, and the security mechanisms that are actually built. They start a workspace.

FIRST VIEWPORT: Sticky 64px header. Centred H1 (64px desktop, 38px mobile, two lines) and one supporting line, then primary CTA 무료로 시작하기 and a grey 동작 방식 보기. From md the hero fills the viewport below the header, and a flat dotted world map (centred near Greenwich, up to 1680px wide) sits behind the copy as a full-bleed backdrop, faded at the edges and dimmed behind the copy by the three-layer `map-backdrop` mask. Blue pulses run great-circle arcs from sources around the world into the 내 데이터 플랫폼 hub in Seoul, which swells and pings as each lands; three anchored pills name sources and what they hold, or 곧 열려요. Routes avoid the poles and Seoul's antipode, and the bottom fade hides the Antarctic sliver. Below md the map is a cropped band under the copy.

FORM: pinned direction, built on cobe 2 flattened to a map (`flatten: 1`); pins use CSS anchor positioning. Signature: arcs keep pulsing into the hub; the map is not interactive. Motion grammar: one authored moment, the map pulses; everything else is a one-shot scroll reveal (`data-reveal` blocks rise with a `--i` stagger, flow connectors draw in, step rules fill), the live-connector marquee (pauses on hover), the flow dots, or a state change. Reduced motion: map still with arcs drawn fully, no pulses or ping, reveals shown in place, marquee static.
seed: none (pinned) — "화이트 태마에 약간 Toss 홈페이지나 앱 그런 느낌으로… 폰트 색상 버튼 크기 간격등 전부다 Toss 느낌으로"; "메인비주얼에 … 3d 로 진짜 전 세계의 데이터를 관리 한다 의 느낌을 줄 수 있는 디자인으로"; "N8N 디자인 느낌과 서비스 설명 느낌으로"

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Unresolved
- Real customer proof does not exist yet; the page carries none.
