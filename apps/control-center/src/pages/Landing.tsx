import type { JSX } from 'react'
import { usePath } from '../lib/nav'
import { btn } from '../lib/ui'
import { Agent } from './site/Agent'
import { Automation } from './site/Automation'
import { Connect } from './site/Connect'
import { Home } from './site/Home'
import { Integrations } from './site/Integrations'
import { Login } from './site/Login'
import { Security } from './site/Security'
import { Link, SiteShell, type SiteProps } from './site/Shell'

// Public site: one page per path. Keyed by path so each page's scroll reveal starts fresh.
const PAGES: Record<string, (p: SiteProps) => JSX.Element> = {
  '/': Home, '/services/connect': Connect, '/services/agent': Agent, '/services/automation': Automation,
  '/integrations': Integrations, '/security': Security, '/login': Login,
}

export function Landing(props: SiteProps) {
  const path = usePath()
  const Page = PAGES[path.replace(/\/+$/, '') || '/'] ?? NotFound
  return <Page key={path} {...props} />
}

function NotFound(p: SiteProps) {
  return (
    <SiteShell {...p} title="페이지를 찾을 수 없어요">
      <section className="mx-auto grid min-h-[60svh] max-w-[1200px] place-content-center px-6 py-24 text-center">
        <h1 className="text-[32px] font-bold md:text-[44px]">페이지를 찾을 수 없어요</h1>
        <p className="mt-4 text-[17px] text-body">주소가 바뀌었거나 없는 페이지예요.</p>
        <Link to="/" className={`${btn('primary', 'lg')} mx-auto mt-10`}>홈으로 가기</Link>
      </section>
    </SiteShell>
  )
}
