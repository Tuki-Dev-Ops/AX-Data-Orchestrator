import { useEffect, useState } from 'react'
import { api, type AuditPage, type Connection, type Invitation, type Member } from '../lib/api'
import { Icon } from '../lib/icons'
import { ACTION_KO, ago } from '../lib/labels'
import { navigate } from '../lib/nav'
import { Card, Chip, ErrorBox, PageTitle } from '../lib/ui'

type Data = { members: Member[]; conns: Connection[]; invites: Invitation[] | null; audit: AuditPage | null }

export function Overview({ tenant, name, manager }: { tenant: string; name: string; manager: boolean }) {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => {
    Promise.all([
      api<Member[]>('/members', { tenant }),
      api<Connection[]>('/connections', { tenant }),
      manager ? api<Invitation[]>('/invitations', { tenant }) : null,
      manager ? api<AuditPage>('/audit-events?limit=6', { tenant }) : null,
    ]).then(([members, conns, invites, audit]) => setData({ members, conns, invites, audit }), setError)
  }, [tenant, manager])

  const connected = data?.conns.filter((c) => c.state === 'CONNECTED').length
  const stats = [
    ['연결된 서비스', data ? `${connected}/${data.conns.length}` : '—', '/app/sources'],
    ['멤버', data ? `${data.members.length}명` : '—', '/app/members'],
    ['대기 중인 초대', data?.invites ? `${data.invites.length}건` : '—', '/app/members'],
  ] as const
  const steps = [
    { label: '워크스페이스 만들기', done: true },
    { label: '데이터 연결하기', done: (connected ?? 0) > 0, to: '/app/sources' },
    { label: '팀원 초대하기', done: (data?.members.length ?? 0) > 1, to: '/app/members' },
    { label: 'AI 비서에게 물어보기', soon: true },
  ]
  const go = (to: string) => (e: React.MouseEvent) => { e.preventDefault(); navigate(to) }

  return (
    <>
      <PageTitle title={name} sub="워크스페이스를 한눈에 볼 수 있어요." />
      <ErrorBox error={error} />
      <div className="grid gap-3 sm:grid-cols-3">
        {stats.map(([label, value, to]) => (
          <a key={label} href={to} onClick={go(to)} className="rounded-[var(--radius-card)] bg-white p-6 transition-shadow hover:shadow-[0_4px_16px_rgba(0,23,51,0.06)]">
            <p className="text-[14px] font-semibold text-sub">{label}</p>
            <p className="mt-2 text-[28px] font-bold tabular-nums">{value}</p>
          </a>
        ))}
      </div>

      <Card title="시작하기">
        <ol className="-mx-2">
          {steps.map((s, i) => {
            const row = (
              <>
                <span className={`grid size-7 shrink-0 place-items-center rounded-full text-[13px] font-bold ${s.done ? 'bg-primary text-white' : 'bg-grey-100 text-sub'}`}>
                  {s.done ? <Icon name="check" className="size-4" /> : i + 1}
                </span>
                <span className={`flex-1 text-[16px] font-semibold ${s.done ? 'text-sub' : 'text-ink'}`}>{s.label}</span>
                {s.soon ? <Chip>곧 열려요</Chip> : !s.done && s.to && <Icon name="chevron" className="size-5 text-grey-400" />}
              </>
            )
            return (
              <li key={s.label}>
                {s.to && !s.done
                  ? <a href={s.to} onClick={go(s.to)} className="flex items-center gap-4 rounded-2xl px-2 py-3.5 hover:bg-grey-50">{row}</a>
                  : <div className="flex items-center gap-4 px-2 py-3.5">{row}</div>}
              </li>
            )
          })}
        </ol>
      </Card>

      {manager && (
        <Card title="최근 활동" action={
          <a href="/app/audit" onClick={go('/app/audit')} className="text-[14px] font-semibold text-primary-text hover:underline">전체 보기</a>}>
          {!data?.audit?.events.length ? <p className="text-[15px] text-sub">아직 기록이 없어요.</p> : (
            <ul className="grid gap-1">
              {data.audit.events.map((e) => (
                <li key={e.seq} className="flex items-center justify-between gap-4 py-2.5 text-[15px]">
                  <span className="font-medium">{ACTION_KO[e.action] ?? e.action}</span>
                  <time className="shrink-0 text-[14px] text-sub">{ago(e.occurred_at)}</time>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </>
  )
}
