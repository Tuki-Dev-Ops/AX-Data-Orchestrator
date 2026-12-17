import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { ErrorBox } from '../lib/ui'

export const INVITE_KEY = 'udcp.pendingInvite'

// The token arrives in the URL fragment (never sent to servers). It is kept only until login completes.
export function AcceptInvite({ onJoined }: { onJoined: (tenant: string) => void }) {
  const [error, setError] = useState<unknown>(null)
  useEffect(() => {
    const token = sessionStorage.getItem(INVITE_KEY)
    sessionStorage.removeItem(INVITE_KEY)
    if (!token) return
    api<{ tenant_id: string }>('/invitations/accept', { method: 'POST', body: JSON.stringify({ token }) })
      .then((r) => onJoined(r.tenant_id), setError)
  }, [onJoined])
  return (
    <div className="mx-auto w-full max-w-[440px] py-8">
      <h1 className="text-[28px] font-bold">초대를 수락하고 있어요</h1>
      <div className="mt-6">{error ? <ErrorBox error={error} /> : <p role="status" className="text-[16px] text-body">잠시만 기다려 주세요…</p>}</div>
    </div>
  )
}
