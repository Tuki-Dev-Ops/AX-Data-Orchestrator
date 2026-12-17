import type { ReactNode } from 'react'
import { ApiError } from './api'

export const ROLE_KO = { owner: '소유자', admin: '관리자', editor: '편집자', viewer: '뷰어' } as const

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null
  const p = error instanceof ApiError ? error.problem : null
  return (
    <div role="alert" className="rounded-2xl bg-err-weak px-4 py-3.5 text-[15px] text-err">
      <p className="font-medium">{p?.error_message ?? '문제가 생겼어요. 잠시 후 다시 시도해 주세요.'}</p>
      {p?.trace_id && <p className="mt-1 text-[13px] text-sub">문의할 때 이 코드를 알려 주세요 · {p.trace_id}</p>}
    </div>
  )
}

export function Card({ title, children, action, className = '' }:
  { title?: string; children: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <section className={`rounded-[var(--radius-card)] bg-white p-6 md:p-7 ${className}`}>
      {(title || action) && (
        <header className="mb-5 flex items-center justify-between gap-4">
          {title && <h2 className="text-[19px] font-bold">{title}</h2>}
          {action}
        </header>
      )}
      {children}
    </section>
  )
}

const TONES = {
  ok: 'bg-ok-weak text-ok', warn: 'bg-warn-weak text-warn', err: 'bg-err-weak text-err',
  blue: 'bg-primary-weak text-primary-text', grey: 'bg-grey-100 text-body',
} as const
export type Tone = keyof typeof TONES
export function Chip({ tone = 'grey', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`inline-flex h-7 items-center whitespace-nowrap rounded-lg px-2.5 text-[13px] font-semibold ${TONES[tone]}`}>{children}</span>
}

const base = 'inline-flex select-none items-center justify-center gap-1.5 whitespace-nowrap font-semibold transition-[background-color,transform] duration-150 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-40'
const SIZES = { lg: 'h-14 rounded-2xl px-6 text-[17px]', md: 'h-12 rounded-[14px] px-5 text-base', sm: 'h-9 rounded-[10px] px-3.5 text-[14px]' }
const KINDS = {
  primary: 'bg-primary text-white hover:bg-primary-press',
  weak: 'bg-primary-weak text-primary-text hover:bg-[#dcebfd]',
  grey: 'bg-grey-100 text-body hover:bg-grey-200',
  danger: 'bg-err-weak text-err hover:bg-[#ffe0e0]',
}
export const btn = (kind: keyof typeof KINDS = 'primary', size: keyof typeof SIZES = 'md') => `${base} ${SIZES[size]} ${KINDS[kind]}`

export const input =
  'h-14 w-full rounded-2xl border border-grey-200 bg-white px-4 text-[17px] text-ink placeholder:text-sub ' +
  'transition-colors focus:border-primary focus:outline-none focus:ring-4 focus:ring-primary/15'
export const select =
  'h-12 rounded-[14px] border border-grey-200 bg-white px-3.5 text-base text-ink focus:border-primary focus:outline-none focus:ring-4 focus:ring-primary/15'

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="grid gap-2">
      <span className="text-[15px] font-semibold text-body">{label}</span>
      {children}
      {hint && <span className="text-[13px] leading-relaxed text-sub">{hint}</span>}
    </label>
  )
}

export function PageTitle({ title, sub, action }: { title: string; sub?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[26px] font-bold leading-tight">{title}</h1>
        {sub && <p className="mt-1.5 text-[15px] text-sub">{sub}</p>}
      </div>
      {action}
    </div>
  )
}

export function Avatar({ text }: { text: string }) {
  return (
    <span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-xl bg-grey-100 text-[15px] font-bold text-body">
      {text.slice(0, 1).toUpperCase()}
    </span>
  )
}
