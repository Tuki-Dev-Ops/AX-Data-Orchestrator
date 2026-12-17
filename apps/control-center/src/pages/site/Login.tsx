import { useEffect, useState } from 'react'
import { login } from '../../lib/auth'
import { GoogleG, Icon, Wordmark } from '../../lib/icons'
import { navigate } from '../../lib/nav'
import { TOTAL } from './data'
import { Link, type SiteProps } from './Shell'

// Sign-in is Google only (ADR-0008): one button, and the same button signs a new user up.
// next is only ever a console path, so a crafted link cannot send the user elsewhere after login.
export function Login({ signedIn }: SiteProps) {
  const raw = new URLSearchParams(window.location.search).get('next') ?? ''
  const next = /^\/app(\/[\w/-]*)?$/.test(raw) ? raw : '/app'
  const [busy, setBusy] = useState(false)
  useEffect(() => { document.title = '로그인 · Nexus' }, [])
  useEffect(() => { if (signedIn) navigate(next, true) }, [signedIn, next])

  return (
    <main className="grid min-h-svh bg-white lg:grid-cols-[minmax(420px,44%)_1fr]">
      <aside className="relative hidden overflow-hidden bg-[linear-gradient(155deg,#4a8af5_0%,#2a6de6_48%,#1a4fb8_100%)] p-14 text-white lg:flex lg:flex-col">
        <img src="/brand/routes.svg" alt="" className="pointer-events-none absolute inset-0 size-full object-cover" />
        <Link to="/" className="relative w-fit rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white" aria-label="Nexus 홈">
          <img src="/brand/nexus-logo-white.svg" alt="" className="h-10 w-auto" />
        </Link>
        <div className="relative mt-auto">
          <p className="text-[34px] font-bold leading-[1.32] tracking-[-0.035em]">어디에 있든 모든 데이터,<br />하나의 플랫폼으로</p>
          <p className="mt-5 flex items-center gap-2 text-[15px] text-white/85"><Icon name="lock" className="size-4" />{TOTAL}개 서비스 연결 · 키는 암호화해서 보관해요</p>
        </div>
      </aside>

      <section className="flex flex-col px-6 py-8 md:px-12">
        <div className="flex items-center justify-between">
          <Link to="/" className="rounded-lg lg:invisible" aria-label="Nexus 홈"><Wordmark className="h-8 w-auto" /></Link>
          <Link to="/" className="inline-flex h-10 items-center gap-1.5 rounded-xl px-3 text-[14px] font-semibold text-sub transition-colors hover:bg-grey-100 hover:text-ink">
            <Icon name="arrow" className="size-4 rotate-180" />홈으로
          </Link>
        </div>

        <div className="mx-auto my-auto w-full max-w-[400px] py-16">
          <h1 className="text-[32px] font-bold leading-[1.25] tracking-[-0.035em] md:text-[36px]">Nexus에 로그인</h1>
          <p className="mt-3 text-[17px] leading-[1.7] text-body">Google 계정 하나로 로그인과 가입을 함께 해요.</p>

          <button type="button" disabled={busy} onClick={() => { setBusy(true); void login(next).catch(() => setBusy(false)) }}
            className="mt-10 flex h-14 w-full items-center justify-center gap-3 rounded-2xl bg-white text-[17px] font-semibold text-ink ring-1 ring-grey-300 transition-[background-color,box-shadow] hover:bg-grey-50 hover:ring-grey-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary active:bg-grey-100 disabled:cursor-progress disabled:opacity-70">
            <GoogleG className="size-5" />
            {busy ? 'Google로 이동하는 중…' : 'Google로 계속하기'}
          </button>

          <div className="mt-10 grid gap-3 border-t border-grey-200 pt-6 text-[14px] leading-[1.7] text-sub">
            <p className="flex gap-2"><Icon name="check" className="mt-1 size-4 shrink-0 text-primary" />처음이면 같은 버튼으로 바로 가입돼요. 비밀번호는 만들지 않아요.</p>
            <p className="flex gap-2"><Icon name="check" className="mt-1 size-4 shrink-0 text-primary" />Nexus는 Google 계정의 이름, 이메일, 프로필 사진만 받아요.</p>
          </div>
        </div>
      </section>
    </main>
  )
}
