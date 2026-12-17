import type { CSSProperties } from 'react'
import { Icon, type IconName } from '../../lib/icons'
import { btn, Chip } from '../../lib/ui'

export function AgentSample() {
  return (
    <div aria-hidden="true" className="grid gap-3">
      <p className="ml-auto max-w-[80%] rounded-2xl rounded-br-md bg-primary px-4 py-3 text-[15px] font-medium text-white">지난달 결제를 고객별로 묶어 줘</p>
      <div className="max-w-[92%] rounded-2xl rounded-bl-md bg-white p-4 shadow-[0_1px_2px_rgb(0_23_51/0.05),0_6px_16px_rgb(0_23_51/0.06)]">
        <p className="flex items-center gap-2 text-[14px] font-semibold text-ink"><Icon name="spark" className="size-4 text-primary" />이렇게 정리할 수 있어요</p>
        <ul className="mt-3 grid gap-2 text-[14px]">
          {[['고객 이메일로 묶기', 'Stripe · PostgreSQL', true], ['고객 ID로 묶기', 'Stripe', false], ['국가별로 한 번 더 나누기', 'Stripe · MySQL', false]].map(([t, src, on]) => (
            <li key={t as string} className={`flex items-center gap-3 rounded-xl px-3 py-2.5 ring-1 ${on ? 'bg-primary-weak ring-primary/30' : 'ring-grey-200'}`}>
              <span className={`grid size-4 place-items-center rounded-full ring-2 ${on ? 'ring-primary' : 'ring-grey-300'}`}>{on && <span className="size-2 rounded-full bg-primary" />}</span>
              <span className="flex-1 font-medium text-ink">{t}</span><span className="text-[13px] text-sub">{src}</span>
            </li>
          ))}
        </ul>
        <span className={`${btn('primary', 'sm')} mt-4 w-full`}>표 만들기</span>
      </div>
    </div>
  )
}

export function AutomationSample() {
  const steps: [IconName, string, string][] = [
    ['clock', '매일 오전 9:00', '정한 시간에 시작'],
    ['plug', '새 결제 가져오기', 'Stripe · MySQL'],
    ['layers', '고객별로 묶고 환불 제외', '레시피 ‘월간 결제’'],
    ['table', '엑셀로 만들어 보내기', '팀 메일 3명'],
  ]
  return (
    <ol aria-hidden="true" className="relative grid gap-3 before:absolute before:bottom-7 before:left-[27px] before:top-7 before:w-0.5 before:bg-grey-200">
      {steps.map(([i, t, d], n) => (
        <li key={t} className="relative flex items-center gap-4 rounded-2xl bg-white p-3 shadow-[0_1px_2px_rgb(0_23_51/0.05),0_6px_16px_rgb(0_23_51/0.06)]">
          <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${n === 0 ? 'bg-primary text-white' : 'bg-primary-weak text-primary'}`}><Icon name={i} className="size-5" /></span>
          <span className="flex-1 leading-tight"><span className="block text-[15px] font-semibold text-ink">{t}</span><span className="text-[13px] text-sub">{d}</span></span>
          <Icon name="check" className="mr-1 size-4 text-ok" />
        </li>
      ))}
    </ol>
  )
}

// n8n-style flow picture of the product: sources -> assistant -> table -> outputs. Sample content, labelled.
export function FlowCanvas() {
  const src = [['API', '결제 API', 58, true], ['DB', 'PostgreSQL', 178, true], ['S3', 'S3 파일', 298, true]] as const // node centres 90/210/330
  const out = [['엑셀', 86], ['API', 186], ['레시피 URL', 286]] as const // centres 110/210/310
  // Every connector runs port to port: it starts and ends on a port ring at a node's edge.
  const edges = [
    ...src.map(([, , y]) => elbow(212, y + 32, 262, 312, 210, 14)),
    'M592 210 H632',
    ...out.map(([, y]) => elbow(812, 210, 842, 872, y + 24, 14)),
  ]
  const ports = [...src.map(([, , y]) => [212, y + 32]), [312, 210], [592, 210], [632, 210], [812, 210], ...out.map(([, y]) => [872, y + 24])]
  return (
    <figure data-reveal className="relative overflow-hidden rounded-[32px] bg-grey-50 ring-1 ring-grey-100">
      <figcaption className="absolute bottom-4 left-4 z-10 md:bottom-5 md:left-5"><Chip>예시</Chip></figcaption>
      <svg viewBox="0 0 1000 420" role="img" aria-label="API, 데이터베이스, 파일 저장소의 데이터가 AI 비서를 거쳐 표가 되고, 엑셀, API, 레시피 URL로 나가는 흐름" className="hidden w-full md:block">
        <defs>
          <pattern id="dots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r="1.2" fill="#d1d6db" /></pattern>
          <filter id="lift" x="-10%" y="-10%" width="120%" height="130%"><feDropShadow dx="0" dy="3" stdDeviation="6" floodColor="#001733" floodOpacity="0.07" /></filter>
        </defs>
        <rect width="1000" height="420" fill="url(#dots)" opacity="0.6" />
        {edges.map((d, i) => (
          <g key={i}>
            <path d={d} pathLength={1} className="rv-draw" style={{ '--i': i < 3 ? 2 : i === 3 ? 5 : 7 } as CSSProperties} fill="none" stroke="#c5ccd3" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            <circle r="3.5" fill="#2a6de6" className="flow-dot" style={{ offsetPath: `path("${d}")`, animationDelay: `${1.6 + i * 0.35}s` }} />
          </g>
        ))}
        {src.map(([l, n, y, live], i) => (
          <g key={n} filter="url(#lift)" className="rv" style={{ '--i': i } as CSSProperties}>
            <rect x="32" y={y} width="180" height="64" rx="16" fill="#fff" />
            <rect x="46" y={y + 14} width="36" height="36" rx="10" fill="#f2f4f6" />
            <text x="64" y={y + 37} textAnchor="middle" fontSize="12" fontWeight="700" fill="#4e5968">{l}</text>
            <text x="94" y={y + 29} fontSize="16" fontWeight="700" fill="#191f28">{n}</text>
            <text x="94" y={y + 48} fontSize="13" fontWeight="600" fill={live ? '#08764a' : '#646e7b'}>{live ? '연결됨' : '곧 열려요'}</text>
          </g>
        ))}
        <g filter="url(#lift)" className="rv" style={{ '--i': 3 } as CSSProperties}>
          <rect x="312" y="62" width="280" height="296" rx="20" fill="#fff" />
          <text x="334" y="96" fontSize="15" fontWeight="700" fill="#191f28">AI 비서</text>
          <text x="572" y="96" textAnchor="end" fontSize="13" fontWeight="600" fill="#646e7b">곧 열려요</text>
          <rect x="370" y="114" width="202" height="40" rx="14" fill="#2a6de6" />
          <text x="471" y="139" textAnchor="middle" fontSize="14" fill="#fff">지난달 결제를 고객별로</text>
          <text x="334" y="186" fontSize="13" fontWeight="600" fill="#646e7b">이렇게 정리할 수 있어요</text>
          {[['고객별 결제 합계', true, 202], ['주별 추이', true, 250], ['환불 건 따로 보기', false, 298]].map(([t, on, y]) => (
            <g key={String(t)}>
              <rect x="332" y={Number(y)} width="240" height="40" rx="12" fill={on ? '#ebf3fe' : '#f9fafb'} />
              <rect x="346" y={Number(y) + 12} width="16" height="16" rx="4" fill={on ? '#2a6de6' : '#fff'} stroke={on ? 'none' : '#d1d6db'} strokeWidth="2" />
              {on && <path d={`M350 ${Number(y) + 20.5}l3 3 5.5-6`} pathLength={1} className="rv-draw" style={{ '--i': Number(y) < 240 ? 5 : 6 } as CSSProperties} fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />}
              <text x="372" y={Number(y) + 25} fontSize="14" fontWeight="500" fill="#191f28">{String(t)}</text>
            </g>
          ))}
        </g>
        <g filter="url(#lift)" className="rv" style={{ '--i': 5 } as CSSProperties}>
          <rect x="632" y="104" width="180" height="212" rx="20" fill="#fff" />
          <text x="652" y="138" fontSize="15" fontWeight="700" fill="#191f28">결과 표</text>
          <text x="792" y="138" textAnchor="end" fontSize="13" fontWeight="600" fill="#646e7b">곧 열려요</text>
          {[['가나상사', '124만'], ['다라마켓', '86만'], ['마바랩', '41만'], ['사아스토어', '29만']].map(([a, b], i) => (
            <g key={a} className="rv" style={{ '--i': 6 + i * 0.6 } as CSSProperties}>
              <line x1="652" x2="792" y1={156 + i * 38} y2={156 + i * 38} stroke="#f2f4f6" strokeWidth="2" />
              <text x="652" y={181 + i * 38} fontSize="14" fontWeight="500" fill="#333d4b">{a}</text>
              <text x="792" y={181 + i * 38} textAnchor="end" fontSize="14" fill="#4e5968">{b}</text>
            </g>
          ))}
        </g>
        {out.map(([t, y], i) => (
          <g key={t} filter="url(#lift)" className="rv" style={{ '--i': 8 + i } as CSSProperties}>
            <rect x="872" y={y} width="104" height="48" rx="14" fill="#fff" />
            <text x="924" y={y + 30} textAnchor="middle" fontSize="14" fontWeight="700" fill="#191f28">{t}</text>
          </g>
        ))}
        {ports.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="5" fill="#fff" stroke="#b0b8c1" strokeWidth="2" />)}
        <text x="924" y="72" textAnchor="middle" fontSize="13" fontWeight="600" fill="#646e7b">곧 열려요</text>
      </svg>
      <MobileFlow src={src} />
    </figure>
  )
}

// Below md the 1000-unit canvas would shrink its text to ~5px, so the same flow is laid out vertically at real sizes.
function MobileFlow({ src }: { src: readonly (readonly [string, string, number, boolean])[] }) {
  const box = 'rounded-2xl bg-white p-4 shadow-[0_2px_8px_rgba(0,23,51,0.06)]'
  const soon = <span className="text-[13px] font-semibold text-sub">곧 열려요</span>
  const join = <div className="mx-auto h-6 w-0.5 bg-grey-400" />
  return (
    <div className="grid p-4 pb-16 md:hidden" aria-hidden="true">
      <div className="grid gap-2">
        {src.map(([l, n, , live]) => (
          <div key={n} className={`${box} flex items-center gap-3`}>
            <span className="grid size-9 place-items-center rounded-[10px] bg-grey-100 text-[12px] font-bold text-body">{l}</span>
            <b className="text-[15px]">{n}</b>
            <span className={`ml-auto text-[13px] font-semibold ${live ? 'text-ok' : 'text-sub'}`}>{live ? '연결됨' : '곧 열려요'}</span>
          </div>
        ))}
      </div>
      {join}
      <div className={box}>
        <p className="flex justify-between text-[15px] font-bold">AI 비서{soon}</p>
        <p className="mt-3 w-fit rounded-[14px] bg-primary px-3 py-2 text-[14px] text-white">지난달 결제를 고객별로</p>
        <p className="mt-3 text-[14px] text-body">고객별 결제 합계 · 주별 추이</p>
      </div>
      {join}
      <div className={box}>
        <p className="flex justify-between text-[15px] font-bold">결과 표{soon}</p>
        {[['가나상사', '124만'], ['다라마켓', '86만'], ['마바랩', '41만']].map(([a, b]) => (
          <p key={a} className="mt-2 flex justify-between border-t border-grey-100 pt-2 text-[14px] tabular-nums"><span>{a}</span><span className="text-body">{b}</span></p>
        ))}
      </div>
      {join}
      <div className="grid grid-cols-3 gap-2">
        {['엑셀', 'API', '레시피 URL'].map((t) => <span key={t} className={`${box} p-3 text-center text-[14px] font-bold`}>{t}</span>)}
      </div>
      <p className="mt-2 text-center">{soon}</p>
    </div>
  )
}

// Orthogonal connector: horizontal, a 90° turn at mx, vertical, another turn, horizontal; corners rounded by r.
function elbow(x1: number, y1: number, mx: number, x2: number, y2: number, r = 10) {
  if (y1 === y2) return `M${x1} ${y1} H${x2}`
  const d = y2 > y1 ? 1 : -1
  const k = Math.min(r, Math.abs(y2 - y1) / 2)
  return `M${x1} ${y1} H${mx - k} Q${mx} ${y1} ${mx} ${y1 + d * k} V${y2 - d * k} Q${mx} ${y2} ${mx + k} ${y2} H${x2}`
}
