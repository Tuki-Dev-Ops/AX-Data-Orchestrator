import { useEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from 'react'
import { BRANDS } from '../../lib/brands'
import { BrandMark, Icon, Wordmark, type IconName } from '../../lib/icons'
import { navigate } from '../../lib/nav'
import { btn, Chip } from '../../lib/ui'
import { LINKS, PRODUCTS, SOON, type Service } from './data'

export type SiteProps = { signedIn: boolean; onStart: () => void; onLogin: () => void }

/** In-site link: a real href (new tab, copy link still work), client-side navigation on a plain click. */
export function Link({ to, className, children, onNavigate }: { to: string; className?: string; children: ReactNode; onNavigate?: () => void }) {
  const go = (e: MouseEvent) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    onNavigate?.()
    navigate(to)
    window.scrollTo({ top: 0 })
  }
  return <a href={to} onClick={go} className={className} aria-current={window.location.pathname === to ? 'page' : undefined}>{children}</a>
}

export function SiteShell({ title, children, ...nav }: SiteProps & { title?: string; children: ReactNode }) {
  useEffect(() => { document.title = title ? `${title} — Nexus` : 'Nexus — 모든 데이터를 하나의 플랫폼으로' }, [title])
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
  const cta = nav.signedIn ? '콘솔로 가기' : '무료로 시작하기'
  return (
    <div className="min-h-screen bg-white">
      <Header {...nav} cta={cta} />
      <main>{children}</main>
      <Footer {...nav} cta={cta} />
    </div>
  )
}

type NavProps = SiteProps & { cta: string }
const navLink = 'rounded-[10px] px-3.5 py-2 text-[15px] font-medium text-body transition-colors hover:bg-grey-100 hover:text-ink aria-[current=page]:font-semibold aria-[current=page]:text-ink'

function Header({ signedIn, cta, onStart, onLogin }: NavProps) {
  const [mobile, setMobile] = useState(false)
  const close = () => setMobile(false)
  return (
    <header className="sticky top-0 z-30 border-b border-grey-100 bg-white/90 backdrop-blur-md">
      <nav aria-label="주요 메뉴" className="mx-auto flex h-16 max-w-[1200px] items-center justify-between gap-4 px-6">
        <Link to="/" className="-m-1 rounded-lg p-1"><Wordmark className="h-8 w-auto" /></Link>
        <div className="hidden flex-1 items-center gap-1 pl-6 md:flex">
          <ServiceMenu />
          {LINKS.map(([to, t]) => <Link key={to} to={to} className={navLink}>{t}</Link>)}
        </div>
        <div className="flex items-center gap-2">
          {!signedIn && <button className={`${btn('grey', 'sm')} max-md:hidden`} onClick={onLogin}>로그인</button>}
          <button className={`${btn('primary', 'sm')} max-[380px]:hidden`} onClick={onStart}>{cta}</button>
          <button className="grid size-10 place-items-center rounded-[10px] text-ink hover:bg-grey-100 md:hidden" aria-expanded={mobile}
            aria-controls="mobile-menu" aria-label={mobile ? '메뉴 닫기' : '메뉴 열기'} onClick={() => setMobile((m) => !m)}>
            <Icon name={mobile ? 'x' : 'menu'} className="size-5" />
          </button>
        </div>
      </nav>
      {mobile && (
        <div id="mobile-menu" className="max-h-[calc(100svh-64px)] overflow-y-auto border-t border-grey-100 bg-white px-4 pb-6 pt-3 md:hidden">
          <p className="px-3 pb-1 pt-2 text-[13px] font-semibold text-sub">서비스</p>
          <ProductLinks onNavigate={close} />
          <div className="mt-2 grid border-t border-grey-100 pt-2">
            {LINKS.map(([to, t]) => <Link key={to} to={to} onNavigate={close} className={`${navLink} py-3`}>{t}</Link>)}
          </div>
          <div className="mt-3 grid gap-2">
            <button className={`${btn('primary', 'md')} w-full`} onClick={onStart}>{cta}</button>
            {!signedIn && <button className={`${btn('grey', 'md')} w-full`} onClick={onLogin}>로그인</button>}
          </div>
        </div>
      )}
    </header>
  )
}

function ServiceMenu() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const outside = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); button.current?.focus() } }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', esc) }
  }, [open])
  const here = PRODUCTS.some((p) => p.to === window.location.pathname)
  return (
    <div ref={ref} className="relative" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}>
      <button ref={button} aria-expanded={open} aria-controls="service-menu" onClick={() => setOpen((o) => !o)}
        className={`flex items-center gap-1 ${navLink} aria-expanded:bg-grey-100 aria-expanded:text-ink ${here ? 'font-semibold text-ink' : ''}`}>
        서비스<Icon name="chevron" className={`size-4 transition-transform duration-200 ${open ? '-rotate-90' : 'rotate-90'}`} />
      </button>
      <div id="service-menu" data-open={open || undefined} className="menu-panel absolute left-0 top-full pt-2">
        <div className="w-[380px] rounded-2xl bg-white p-2 shadow-[0_2px_4px_rgb(0_23_51/0.04),0_16px_40px_rgb(0_23_51/0.12)] ring-1 ring-grey-200">
          <ProductLinks onNavigate={() => setOpen(false)} />
        </div>
      </div>
    </div>
  )
}

function ProductLinks({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <ul className="grid gap-0.5">
      {PRODUCTS.map((p) => (
        <li key={p.to}>
          <Link to={p.to} onNavigate={onNavigate} className="flex items-start gap-3.5 rounded-xl p-3 transition-colors hover:bg-grey-50 aria-[current=page]:bg-grey-50">
            <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${p.live ? 'bg-primary text-white' : 'bg-primary-weak text-primary'}`}><Icon name={p.icon} className="size-5" /></span>
            <span>
              <span className="flex items-center gap-2 text-[15px] font-semibold text-ink">{p.title}{!p.live && <span className="text-[12px] font-semibold text-sub">곧 열려요</span>}</span>
              <span className="mt-0.5 block text-[14px] text-sub">{p.desc}</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function Footer({ cta, signedIn, onStart, onLogin }: NavProps) {
  const col = 'text-[15px] text-body transition-colors hover:text-ink'
  return (
    <footer className="border-t border-grey-100 bg-grey-50">
      <div className="mx-auto grid max-w-[1200px] gap-12 px-6 pb-12 pt-16 md:grid-cols-[1.6fr_1fr_1fr_1fr] md:gap-8">
        <div>
          <Link to="/" className="inline-block"><Wordmark className="h-8 w-auto" /></Link>
          <p className="mt-4 max-w-[17rem] text-[15px] leading-[1.7] text-sub">어디에 있든 모든 데이터를 하나의 플랫폼으로 모으고, 원하는 모양으로 가공해요.</p>
        </div>
        <nav aria-label="서비스">
          <p className="text-[14px] font-semibold text-ink">서비스</p>
          <ul className="mt-4 grid gap-3">
            {PRODUCTS.map((p) => <li key={p.to}><Link to={p.to} className={col}>{p.title}</Link>{!p.live && <span className="ml-2 text-[12px] font-semibold text-sub">곧 열려요</span>}</li>)}
          </ul>
        </nav>
        <nav aria-label="알아보기">
          <p className="text-[14px] font-semibold text-ink">알아보기</p>
          <ul className="mt-4 grid gap-3">
            {LINKS.map(([to, t]) => <li key={to}><Link to={to} className={col}>{t}</Link></li>)}
          </ul>
        </nav>
        <div>
          <p className="text-[14px] font-semibold text-ink">시작하기</p>
          <ul className="mt-4 grid justify-items-start gap-3">
            <li><button className={col} onClick={onStart}>{cta}</button></li>
            {!signedIn && <li><button className={col} onClick={onLogin}>로그인</button></li>}
          </ul>
        </div>
      </div>
      <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-3 border-t border-grey-200 px-6 py-6 text-[13px] text-sub">
        <span>© 2026 Nexus</span>
        <span className="flex items-center gap-1.5"><Icon name="lock" className="size-3.5" />연결에 쓴 키는 암호화해서 보관해요</span>
      </div>
    </footer>
  )
}

/** Top of every inner page: centred statement, open-or-not, next action, then the product in a window frame. */
export function PageHero({ title, lead, live = true, visual, onStart, signedIn }: { title: ReactNode; lead: string; live?: boolean; visual?: ReactNode; onStart: () => void; signedIn: boolean }) {
  return (
    <section className="relative overflow-hidden">
      <div aria-hidden="true" className="hero-wash pointer-events-none absolute inset-x-0 top-0 h-[640px]" />
      <div className="relative mx-auto max-w-[1200px] px-6 pt-20 text-center md:pt-28">
        {!live && <div data-reveal className="mb-6 flex justify-center"><Chip tone="blue">곧 열려요</Chip></div>}
        <h1 data-reveal className="mx-auto max-w-3xl text-[38px] font-bold leading-[1.18] tracking-[-0.04em] text-balance md:text-[60px]">{title}</h1>
        <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mx-auto mt-6 max-w-[36rem] text-[17px] leading-[1.75] text-body md:text-[19px]">{lead}</p>
        <div data-reveal style={{ '--i': 2 } as CSSProperties} className="mt-10 flex flex-wrap justify-center gap-3">
          {live
            ? <button className={btn('primary', 'lg')} onClick={onStart}>{signedIn ? '콘솔로 가기' : '무료로 시작하기'}</button>
            : <Link to="/services/connect" className={btn('primary', 'lg')}>지금은 데이터 연결부터</Link>}
          <Link to="/integrations" className={btn('grey', 'lg')}>연결 서비스 보기</Link>
        </div>
      </div>
      {visual ? (
        <div className="relative mx-auto max-w-[820px] px-5 pb-24 pt-16 md:pb-32 md:pt-20">
          <figure data-reveal style={{ '--i': 3 } as CSSProperties} className="window rounded-[28px] bg-white p-2 ring-1 ring-grey-200/80">
            <figcaption className="flex items-center gap-1.5 px-4 pb-2.5 pt-2">
              <span className="size-2.5 rounded-full bg-grey-200" /><span className="size-2.5 rounded-full bg-grey-200" /><span className="size-2.5 rounded-full bg-grey-200" />
              <span className="ml-auto text-[12px] font-medium text-sub">예시 화면</span>
            </figcaption>
            <div className="canvas-dots rounded-[22px] bg-grey-50 px-5 py-8 md:px-12 md:py-12"><div className="mx-auto max-w-[520px]">{visual}</div></div>
          </figure>
        </div>
      ) : <div className="pb-20 md:pb-28" />}
    </section>
  )
}

/** Facts as an editorial split: the claim stays pinned on the left while the ruled list of proofs scrolls past. */
export function Features({ title, lead, items, grey = false }: { title: ReactNode; lead?: string; items: [IconName, string, ReactNode][]; grey?: boolean }) {
  return (
    <section className={grey ? 'bg-grey-50' : undefined}>
      <div className="mx-auto grid max-w-[1200px] gap-12 px-6 py-24 md:grid-cols-[5fr_7fr] md:gap-16 md:py-32">
        <div>
          <h2 data-reveal className="text-[30px] font-bold leading-[1.25] tracking-[-0.03em] text-balance md:sticky md:top-28 md:text-[42px]">{title}</h2>
          {lead && <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-5 max-w-md text-[17px] leading-[1.75] text-body md:sticky md:top-[15.5rem]">{lead}</p>}
        </div>
        <dl className="border-b border-grey-200">
          {items.map(([i, t, d], n) => (
            <div key={t} data-reveal style={{ '--i': n % 3 } as CSSProperties} className="grid grid-cols-[auto_1fr] gap-x-5 border-t border-grey-200 py-8 md:gap-x-7 md:py-10">
              <span className={`grid size-11 place-items-center rounded-xl text-primary ${grey ? 'bg-white ring-1 ring-grey-200' : 'bg-primary-weak'}`}><Icon name={i} className="size-[22px]" /></span>
              <div>
                <dt className="pt-2 text-[19px] font-bold tracking-[-0.02em] md:text-[21px]">{t}</dt>
                <dd className="mt-2.5 max-w-[34rem] text-[16px] leading-[1.75] text-body">{d}</dd>
              </div>
            </div>
          ))}
        </dl>
      </div>
    </section>
  )
}

/** Three ordered beats with the rule that fills as each arrives. */
export function Steps({ title, items }: { title: ReactNode; items: string[][] }) {
  return (
    <section className="mx-auto max-w-[1200px] px-6 py-24 md:py-32">
      <h2 data-reveal className="text-[30px] font-bold leading-[1.25] tracking-[-0.03em] md:text-[42px]">{title}</h2>
      <ol className="mt-14 grid gap-10 md:mt-16 md:grid-cols-3 md:gap-12">
        {items.map(([t, d], i) => (
          <li key={t} data-reveal style={{ '--i': i } as CSSProperties} className="relative border-t-2 border-grey-200 pt-6">
            <span className="step-rule -top-0.5" />
            <h3 className="text-[21px] font-bold tracking-[-0.02em]">{t}</h3>
            <p className="mt-3 text-[16px] leading-[1.75] text-body">{d}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function ServiceTile({ s: [name, how, icon] }: { s: Service }) {
  return (
    <li className="flex h-16 shrink-0 items-center gap-3 rounded-2xl bg-white pl-3 pr-5 ring-1 ring-grey-200">
      {icon === 'code'
        ? <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary-weak text-primary"><Icon name={icon} className="size-5" /></span>
        : <BrandMark name={name} />}
      <span className="min-w-0 leading-tight"><span className="block truncate text-[15px] font-semibold text-ink">{name}</span><span className="text-[13px] text-sub">{how}</span></span>
    </li>
  )
}

export function SoonList() {
  return (
    <div className="flex flex-col gap-3 md:flex-row md:items-center md:gap-5">
      <p className="shrink-0 text-[15px] font-semibold text-sub">곧 열려요</p>
      <ul className="flex flex-wrap gap-2">
        {SOON.map((s) => (
          <li key={s} className={`flex h-10 items-center gap-2 rounded-xl border border-dashed border-grey-300 pr-3 text-[14px] font-medium text-sub ${BRANDS[s] ? 'pl-1.5' : 'pl-3'}`}>
            {BRANDS[s] && <BrandMark plain name={s} className="size-7 rounded-lg grayscale" />}{s}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function CtaBand({ onStart, signedIn, title = '지금 워크스페이스를 만들어 보세요' }: { onStart: () => void; signedIn: boolean; title?: string }) {
  return (
    <section className="mx-auto max-w-[1200px] px-5 pb-24 md:px-6 md:pb-32">
      <div data-reveal className="cta-panel relative overflow-hidden rounded-[32px] px-6 py-16 text-center md:py-20">
        <h2 className="relative mx-auto max-w-2xl text-[30px] font-bold leading-tight tracking-[-0.03em] text-white text-balance md:text-[42px]">{title}</h2>
        <p className="relative mt-4 text-[17px] text-white/85">팀원은 메일로 초대하면 돼요.</p>
        <button className="relative mt-10 inline-flex h-14 items-center rounded-2xl bg-white px-7 text-[17px] font-semibold text-primary-text transition-[background-color,transform] duration-150 hover:bg-primary-weak active:scale-[0.98]" onClick={onStart}>{signedIn ? '콘솔로 가기' : '무료로 시작하기'}</button>
      </div>
    </section>
  )
}
