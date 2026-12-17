import createGlobe, { type Arc } from 'cobe'
import { useEffect, useRef, type CSSProperties } from 'react'

// Illustration: sources around the world feeding one data platform, drawn as a flat dotted world map (cobe, flatten: 1).
// Pins carry no figures; a connector that is not live yet would say 곧 열려요.
const HUB: [number, number] = [37.5665, 126.978]
const SOURCES = [
  { id: 'api', name: 'REST API', note: '결제 데이터', at: [19.4326, -99.1332] }, // routes avoid the poles and Seoul's antipode: those great circles tear on the flat map
  { id: 'db', name: 'PostgreSQL', note: '데이터베이스', at: [-33.8688, 151.2093] },
  { id: 'file', name: 'S3', note: '파일 저장소', at: [-12.0464, -77.0428] },
  { id: 'a', at: [37.7749, -122.4194] },
  { id: 'b', at: [1.3521, 103.8198] },
  { id: 'c', at: [51.5072, -0.1276] },
  { id: 'd', at: [19.076, 72.8777] },
  { id: 'e', at: [-26.2041, 28.0473] },
] as { id: string; name?: string; note?: string; at: [number, number] }[]

const BLUE: [number, number, number] = [0.165, 0.427, 0.902]
const TRACK: [number, number, number] = [0.78, 0.84, 0.96]
const PULSE = 0.3 // share of an arc a pulse covers
const PERIOD = 3200 // ms for one pulse to cross its route

export function WorldMap() {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const el = canvas.current!
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    let w = el.offsetWidth
    let visible = true
    let frame = 0
    const start = performance.now()

    // Head of each route's pulse, from 0 (leaving the source) to 1 + PULSE (fully landed).
    const heads = (t: number) => SOURCES.map((_, i) => (t / PERIOD + i * 0.31) % (1 + PULSE))
    const arcs = (t: number): Arc[] => {
      const h = heads(t)
      return SOURCES.flatMap((s, i) => [
        { from: s.at, to: HUB, color: TRACK },
        { from: s.at, to: HUB, id: s.id, progress: still ? 1 : [Math.max(0, h[i] - PULSE), Math.min(1, h[i])] },
      ])
    }
    // The hub swells briefly each time a pulse lands, then settles.
    const hubSize = (t: number) => {
      if (still) return 0.05
      const landed = Math.max(...heads(t).map((h) => (h >= 1 ? 1 - (h - 1) / PULSE : 0)))
      return 0.05 + 0.025 * landed
    }
    const markers = (t: number) => [
      { location: HUB, size: hubSize(t), id: 'hub' },
      ...SOURCES.map((s) => ({ location: s.at, size: s.name ? 0.03 : 0.02, id: `m-${s.id}` })),
    ]

    const map = createGlobe(el, {
      devicePixelRatio: Math.min(devicePixelRatio, 2),
      width: w, height: w / 2, phi: -2.2, theta: 0, flatten: 1, scale: 1.22, // centred near Greenwich; scaled so land fills the frame
      dark: 0, diffuse: 1, shading: 0, mapSamples: 36000, mapBrightness: 1.6,
      baseColor: [1, 1, 1], mapColor: [0.8, 0.83, 0.87], markerColor: BLUE, glowColor: [1, 1, 1],
      arcColor: BLUE, arcWidth: 0.9, arcHeight: 0.35, markerElevation: 0,
      markers: markers(0), arcs: arcs(0),
    })

    const tick = (now: number) => {
      const t = now - start
      map.update({ width: w, height: w / 2, arcs: arcs(t), markers: markers(t) })
      frame = visible && !still ? requestAnimationFrame(tick) : 0
    }
    frame = requestAnimationFrame(tick)

    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting
      if (visible && !frame && !still) frame = requestAnimationFrame(tick)
    })
    io.observe(el)
    const ro = new ResizeObserver(() => { w = el.offsetWidth; if (still) map.update({ width: w, height: w / 2 }) })
    ro.observe(el)

    return () => { cancelAnimationFrame(frame); io.disconnect(); ro.disconnect(); map.destroy() }
  }, [])

  return (
    // Mobile: a band under the copy, unpositioned so pins place against the viewport-wide figure.
    // md+: the map fills the hero as its backdrop, bottom-aligned, faded where the copy sits.
    <div className="-ml-[30%] w-[160%] md:map-backdrop md:absolute md:inset-x-0 md:bottom-0 md:mx-auto md:w-full md:max-w-[1680px]">
      <div className="relative aspect-[2/1] w-full">
        <canvas ref={canvas} role="img" aria-label="세계 여러 곳의 API, 데이터베이스, 파일 저장소에서 데이터가 하나의 플랫폼으로 모이는 모습을 그린 지도"
          className="size-full" />
      </div>
      <span className="globe-pin globe-pin--hub" style={{ positionAnchor: '--cobe-hub', '--v': 'var(--cobe-visible-hub, 0)' } as CSSProperties}>
        <span className="hub-dot" />내 데이터 플랫폼
      </span>
      {SOURCES.filter((s) => s.name).map((s) => (
        <span key={s.id} className="globe-pin" style={{ positionAnchor: `--cobe-m-${s.id}`, '--v': `var(--cobe-visible-m-${s.id}, 0)` } as CSSProperties}>
          <b className="font-bold text-ink">{s.name}</b><span className="text-sub">{s.note}</span>
        </span>
      ))}
    </div>
  )
}
