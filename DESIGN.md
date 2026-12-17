---
name: Nexus
description: A quiet white control room where data from anywhere arrives in one platform.
colors:
  primary: "#2a6de6"
  primary-press: "#1f5bcc"
  primary-weak: "#ebf3fe"
  primary-text: "#1d5fd6"
  white: "#ffffff"
  grey-50: "#f9fafb"
  grey-100: "#f2f4f6"
  grey-200: "#e5e8eb"
  grey-300: "#d1d6db"
  grey-400: "#b0b8c1"
  sub: "#646e7b"
  body: "#4e5968"
  grey-800: "#333d4b"
  ink: "#191f28"
  ok: "#08764a"
  ok-weak: "#e8f7ef"
  warn: "#b54f0a"
  warn-weak: "#fff4e6"
  err: "#c4202e"
  err-weak: "#ffeeee"
typography:
  display:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, BlinkMacSystemFont, Apple SD Gothic Neo, Noto Sans KR, system-ui, sans-serif"
    fontSize: "64px"
    fontWeight: 700
    lineHeight: 1.18
    letterSpacing: "-0.04em"
  headline:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "44px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  page-title:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    lineHeight: 1.375
    letterSpacing: "-0.025em"
  card-title:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "19px"
    fontWeight: 700
    letterSpacing: "-0.025em"
  body-lead:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.7
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.75
    letterSpacing: "-0.01em"
  label:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    letterSpacing: "-0.01em"
  caption:
    fontFamily: "Pretendard Variable, Pretendard, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    letterSpacing: "-0.01em"
rounded:
  sm: "8px"
  btn-sm: "10px"
  md: "12px"
  btn-md: "14px"
  lg: "16px"
  row: "18px"
  panel: "20px"
  card: "24px"
  dialog: "28px"
  canvas: "32px"
  pill: "999px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "24px"
  lg: "48px"
  section: "96px"
  section-wide: "128px"
components:
  button-primary-lg:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.white}"
    rounded: "{rounded.lg}"
    height: "56px"
    padding: "0 24px"
  button-primary-md:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.white}"
    rounded: "{rounded.btn-md}"
    height: "48px"
    padding: "0 20px"
  button-primary-sm:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.white}"
    rounded: "{rounded.btn-sm}"
    height: "36px"
    padding: "0 14px"
  button-primary-hover:
    backgroundColor: "{colors.primary-press}"
  button-weak:
    backgroundColor: "{colors.primary-weak}"
    textColor: "{colors.primary-text}"
  button-grey:
    backgroundColor: "{colors.grey-100}"
    textColor: "{colors.body}"
  button-grey-hover:
    backgroundColor: "{colors.grey-200}"
  button-danger:
    backgroundColor: "{colors.err-weak}"
    textColor: "{colors.err}"
  input:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    height: "56px"
    padding: "0 16px"
  card:
    backgroundColor: "{colors.white}"
    rounded: "{rounded.card}"
    padding: "24px"
  chip:
    backgroundColor: "{colors.grey-100}"
    textColor: "{colors.body}"
    typography: "{typography.caption}"
    rounded: "{rounded.sm}"
    height: "28px"
    padding: "0 10px"
  chip-blue:
    backgroundColor: "{colors.primary-weak}"
    textColor: "{colors.primary-text}"
  chip-ok:
    backgroundColor: "{colors.ok-weak}"
    textColor: "{colors.ok}"
  nav-item-active:
    backgroundColor: "{colors.grey-100}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "44px"
  dialog:
    backgroundColor: "{colors.white}"
    rounded: "{rounded.dialog}"
    padding: "28px"
---

# Design System: UDCP

## Overview

**Creative North Star: "The Quiet Control Room"**

UDCP is a white room with one blue signal. Data from APIs, databases and file stores all over the world travels into one platform, and the interface stays calm while it does: white ground, cool grey fields, near-black ink, and a single blue that only ever means data in motion or the next action. The restraint is Toss-like: large confident buttons, soft generous corners, Korean set tight in Pretendard, short 해요체 sentences.

The system has two modes on one palette. **Persuade** (the public landing) carries one authored moment, a flat dotted world map behind the hero with blue pulses running great-circle arcs into the 내 데이터 플랫폼 hub in Seoul, plus an n8n-style flow diagram of rounded nodes joined by right-angle connectors that explains the product. Everything below the hero arrives once, as you scroll: blocks rise into view and flow connectors draw in. **Operate** (the console) is the same world with the spectacle removed: a white sidebar on a grey-50 canvas, white 24px cards, chips that report real state.

Everything that is sample content is labelled 예시, and everything not yet built is labelled 곧 열려요. Those labels are part of the visual language: grey chips, dashed outlines, sub-grey text.

**Key Characteristics:**
- White and grey-50 grounds, ink text, one blue accent
- Pretendard Variable, bold headings with negative tracking
- Three button sizes (56 / 48 / 36px) with radius scaling to size
- Flat surfaces; soft navy-tinted shadows only on floating things
- One authored motion moment (the hero map's arc pulses); everything else is a one-shot scroll reveal, the service marquee, the flow dots, or a 150-240ms state change
- Reduced motion fully honoured

## Colors

A cool, near-neutral light palette with one saturated blue and three muted status hues.

### Primary
- **Signal Blue** (primary): the primary button, map arcs, pulses and markers, flow-diagram dots, active nav icon, focus outline, security-list icons. It means "act" or "data is moving" and nothing else.
- **Pressed Blue** (primary-press): hover and press state of the primary button.
- **Blue Wash** (primary-weak): weak-button fill, selected option rows, blue chip fill, text selection.
- **Blue Ink** (primary-text): text on Blue Wash, tuned for AA contrast.

### Neutral
- **Ink** (ink): headings and primary text.
- **Slate Body** (body): paragraph text, grey-button text, secondary values.
- **Graphite** (grey-800): table values in dense sample data.
- **Sub Grey** (sub): captions, hints, 곧 열려요 labels, metadata. AA on white and on grey-100.
- **Grey ramp** (grey-50 to grey-400): grey-50 is the section and console canvas; grey-100 the hairline border, chip and grey-button fill; grey-200 input borders and dividers; grey-300 dashed "coming soon" outlines and the dotted grid; grey-400 flow port rings, mobile flow joins and disabled nav text.

### Status
- **Connected Green** (ok / ok-weak), **Caution Amber** (warn / warn-weak), **Fault Red** (err / err-weak): always used as a text-on-wash pair in chips, error boxes and the danger button. 연결됨 in green only after a real call passed.

**The One Blue Rule.** Signal Blue appears only on the primary action and on data in motion (arcs, markers, flow dots). It is never decoration, never a background band, never a gradient.

**The Named Token Rule.** Components use the named tokens from `index.css`, never raw hex. Every text/background pair is checked against WCAG AA.

## Typography

**Display / Body Font:** Pretendard Variable (with Pretendard, Apple SD Gothic Neo, Noto Sans KR, system-ui)
**Mono:** ui-monospace, SFMono-Regular, Menlo

**Character:** One family carries everything. Weight and tracking do the work: bold headings pulled tight, regular body at slight negative tracking, `word-break: keep-all` so Korean words never split.

### Hierarchy
- **Display** (700, 64px desktop / 38px mobile, 1.18, -0.04em): the landing hero H1 only, two lines, centred.
- **Headline** (700, 44px desktop / 32px mobile, 1.25): landing section headings.
- **Page Title** (700, 26px): console page headings.
- **Title** (700, 22px): step headings, dialog titles. Security items run at 20px.
- **Card Title** (700, 19px): card headers and empty-state headlines.
- **Body Lead** (400, 17px, 1.7; 19px in the hero): supporting lines under headlines, max ~34rem.
- **Body** (400, 16px, 1.75): explanatory paragraphs, max ~36rem.
- **Label** (600, 15px): field labels, nav items, list-label column.
- **Caption** (600, 13px): chips, hints, metadata, trace codes.

**The Tight Heading Rule.** h1-h3 carry -0.025em tracking (the hero -0.04em); body carries -0.01em. Never positive tracking, never uppercase.

## Layout

The landing runs in a 1200px container with 24px gutters; sections breathe at 96px vertical padding (128px from md). Sections alternate white and grey-50 bands separated by grey-100 hairlines. The hero is centred; the rest is left-aligned, with the security section on a 5:7 split whose heading sticks at 112px from the top.

The header is a 64px sticky bar, white at 90% with backdrop blur and a grey-100 bottom border. The console is a 264px white sidebar beside a grey-50 canvas, content capped at 960px; below md the sidebar becomes a 56px header with a horizontally scrolling nav row.

From md the hero fills the viewport below the header and the world map sits behind the copy as a bottom-aligned backdrop capped at 1680px. Below md the map is a band under the copy, drawn at 160% width and cropped at both sides, and the 1000-unit flow diagram is replaced by a vertical stack of real-size boxes rather than shrinking its text.

## Elevation & Depth

Flat by default. Depth comes from tonal layering (white on grey-50) and grey-100/200 hairlines. Shadows exist only on things that float above a field, and they are soft and navy-tinted (`rgb(0 23 51)`), never black and never hard-offset.

### Shadow Vocabulary
- **Pin lift** (`0 1px 2px rgb(0 23 51 / 0.06), 0 6px 16px rgb(0 23 51 / 0.08)`): white pills anchored to map markers.
- **Node lift** (`0 3px 6px` drop-shadow at 7% navy; `0 2px 8px rgba(0,23,51,0.06)` on mobile): flow-diagram nodes.
- **Dialog** (`0 20px 60px rgba(0,23,51,0.18)`, backdrop `rgba(0,23,51,0.35)`): modal dialogs.

**The Flat Field Rule.** Cards, buttons, chips and inputs carry no shadow. If it sits in the page, it is flat; only the map pins, flow nodes and dialogs float.

## Shapes

Soft, generous corners that scale with the element: 8px chips, 10/14/16px buttons by size, 12px nav items, 16px inputs and flow nodes, 18px list rows, 20px flow panels, 24px cards, 28px dialogs, 32px for the flow canvas, full pills for map labels. Connectors in the flow diagram run orthogonally (horizontal, vertical, horizontal), turn their 90° elbows on a 14px radius with round caps and joins, and start and end on round port rings, so even the wiring stays soft.

**The Radius Follows Size Rule.** Larger elements get larger corners; never put a 24px radius on a 36px button or a 10px radius on a card.

## Components

### Buttons
Confident, chunky, Toss-sized.
- **Shape and sizes:** lg 56px tall, 16px radius, 17px text (hero and dialog actions); md 48px, 14px radius, 16px (page actions); sm 36px, 10px radius, 14px (header, inline row actions). All 600 weight.
- **Kinds:** primary (Signal Blue, white text), weak (Blue Wash, Blue Ink), grey (grey-100, Slate Body), danger (Fault Red wash). Hover darkens one step.
- **Press / Focus / Disabled:** 150ms background transition, press scales to 0.98, 2px blue focus outline offset 2px, disabled at 40% opacity.

### Chips
- **Style:** 28px tall, 8px radius, 13px semibold, status text on its matching wash (grey, blue, ok, warn, err). Used for state and for the 예시 / 곧 열려요 labels.
- **Service tags (landing):** live services are white with a grey-200 ring and drift past in a 42s linear marquee with 6% edge fades that pauses on hover; planned ones sit still with a dashed grey-300 border and Sub Grey text.

### Cards / Containers
- **Corner Style:** 24px.
- **Background:** white on the grey-50 console canvas, no border, no shadow.
- **Internal Padding:** 24px (28px from md); list cards use 8px with 18px-radius rows that tint grey-50 on hover.

### Inputs / Fields
- **Style:** 56px tall, 16px radius, grey-200 border, white fill, 17px text; selects 48px with 14px radius.
- **Focus:** border turns Signal Blue with a 4px blue ring at 15%.
- **Field:** 15px semibold label above, 13px Sub Grey hint below.

### Navigation
- **Landing header:** wordmark left, 15px links with 10px-radius grey-100 hover in the middle, grey sm 로그인 and primary sm CTA right.
- **Console sidebar:** 44px items, 12px radius, 20px stroke icons; active item on grey-100 with ink text and a blue icon; unbuilt items in grey-400 with a 곧 열려요 tag.

### Icons
Inline SVG on a 24 grid, 1.75 stroke, round caps and joins, currentColor. Decorative unless labelled.

### The World Map (signature)
A cobe map flattened to a 2:1 plane (`flatten: 1`) and left unlit (shading 0, dark 0, diffuse 1, white base and glow), so the world reads as grey land dots (mapColor 0.80/0.83/0.87, 36,000 samples) on white. It is centred near Greenwich (phi -2.2, theta 0) and scaled 1.22 so land fills the frame. From md it is the hero backdrop, and the `map-backdrop` utility intersects three masks: a vertical fade (in by 14%, out between 66% and 86%), a 10% fade at each side, and a radial ellipse that dims the map to 12% behind the copy. Great-circle arcs (height 0.35, markers flat on the surface) run from eight source points to the 내 데이터 플랫폼 hub in Seoul; each is a pale blue track plus a Signal Blue pulse covering 30% of the arc, crossing in 3.2s, offset per route. The hub marker swells as a pulse lands, and the dot in its pill pings every 1.8s. Three source pins name a source and either what it holds in words (결제 데이터) or 곧 열려요 for sources not live yet, never counts or amounts; the other five points carry no pin. Pins ride CSS anchor positioning on cobe's marker anchors, sitting 12px above and trying span-right or span-left when that collides; they fade and blur with marker visibility (240ms, `cubic-bezier(0.23, 1, 0.32, 1)`) and hide where anchor positioning is unsupported. Rendering pauses off-screen.

**The Route Rule.** Pick source points whose great circle to Seoul stays clear of the poles and of Seoul's antipode; those routes tear on the flat projection. The bottom mask fades early so the Antarctic sliver never shows.

### The Flow Canvas (signature)
An n8n-style diagram on a grey-50, 32px-radius canvas with a 20px dot grid: 16px-radius source nodes, 20px-radius AI 비서 and 결과 표 panels with 12-14px inner chips, and 14px output nodes, connected by 2px pale grey (`#c5ccd3`) orthogonal edges with 14px-rounded elbows. Every edge starts and ends on a white port ring (10px, 2px grey-400 stroke) at a node's edge, and source and output rows meet the panels at node centres. Blue 7px dots travel each edge (2.8s ease-in-out, staggered 0.35s). On reveal the nodes rise in sequence, the connectors draw in, and the selected ticks check. Each node states its real status in green 연결됨 or grey 곧 열려요; the canvas carries a 예시 chip.

### Scroll Reveal
Blocks marked `data-reveal` start hidden only after script adds `reveal-ready` to the root, so the page is fully visible without JS. When 15% of a block is in view it gains `data-in` and rises 18px out of a 6px blur over 700ms (`cubic-bezier(0.23, 1, 0.32, 1)`), staggered 90ms by `--i`. Inside a revealed block, `.rv` children rise 10px over 520ms (110ms stagger), `.rv-draw` paths draw in over 600ms, and each step's `.step-rule` fills its 2px ink top rule from the left over 900ms. Each block reveals once.

## Do's and Don'ts

### Do:
- **Do** use the three button sizes exactly (56 / 48 / 36px) with their paired radii.
- **Do** keep Signal Blue for the primary action and moving data only.
- **Do** keep map pin notes qualitative (what the data is, or 곧 열려요 for planned sources), never numeric.
- **Do** label sample content 예시 and unbuilt features 곧 열려요 with grey chips or dashed outlines.
- **Do** honour reduced motion: the map stops animating with arcs drawn fully and the hub at rest; the hub ping, flow dots and marquee stop (the marquee wraps as a static list); revealed blocks show in place; all transitions are removed.
- **Do** tint every shadow navy (`rgb(0 23 51)`) and keep it soft.
- **Do** set Korean with `word-break: keep-all` and negative tracking.

### Don't:
- **Don't** use gradient fills, glass panels, or a dark hero; gradients appear only as alpha masks (the hero map and marquee edge fades).
- **Don't** add shadows to cards, buttons, chips or inputs.
- **Don't** introduce a second accent hue; status colours are for status only.
- **Don't** add a second authored motion moment beside the hero map; other motion is a one-shot scroll reveal, the service marquee, the flow dots, or a 150-240ms state change.
- **Don't** draw flow connectors as free curves or diagonals; they run at right angles, only the elbows are rounded (14px), and each ends on a port ring.
- **Don't** mark anything 연결됨 or green unless a real call passed.
