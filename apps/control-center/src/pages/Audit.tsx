import { useEffect, useState } from 'react'
import { api, type AuditPage } from '../lib/api'
import { Icon } from '../lib/icons'
import { ACTION_KO } from '../lib/labels'
import { Card, Chip, ErrorBox, PageTitle } from '../lib/ui'

const DETAIL_KO: Record<string, string> = { email: '이메일', role: '역할', name: '이름', preset: '서비스', version: '키 버전' }

export function Audit({ tenant }: { tenant: string }) {
  const [page, setPage] = useState<AuditPage | null>(null)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => { api<AuditPage>('/audit-events?limit=200', { tenant }).then(setPage, setError) }, [tenant])

  return (
    <>
      <PageTitle title="활동 기록" sub="누가 언제 무엇을 바꿨는지 남겨요. 기록이 조작되면 바로 알 수 있어요."
        action={page && (page.chain_intact
          ? <Chip tone="ok"><Icon name="check" className="mr-1 size-3.5" />기록이 온전해요</Chip>
          : <span role="alert"><Chip tone="err">{page.first_broken_seq}번째 기록부터 바뀐 흔적이 있어요</Chip></span>)} />
      <ErrorBox error={error} />
      <Card className="p-2 md:p-3">
        {page && page.events.length === 0 && <p className="p-5 text-[15px] text-sub">아직 기록이 없어요.</p>}
        <ul>
          {page?.events.map((e) => {
            const detail = Object.entries(e.detail).filter(([k, v]) => DETAIL_KO[k] && v != null)
            return (
              <li key={e.seq} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 rounded-2xl px-4 py-3.5 hover:bg-grey-50">
                <div className="min-w-0">
                  <p className="text-[16px] font-semibold">{ACTION_KO[e.action] ?? e.action}</p>
                  {detail.length > 0 && <p className="mt-0.5 truncate text-[14px] text-sub">{detail.map(([k, v]) => `${DETAIL_KO[k]} ${String(v)}`).join(' · ')}</p>}
                </div>
                <time className="shrink-0 text-[14px] tabular-nums text-sub">{new Date(e.occurred_at).toLocaleString('ko-KR', { dateStyle: 'medium', timeStyle: 'short' })}</time>
              </li>
            )
          })}
        </ul>
      </Card>
    </>
  )
}
