import { useCallback, useEffect, useState } from 'react'
import { api, type Me } from '../lib/api'
import { accountUrl, logout } from '../lib/auth'
import { Icon, Wordmark, type IconName } from '../lib/icons'
import { navigate } from '../lib/nav'
import { ErrorBox, ROLE_KO } from '../lib/ui'
import { AcceptInvite, INVITE_KEY } from './AcceptInvite'
import { Audit } from './Audit'
import { CreateWorkspace } from './CreateWorkspace'
import { Members } from './Members'
import { Overview } from './Overview'
import { Sources } from './Sources'

const TENANT_KEY = 'udcp.tenant'
type Item = { to?: string; icon: IconName; label: string; managers?: boolean }
const NAV: Item[] = [
  { to: '/app', icon: 'grid', label: '홈' },
  { to: '/app/sources', icon: 'plug', label: '데이터 연결' },
  { icon: 'spark', label: 'AI 비서' },
  { icon: 'table', label: '내보내기' },
  { to: '/app/members', icon: 'users', label: '멤버' },
  { to: '/app/audit', icon: 'log', label: '활동 기록', managers: true },
]

function NavLink({ item, path }: { item: Item; path: string }) {
  const active = path === item.to
  if (!item.to) {
    return (
      <span aria-disabled="true" className="flex h-11 items-center gap-3 rounded-xl px-3 text-[15px] font-semibold text-grey-400">
        <Icon name={item.icon} className="size-5" />{item.label}<span className="ml-auto text-[12px] font-medium">곧 열려요</span>
      </span>
    )
  }
  return (
    <a href={item.to} aria-current={active ? 'page' : undefined} onClick={(e) => { e.preventDefault(); navigate(item.to!) }}
      className={`flex h-11 shrink-0 items-center gap-3 rounded-xl px-3 text-[15px] font-semibold transition-colors ${
        active ? 'bg-grey-100 text-ink' : 'text-body hover:bg-grey-50 hover:text-ink'}`}>
      <Icon name={item.icon} className={`size-5 ${active ? 'text-primary' : ''}`} />{item.label}
    </a>
  )
}

export function Console({ path }: { path: string }) {
  const [me, setMe] = useState<Me | null>(null)
  const [current, setCurrent] = useState<string | null>(localStorage.getItem(TENANT_KEY))
  const [error, setError] = useState<unknown>(null)
  const [inviting, setInviting] = useState(() => Boolean(sessionStorage.getItem(INVITE_KEY)))

  const refresh = useCallback(async (select?: string) => {
    try {
      const m = await api<Me>('/me')
      setMe(m)
      setCurrent((prev) => {
        const ids = m.memberships.map((x) => x.tenant_id)
        const next = select ?? (prev && ids.includes(prev) ? prev : ids[0] ?? null)
        if (next) localStorage.setItem(TENANT_KEY, next) // workspace id only, not a secret
        return next
      })
    } catch (err) {
      setError(err)
    }
  }, [])
  useEffect(() => { if (!inviting) void refresh() }, [inviting, refresh])

  const joined = useCallback((tid: string) => { setInviting(false); void refresh(tid); navigate('/app') }, [refresh])
  const membership = me?.memberships.find((m) => m.tenant_id === current)
  const manager = membership?.role === 'owner' || membership?.role === 'admin'
  const items = NAV.filter((n) => !n.managers || manager)

  return (
    <div className="flex min-h-screen bg-grey-50">
      <aside className="sticky top-0 hidden h-screen w-[264px] shrink-0 flex-col border-r border-grey-100 bg-white md:flex">
        <a href="/" className="flex h-[72px] items-center px-6" aria-label="Nexus 홈"><Wordmark /></a>
        {me && me.memberships.length > 0 && (
          <div className="px-4 pb-3">
            <label className="sr-only" htmlFor="ws">워크스페이스</label>
            <select id="ws" className="h-12 w-full rounded-[14px] bg-grey-100 px-3.5 text-[15px] font-semibold text-ink focus:outline-none focus:ring-4 focus:ring-primary/15"
              value={current ?? ''} onChange={(e) => { localStorage.setItem(TENANT_KEY, e.target.value); setCurrent(e.target.value) }}>
              {me.memberships.map((m) => <option key={m.tenant_id} value={m.tenant_id}>{m.name}</option>)}
            </select>
            {membership && <p className="mt-2 px-1 text-[13px] text-sub">내 역할 · {ROLE_KO[membership.role]}</p>}
          </div>
        )}
        <nav aria-label="콘솔 메뉴" className="flex-1 px-3 py-2">
          <ul className="grid gap-0.5">{items.map((n) => <li key={n.label}><NavLink item={n} path={path} /></li>)}</ul>
        </nav>
        <div className="border-t border-grey-100 p-3">
          <p className="truncate px-3 py-2 text-[13px] text-sub" title={me?.email ?? ''}>{me?.email}</p>
          <a href={accountUrl} target="_blank" rel="noreferrer" className="flex h-10 items-center gap-3 rounded-xl px-3 text-[14px] font-medium text-body hover:bg-grey-50">
            <Icon name="shield" className="size-[18px]" />보안 · 기기 관리
          </a>
          <button className="flex h-10 w-full items-center gap-3 rounded-xl px-3 text-[14px] font-medium text-body hover:bg-grey-50" onClick={() => void logout()}>
            <Icon name="logout" className="size-[18px]" />로그아웃
          </button>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-10 border-b border-grey-100 bg-white/95 backdrop-blur md:hidden">
          <div className="flex h-14 items-center justify-between px-4">
            <Wordmark />
            <button className="text-[14px] font-semibold text-body" onClick={() => void logout()}>로그아웃</button>
          </div>
          <nav aria-label="콘솔 메뉴 (모바일)" className="flex gap-1 overflow-x-auto px-3 pb-2">
            {items.filter((n) => n.to).map((n) => <NavLink key={n.label} item={n} path={path} />)}
          </nav>
        </header>
        <main className="mx-auto grid max-w-[960px] gap-6 px-5 py-8 md:px-8 md:py-12">
          <ErrorBox error={error} />
          {inviting ? <AcceptInvite onJoined={joined} />
            : !me ? <p role="status" className="text-[15px] text-sub">불러오는 중이에요…</p>
            : me.memberships.length === 0 ? <CreateWorkspace onCreated={(id) => void refresh(id)} />
            : membership && (
              path === '/app/sources' ? <Sources tenant={membership.tenant_id} role={membership.role} />
              : path === '/app/members' ? <Members tenant={membership.tenant_id} role={membership.role} me={me.sub} />
              : path === '/app/audit' && manager ? <Audit tenant={membership.tenant_id} />
              : <Overview tenant={membership.tenant_id} name={membership.name} manager={manager} />
            )}
        </main>
      </div>
    </div>
  )
}
