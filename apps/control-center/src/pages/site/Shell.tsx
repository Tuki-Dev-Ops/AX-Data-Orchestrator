import { useEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from 'react'
import { Icon, Wordmark, type IconName } from '../../lib/icons'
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

/** Top of every inner page: what it is, whether it is open yet, the next action, and a picture of it. */
export function PageHero({ title, lead, live = true, visual, onStart, signedIn }: { title: ReactNode; lead: string; live?: boolean; visual?: ReactNode; onStart: () => void; signedIn: boolean }) {
  return (
    <section className="border-b border-grey-100">
      <div className={`mx-auto grid max-w-[1200px] items-center gap-12 px-6 py-16 md:py-24 ${visual ? 'md:grid-cols-[1fr_1.05fr] md:gap-16' : ''}`}>
        <div>
          {!live && <div data-reveal className="mb-5"><Chip tone="blue">곧 열려요</Chip></div>}
          <h1 data-reveal className="max-w-2xl text-[36px] font-bold leading-[1.2] tracking-[-0.035em] text-balance md:text-[52px]">{title}</h1>
          <p data-reveal style={{ '--i': 1 } as CSSProperties} className="mt-6 max-w-[34rem] text-[17px] leading-[1.75] text-body md:text-[19px]">{lead}</p>
          <div data-reveal style={{ '--i': 2 } as CSSProperties} className="mt-9 flex flex-wrap gap-3">
            {live
              ? <button className={btn('primary', 'lg')} onClick={onStart}>{signedIn ? '콘솔로 가기' : '무료로 시작하기'}</button>
              : <Link to="/services/connect" className={btn('primary', 'lg')}>지금은 데이터 연결부터</Link>}
            <Link to="/integrations" className={btn('grey', 'lg')}>연결 서비스 보기</Link>
          </div>
        </div>
        {visual && (
          <figure data-reveal style={{ '--i': 1 } as CSSProperties} className="rounded-[var(--radius-card)] bg-grey-50 p-5 ring-1 ring-grey-100 md:p-8">
            {visual}
            <figcaption className="mt-4 text-right text-[13px] text-sub">예시 화면</figcaption>
          </figure>
        )}
      </div>
    </section>
  )
}

/** Rows of term + explanation; the page's main body when a list of facts is the content. */
export function FactList({ items }: { items: [IconName, string, string][] }) {
  return (
    <dl className="divide-y divide-grey-200 border-y border-grey-200">
      {items.map(([i, t, d], n) => (
        <div key={t} data-reveal style={{ '--i': n } as CSSProperties} className="grid grid-cols-[40px_1fr] gap-x-5 py-8">
          <Icon name={i} className="mt-0.5 size-7 text-primary" />
          <dt className="text-[20px] font-bold">{t}</dt>
          <dd className="col-start-2 mt-2 text-[16px] leading-[1.75] text-body">{d}</dd>
        </div>
      ))}
    </dl>
  )
}

/** Section with a sticky heading on the left and its content on the right. */
export function Split({ title, children, grey = false }: { title: ReactNode; children: ReactNode; grey?: boolean }) {
  return (
    <section className={grey ? 'bg-grey-50' : undefined}>
      <div className="mx-auto grid max-w-[1200px] gap-12 px-6 py-24 md:grid-cols-[5fr_7fr] md:gap-16 md:py-32">
        <div><h2 data-reveal className="text-[30px] font-bold leading-[1.25] md:sticky md:top-28 md:text-[40px]">{title}</h2></div>
        <div>{children}</div>
      </div>
    </section>
  )
}

export function ServiceTile({ s: [name, how, icon] }: { s: Service }) {
  return (
    <li className="flex h-16 shrink-0 items-center gap-3 rounded-2xl bg-white pl-3 pr-5 ring-1 ring-grey-200">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary-weak text-primary"><Icon name={icon} className="size-5" /></span>
      <span className="min-w-0 leading-tight"><span className="block truncate text-[15px] font-semibold text-ink">{name}</span><span className="text-[13px] text-sub">{how}</span></span>
    </li>
  )
}

export function SoonList() {
  return (
    <div className="flex flex-col gap-3 md:flex-row md:items-center md:gap-5">
      <p className="shrink-0 text-[15px] font-semibold text-sub">곧 열려요</p>
      <ul className="flex flex-wrap gap-2">
        {SOON.map((s) => <li key={s} className="rounded-lg border border-dashed border-grey-300 px-3 py-1.5 text-[14px] font-medium text-sub">{s}</li>)}
      </ul>
    </div>
  )
}

export function CtaBand({ onStart, signedIn, title = '지금 워크스페이스를 만들어 보세요' }: { onStart: () => void; signedIn: boolean; title?: string }) {
  return (
    <section data-reveal className="mx-auto max-w-[1200px] px-6 py-24 text-center md:py-32">
      <h2 className="text-[32px] font-bold leading-tight text-balance md:text-[44px]">{title}</h2>
      <p className="mt-4 text-[17px] text-body">팀원은 메일로 초대하면 돼요.</p>
      <button className={`${btn('primary', 'lg')} mt-10`} onClick={onStart}>{signedIn ? '콘솔로 가기' : '무료로 시작하기'}</button>
    </section>
  )
}
