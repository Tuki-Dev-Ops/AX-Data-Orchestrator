import { Icon, Wordmark, type IconName } from '../lib/icons'
import { btn, Chip } from '../lib/ui'
import { useEffect, type CSSProperties } from 'react'
import { WorldMap } from './WorldMap'

type Props = { signedIn: boolean; onStart: () => void; onLogin: () => void }

const SERVICES = ['REST API 직접 입력', 'PostgreSQL', 'MySQL', 'MariaDB', 'Neon', 'Supabase', 'TiDB Cloud', 'CockroachDB', 'YugabyteDB', 'Aiven', 'AWS S3', 'Cloudflare R2', 'Backblaze B2', 'Google Cloud Storage', 'Tigris', 'Storj', 'Oracle Object Storage', 'MinIO', 'Anthropic', 'OpenAI', 'Google Gemini', 'GitHub', 'Notion', 'Slack', 'Stripe', 'Firecrawl', 'Bright Data']
const SOON = ['GraphQL', '웹훅', 'MCP']

export function Landing({ signedIn, onStart, onLogin }: Props) {
  const cta = signedIn ? '콘솔로 가기' : '무료로 시작하기'
  // Scroll reveal: mark blocks as they enter; until JS runs, everything is simply visible.
  useEffect(() => {
    const root = document.documentElement
    root.classList.add('reveal-ready')
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.setAttribute('data-in', ''); io.unobserve(e.target) }
    }), { threshold: 0.15, rootMargin: '0px 0px -8% 0px' })
    document.querySelectorAll('[data-reveal]').forEach((el) => io.observe(el))
    return () => { io.disconnect(); root.classList.remove('reveal-ready') }
  }, [])
  return (
    <div className="min-h-screen bg-white">
      <header className="sticky top-0 z-20 border-b border-grey-100 bg-white/90 backdrop-blur-md">
        <nav aria-label="주요 메뉴" className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-6">
          <a href="/" aria-label="UDCP 홈"><Wordmark /></a>
          <div className="hidden items-center gap-1 md:flex">
            {[['#how', '동작 방식'], ['#services', '연결 서비스'], ['#security', '보안']].map(([h, t]) => (
              <a key={h} href={h} className="rounded-[10px] px-3.5 py-2 text-[15px] font-medium text-body transition-colors hover:bg-grey-100 hover:text-ink">{t}</a>
            ))}
          </div>
          <div className="flex items-center gap-2">
            {!signedIn && <button className={btn('grey', 'sm')} onClick={onLogin}>로그인</button>}
            <button className={btn('primary', 'sm')} onClick={onStart}>{cta}</button>
          </div>
        </nav>
      </header>

      <main>
        <section className="relative overflow-hidden text-center md:min-h-[calc(100svh-64px)]">
          <div className="relative z-10 mx-auto max-w-[1200px] px-6 pt-14 md:pt-24">
            <h1 data-reveal className="mx-auto max-w-3xl text-[38px] font-bold leading-[1.18] tracking-[-0.04em] text-balance md:text-[64px]">
              어디에 있든 모든 데이터,<br />하나의 플랫폼으로
            </h1>
            <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mx-auto mt-6 max-w-[34rem] text-[17px] leading-[1.7] text-body md:text-[19px]">
              API, 데이터베이스, 파일 저장소. 연결 방식에 상관없이 데이터를 한 플랫폼에 모으고,
              원하는 모양으로 가공해서 드려요.
            </p>
            <div data-reveal style={{ '--i': 2 } as CSSProperties} className="mt-9 flex flex-wrap justify-center gap-3">
              <button id="hero-cta" className={btn('primary', 'lg')} onClick={onStart}>{cta}</button>
              <a href="#how" className={btn('grey', 'lg')}>동작 방식 보기</a>
            </div>
          </div>
          <figure id="hero-globe" className="relative z-0 mt-8 px-4 md:absolute md:inset-0 md:m-0 md:p-0">
            <WorldMap />
          </figure>
        </section>

        <section id="services" className="overflow-hidden border-y border-grey-100 bg-grey-50 py-12">
          <div className="mx-auto grid max-w-[1200px] gap-5 px-6">
            {([['지금 연결할 수 있어요', SERVICES, true], ['곧 열려요', SOON, false]] as [string, string[], boolean][]).map(([label, items, live]) => (
              <div key={label} className="flex flex-col items-center gap-3 md:flex-row md:items-baseline md:gap-6">
                <p className="w-40 shrink-0 text-[15px] font-semibold text-sub md:text-left">{label}</p>
                {live ? (
                  <div className="marquee w-full min-w-0">
                    <div className="marquee-track">
                      {[0, 1].map((copy) => (
                        <ul key={copy} aria-hidden={copy === 1 || undefined} className="flex gap-2">
                          {items.map((s) => <li key={s} className="rounded-lg bg-white px-3 py-1.5 text-[14px] font-semibold text-body ring-1 ring-grey-200">{s}</li>)}
                        </ul>
                      ))}
                    </div>
                  </div>
                ) : (
                  <ul className="flex flex-wrap justify-center gap-2 md:justify-start">
                    {items.map((s) => <li key={s} className="rounded-lg border border-dashed border-grey-300 px-3 py-1.5 text-[14px] font-semibold text-sub">{s}</li>)}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </section>

        <section id="how" className="mx-auto max-w-[1200px] px-6 py-24 md:py-32">
          <h2 data-reveal className="max-w-2xl text-[32px] font-bold leading-[1.25] md:text-[44px]">연결하고, 말하고,<br />표로 받아요</h2>
          <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-5 max-w-xl text-[17px] leading-[1.7] text-body">API든 데이터베이스든 따로 열어 보던 데이터를 한 흐름으로 이어요. 아래는 여러 곳의 결제 데이터를 고객별로 정리하는 예시예요.</p>
          <div className="mt-12 md:mt-16"><FlowCanvas /></div>
          <ol className="mt-12 grid gap-10 md:mt-16 md:grid-cols-3 md:gap-12">
            {([
              ['서비스를 연결해요', '연결할 곳을 고르고 API 키를 붙여 넣으면 저장하는 순간 실제로 연결해 보고 결과를 알려 드려요. PostgreSQL·MySQL 같은 데이터베이스와 S3 호환 저장소도 연결할 수 있어요.', true],
              ['원하는 걸 말하고 골라요', '‘지난달 결제를 고객별로 묶어 줘’처럼 말하면 AI가 정리 방법을 제안하고, 필요한 것만 골라 담아요.', false],
              ['표로 받아서 바로 써요', '결과는 표 하나로 정리돼요. 엑셀, 팀 전용 API, 레시피 URL로 가져가요. 레시피 URL에는 키와 데이터가 들어가지 않아요.', false],
            ] as [string, string, boolean][]).map(([t, d, ready], i) => (
              <li key={t} data-reveal style={{ '--i': i } as CSSProperties} className="relative border-t-2 border-grey-200 pt-6">
                <span className="step-rule -top-0.5" />
                <h3 className="flex flex-wrap items-center gap-2.5 text-[22px] font-bold">{t}{!ready && <Chip>곧 열려요</Chip>}</h3>
                <p className="mt-3 text-[16px] leading-[1.75] text-body">{d}</p>
              </li>
            ))}
          </ol>
        </section>

        <section id="security" className="bg-grey-50 py-24 md:py-32">
          <div className="mx-auto grid max-w-[1200px] gap-12 px-6 md:grid-cols-[5fr_7fr] md:gap-16">
            <div>
              <h2 data-reveal className="text-[32px] font-bold leading-[1.25] md:sticky md:top-28 md:text-[44px]">키를 맡기는 일이라<br />처음부터 이렇게<br />만들었어요</h2>
            </div>
            <dl className="divide-y divide-grey-200 border-y border-grey-200">
              {([
                ['lock', '키는 암호화해서 보관해요', '키마다 별도 암호화 키로 잠그고(AES-256-GCM), 그 암호화 키는 데이터베이스와 따로 둬요. 저장한 키는 다시 보여 주지 않아요.'],
                ['shield', '다른 워크스페이스와 섞이지 않아요', '데이터베이스가 워크스페이스마다 행 단위로 막아요. 워크스페이스 정보 없이 실행된 조회는 실패해요.'],
                ['log', '누가 무엇을 했는지 남아요', '초대, 권한 변경, 키 변경을 모두 기록해요. 기록이 바뀌면 몇 번째부터인지 찾아내요.'],
                ['refresh', '내부망으로 새어 나가지 않아요', '연결 확인 요청은 공인 주소로만 보내고, 다른 주소로 넘기는 응답은 따라가지 않아요.'],
              ] as [IconName, string, string][]).map(([i, t, d], n) => (
                <div key={t} data-reveal style={{ '--i': n } as CSSProperties} className="grid grid-cols-[40px_1fr] gap-x-5 py-8">
                  <Icon name={i} className="mt-0.5 size-7 text-primary" />
                  <dt className="text-[20px] font-bold">{t}</dt>
                  <dd className="col-start-2 mt-2 text-[16px] leading-[1.75] text-body">{d}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section data-reveal className="mx-auto max-w-[1200px] px-6 py-24 text-center md:py-32">
          <h2 className="text-[32px] font-bold leading-tight md:text-[44px]">지금 워크스페이스를 만들어 보세요</h2>
          <p className="mt-4 text-[17px] text-body">팀원은 메일로 초대하면 돼요.</p>
          <button className={`${btn('primary', 'lg')} mt-10`} onClick={onStart}>{cta}</button>
        </section>
      </main>

      <footer className="border-t border-grey-100">
        <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-4 px-6 py-10 text-[14px] text-sub">
          <Wordmark />
          <span>© 2026 UDCP</span>
        </div>
      </footer>
    </div>
  )
}

// n8n-style flow picture of the product: sources -> assistant -> table -> outputs. Sample content, labelled.
function FlowCanvas() {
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
