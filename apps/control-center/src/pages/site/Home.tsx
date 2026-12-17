import type { CSSProperties, ReactNode } from 'react'
import { Icon, type IconName } from '../../lib/icons'
import { btn, Chip } from '../../lib/ui'
import { WorldMap } from '../WorldMap'
import { APIS, DATA, PRODUCTS, TOTAL } from './data'
import { Link, ServiceTile, SiteShell, SoonList, type SiteProps } from './Shell'
import { AgentSample, AutomationSample, FlowCanvas } from './visuals'

export function Home(p: SiteProps) {
  const cta = p.signedIn ? '콘솔로 가기' : '무료로 시작하기'
  return (
    <SiteShell {...p}>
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
            <button id="hero-cta" className={btn('primary', 'lg')} onClick={p.onStart}>{cta}</button>
            <Link to="/services/connect" className={btn('grey', 'lg')}>서비스 둘러보기</Link>
          </div>
        </div>
        <figure id="hero-globe" className="relative z-0 mt-8 px-4 md:absolute md:inset-0 md:m-0 md:p-0">
          <WorldMap />
        </figure>
      </section>

      <section className="overflow-hidden border-y border-grey-100 bg-grey-50 py-20 md:py-28">
        <div className="mx-auto flex max-w-[1200px] flex-col gap-6 px-6 md:flex-row md:items-end md:justify-between">
          <div>
            <h2 data-reveal className="text-[30px] font-bold leading-[1.25] md:text-[40px]">지금 바로 연결되는<br />{TOTAL}개 서비스</h2>
            <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-4 max-w-md text-[16px] leading-[1.7] text-body">저장하는 순간 실제로 접속해 보고, 연결됐는지 알려 드려요.</p>
          </div>
          <Link to="/integrations" className="group flex items-center gap-1 text-[16px] font-semibold text-primary-text">
            전체 보기<Icon name="arrow" className="size-4 transition-transform group-hover:translate-x-0.5" />
          </Link>
        </div>
        <div className="mt-12 grid gap-3">
          {[DATA, APIS].map((row, r) => (
            <div key={r} className="marquee">
              <div className={`marquee-track${r ? ' marquee-track--rev' : ''}`}>
                {[0, 1].map((copy) => (
                  <ul key={copy} aria-hidden={copy === 1 || undefined} className="flex gap-3">
                    {row.map((s) => <ServiceTile key={s[0]} s={s} />)}
                  </ul>
                ))}
              </div>
            </div>
          ))}
        </div>
        <div className="mx-auto mt-10 max-w-[1200px] px-6"><SoonList /></div>
      </section>

      <section className="mx-auto max-w-[1200px] px-6 py-24 md:py-32">
        <h2 data-reveal className="max-w-2xl text-[32px] font-bold leading-[1.25] md:text-[44px]">연결하고, 말하고,<br />표로 받아요</h2>
        <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-5 max-w-xl text-[17px] leading-[1.7] text-body">API든 데이터베이스든 따로 열어 보던 데이터를 한 흐름으로 이어요. 아래는 여러 곳의 결제 데이터를 고객별로 정리하는 예시예요.</p>
        <div className="mt-12 md:mt-16"><FlowCanvas /></div>
        <ol className="mt-12 grid gap-10 md:mt-16 md:grid-cols-3 md:gap-12">
          {PRODUCTS.map((s, i) => (
            <li key={s.to} data-reveal style={{ '--i': i } as CSSProperties} className="relative border-t-2 border-grey-200 pt-6">
              <span className="step-rule -top-0.5" />
              <h3 className="flex flex-wrap items-center gap-2.5 text-[22px] font-bold">{s.title}{!s.live && <Chip>곧 열려요</Chip>}</h3>
              <p className="mt-3 text-[16px] leading-[1.75] text-body">{STEP[i]}</p>
              <Link to={s.to} className="group mt-4 inline-flex items-center gap-1 text-[15px] font-semibold text-primary-text">
                자세히 보기<Icon name="arrow" className="size-4 transition-transform group-hover:translate-x-0.5" />
              </Link>
            </li>
          ))}
        </ol>
      </section>

      <Showcase to="/services/agent" title="AI Agent" lead="말하면, 가공 방법을 골라 드려요" visual={<AgentSample />}
        body="연결한 데이터를 살펴보고 ‘지난달 결제를 고객별로 묶어 줘’ 같은 요청에 맞는 정리 방법을 몇 가지 제안해요." />
      <Showcase to="/services/automation" flip title="데이터 가공 자동화" lead="한 번 정한 가공을, 정한 때마다" visual={<AutomationSample />}
        body="만든 표를 레시피로 저장해 두면 정한 시간마다 새 데이터를 모아 같은 방식으로 정리해서 보내요." />

      <section className="bg-grey-50">
        <div className="mx-auto grid max-w-[1200px] gap-10 px-6 py-20 md:grid-cols-[5fr_7fr] md:items-center md:gap-16 md:py-24">
          <div>
            <h2 data-reveal className="text-[28px] font-bold leading-[1.3] md:text-[36px]">키를 맡기는 일이라<br />처음부터 이렇게 만들었어요</h2>
            <Link to="/security" className="group mt-6 inline-flex items-center gap-1 text-[16px] font-semibold text-primary-text">
              보안 자세히 보기<Icon name="arrow" className="size-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </div>
          <ul className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
            {([['lock', '키는 암호화해서 따로 보관'], ['shield', '워크스페이스끼리 섞이지 않음'], ['log', '누가 무엇을 했는지 기록'], ['refresh', '내부망으로 새어 나가지 않음']] as [IconName, string][]).map(([i, t], n) => (
              <li key={t} data-reveal style={{ '--i': n } as CSSProperties} className="flex items-center gap-3 text-[17px] font-semibold text-ink">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white text-primary ring-1 ring-grey-200"><Icon name={i} className="size-5" /></span>{t}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section data-reveal className="mx-auto max-w-[1200px] px-6 py-24 text-center md:py-32">
        <h2 className="text-[32px] font-bold leading-tight md:text-[44px]">지금 워크스페이스를 만들어 보세요</h2>
        <p className="mt-4 text-[17px] text-body">팀원은 메일로 초대하면 돼요.</p>
        <button className={`${btn('primary', 'lg')} mt-10`} onClick={p.onStart}>{cta}</button>
      </section>
    </SiteShell>
  )
}

const STEP = [
  '연결할 곳을 고르고 키를 붙여 넣으면, 저장하는 순간 실제로 연결해 보고 결과를 알려 드려요.',
  '‘지난달 결제를 고객별로 묶어 줘’처럼 말하면 AI가 정리 방법을 제안하고, 필요한 것만 골라 담아요.',
  '정한 가공을 정한 때마다 다시 돌려서 엑셀, 팀 전용 API, 레시피 URL로 받아요.',
]

function Showcase({ to, title, lead, body, visual, flip = false }: { to: string; title: string; lead: string; body: string; visual: ReactNode; flip?: boolean }) {
  return (
    <section className="border-t border-grey-100">
      <div className="mx-auto grid max-w-[1200px] items-center gap-12 px-6 py-24 md:grid-cols-2 md:gap-20 md:py-28">
        <div className={flip ? 'md:order-2' : undefined}>
          <h2 data-reveal className="flex flex-wrap items-center gap-3 text-[32px] font-bold leading-tight md:text-[44px]">{title}<Chip>곧 열려요</Chip></h2>
          <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-5 text-[21px] font-semibold leading-snug text-ink md:text-[24px]">{lead}</p>
          <p data-reveal style={{ '--i': 2 } as CSSProperties} className="mt-4 max-w-[32rem] text-[17px] leading-[1.75] text-body">{body}</p>
          <Link to={to} className={`${btn('grey', 'md')} mt-8`}>자세히 보기</Link>
        </div>
        <figure data-reveal style={{ '--i': 1 } as CSSProperties} className="rounded-[var(--radius-card)] bg-grey-50 p-5 ring-1 ring-grey-100 md:p-8">
          {visual}
          <figcaption className="mt-4 text-right text-[13px] text-sub">예시 화면</figcaption>
        </figure>
      </div>
    </section>
  )
}
