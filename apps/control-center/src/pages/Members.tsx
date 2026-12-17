import { useCallback, useEffect, useState } from 'react'
import { api, type Invitation, type Member, type Role } from '../lib/api'
import { Dialog } from '../lib/dialog'
import { Avatar, btn, Card, Chip, ErrorBox, input, PageTitle, ROLE_KO, select } from '../lib/ui'

const ASSIGNABLE: Record<Role, Role[]> = {
  owner: ['owner', 'admin', 'editor', 'viewer'], admin: ['editor', 'viewer'], editor: [], viewer: [],
}

export function Members({ tenant, role, me }: { tenant: string; role: Role; me: string }) {
  const [members, setMembers] = useState<Member[]>([])
  const [invites, setInvites] = useState<Invitation[]>([])
  const [email, setEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<Role>('viewer')
  const [error, setError] = useState<unknown>(null)
  const [sent, setSent] = useState<string | null>(null)
  const [removing, setRemoving] = useState<Member | null>(null)
  const manager = role === 'owner' || role === 'admin'

  const load = useCallback(async () => {
    try {
      setMembers(await api<Member[]>('/members', { tenant }))
      if (manager) setInvites(await api<Invitation[]>('/invitations', { tenant }))
    } catch (err) {
      setError(err)
    }
  }, [tenant, manager])
  useEffect(() => void load(), [load])

  async function run(fn: () => Promise<unknown>) {
    setError(null)
    try {
      await fn()
      await load()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <>
      <PageTitle title="멤버" sub="함께 쓸 팀원을 초대하고 역할을 정해요." />
      <ErrorBox error={error} />

      {manager && (
        <Card title="팀원 초대하기">
          <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => {
            e.preventDefault()
            void run(async () => {
              await api('/invitations', { tenant, method: 'POST', body: JSON.stringify({ email, role: inviteRole }) })
              setSent(email)
              setEmail('')
            })
          }}>
            <label className="sr-only" htmlFor="invite-email">초대할 이메일</label>
            <input id="invite-email" type="email" required placeholder="초대할 사람의 이메일" className={`${input} flex-1`}
              value={email} onChange={(e) => { setEmail(e.target.value); setSent(null) }} />
            <label className="sr-only" htmlFor="invite-role">역할</label>
            <select id="invite-role" className={`${select} h-14 rounded-2xl text-[16px]`} value={inviteRole} onChange={(e) => setInviteRole(e.target.value as Role)}>
              {ASSIGNABLE[role].filter((r) => r !== 'owner').map((r) => <option key={r} value={r}>{ROLE_KO[r]}</option>)}
            </select>
            <button className={btn('primary', 'lg')}>초대하기</button>
          </form>
          {sent && <p role="status" className="mt-3 text-[14px] font-medium text-ok">{sent}님에게 초대 메일을 보냈어요.</p>}
          {invites.length > 0 && (
            <ul className="mt-6 border-t border-grey-100 pt-4">
              {invites.map((i) => (
                <li key={i.id} className="flex items-center gap-3 py-2.5">
                  <span className="min-w-0 flex-1 truncate text-[15px] font-medium">{i.email}</span>
                  <Chip>{ROLE_KO[i.role]}</Chip>
                  <span className="hidden text-[13px] text-sub sm:inline">{new Date(i.expires_at).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric' })}까지</span>
                  <button className={btn('grey', 'sm')} onClick={() => run(() => api(`/invitations/${i.id}`, { tenant, method: 'DELETE' }))}>취소</button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      <Card title={`멤버 ${members.length}명`}>
        <ul className="-mx-2">
          {members.map((m) => {
            const self = m.user_sub === me
            const editable = ASSIGNABLE[role].includes(m.role)
            return (
              <li key={m.user_sub} className="flex items-center gap-3.5 rounded-2xl px-2 py-3">
                <Avatar text={m.email ?? '?'} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[16px] font-semibold">{m.email ?? m.user_sub}{self && <span className="ml-1.5 text-[14px] font-medium text-sub">(나)</span>}</span>
                  <span className="block text-[13px] text-sub">{new Date(m.created_at).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' })} 참여</span>
                </span>
                {editable ? (
                  <select aria-label={`${m.email} 역할`} className={`${select} h-10 text-[14px]`} value={m.role}
                    onChange={(e) => run(() => api(`/members/${m.user_sub}`, { tenant, method: 'PATCH', body: JSON.stringify({ role: e.target.value }) }))}>
                    {ASSIGNABLE[role].map((r) => <option key={r} value={r}>{ROLE_KO[r]}</option>)}
                  </select>
                ) : <Chip>{ROLE_KO[m.role]}</Chip>}
                {(self || editable) && <button className={btn('grey', 'sm')} onClick={() => setRemoving(m)}>{self ? '나가기' : '내보내기'}</button>}
              </li>
            )
          })}
        </ul>
      </Card>

      <Dialog open={!!removing} onClose={() => setRemoving(null)}
        title={removing?.user_sub === me ? '이 워크스페이스에서 나갈까요?' : `${removing?.email}님을 내보낼까요?`}>
        <p className="text-[16px] leading-relaxed text-body">다시 들어오려면 초대를 받아야 해요.</p>
        <div className="mt-7 grid grid-cols-2 gap-2">
          <button className={btn('grey', 'lg')} onClick={() => setRemoving(null)}>취소</button>
          <button className={btn('primary', 'lg')} onClick={() => {
            const m = removing!
            setRemoving(null)
            void run(() => api(`/members/${m.user_sub}`, { tenant, method: 'DELETE' }))
          }}>{removing?.user_sub === me ? '나가기' : '내보내기'}</button>
        </div>
      </Dialog>
    </>
  )
}
