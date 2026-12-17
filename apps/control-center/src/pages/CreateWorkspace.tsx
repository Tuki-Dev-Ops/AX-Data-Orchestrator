import { useState } from 'react'
import { api } from '../lib/api'
import { btn, ErrorBox, Field, input } from '../lib/ui'

export function CreateWorkspace({ onCreated }: { onCreated: (id: string) => void }) {
  const [name, setName] = useState('')
  const [slug, setSlug] = useState('')
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const t = await api<{ id: string }>('/tenants', { method: 'POST', body: JSON.stringify({ name, slug }) })
      onCreated(t.id)
    } catch (err) {
      setError(err)
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-[440px] py-8">
      <h1 className="text-[28px] font-bold leading-snug">워크스페이스 이름을<br />정해 주세요</h1>
      <p className="mt-3 text-[16px] text-body">팀이나 회사 이름이면 좋아요. 나중에 팀원을 초대할 수 있어요.</p>
      <form onSubmit={submit} className="mt-10 grid gap-6">
        <Field label="이름">
          <input className={input} value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} placeholder="예: 가나상사 데이터팀" />
        </Field>
        <Field label="주소에 쓸 이름" hint="영문 소문자로 시작하고, 소문자·숫자·밑줄(_)만 쓸 수 있어요. 만든 뒤에는 바꿀 수 없어요.">
          <input className={input} value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} required
            pattern="^[a-z][a-z0-9_]{1,40}$" placeholder="gana_data" />
        </Field>
        <ErrorBox error={error} />
        <button className={`${btn('primary', 'lg')} mt-2 w-full`} disabled={busy}>{busy ? '만드는 중…' : '만들기'}</button>
      </form>
    </div>
  )
}
