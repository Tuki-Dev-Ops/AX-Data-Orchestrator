import { useId } from 'react'
import { BRANDS } from './brands'

// Inline SVG icons (stroke 1.75, 24 grid). Decorative by default: pair with visible text or pass a label.
const P: Record<string, string> = {
  grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  plug: 'M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0zM12 18v4',
  spark: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z',
  table: 'M3 5h18v14H3zM3 10h18M3 15h18M9 5v14',
  users: 'M16 20v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 18.5V20M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM20 20v-1.5a3.5 3.5 0 0 0-2.5-3.35M15.5 4.15a3.5 3.5 0 0 1 0 6.7',
  log: 'M4 5h16M4 10h16M4 15h10M4 20h7',
  shield: 'M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6zM9 12l2 2 4-4',
  lock: 'M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4',
  link: 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',
  arrow: 'M5 12h14M13 6l6 6-6 6',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  logout: 'M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10',
  layers: 'M12 3l9 5-9 5-9-5zM3 13l9 5 9-5',
  chain: 'M8 12h8M6 8H5a4 4 0 0 0 0 8h1M18 8h1a4 4 0 0 1 0 8h-1',
  chevron: 'M9 6l6 6-6 6',
  plus: 'M12 5v14M5 12h14',
  x: 'M6 6l12 12M18 6L6 18',
  key: 'M15 7a4 4 0 1 1-3.5 6l-7.5 7H2v-2l1-1h2v-2h2l3.5-3.5A4 4 0 0 1 15 7z',
  refresh: 'M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4',
  trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
  db: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  box: 'M3 4h18v5H3zM5 9v11h14V9M10 13h4',
  code: 'M8 7l-5 5 5 5M16 7l5 5-5 5',
  menu: 'M4 7h16M4 12h16M4 17h16',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2',
}
export type IconName = keyof typeof P

export function Icon({ name, className = 'size-4', label }: { name: IconName; className?: string; label?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round"
      strokeLinejoin="round" className={className} role={label ? 'img' : undefined}
      aria-label={label} aria-hidden={label ? undefined : true}>
      <path d={P[name]} />
    </svg>
  )
}

// Nexus mark: an N drawn as one route from a source node (bottom left) to a destination node (top right).
// Same artwork as public/brand/*.svg; the wordmark is Pretendard Bold outlined to paths, so no text is rendered.
const NEXUS_TEXT = 'M55.78 8.5H52.69V18.03H52.55L46 8.5H43.26V23.5H46.37V13.97H46.5L53.08 23.5H55.78ZM62.92 23.73C65.69 23.73 67.56 22.36 67.99 20.29H65.07C64.76 20.97 64.01 21.43 62.98 21.43C61.4 21.43 60.39 20.37 60.39 18.67H68.07V17.8C68.07 13.97 65.75 12.1 62.79 12.1C59.5 12.1 57.36 14.45 57.36 17.93C57.36 21.49 59.48 23.73 62.92 23.73ZM60.39 16.75C60.44 15.45 61.44 14.4 62.85 14.4C64.22 14.4 65.17 15.38 65.17 16.75ZM72.13 12.25H68.96L72.19 17.86L68.83 23.5H72.02L74.22 19.58L76.46 23.5H79.6L76.23 17.86L79.52 12.25H76.35L74.22 16.21ZM88.05 18.71C88.05 20.25 86.99 21.06 85.87 21.06C84.67 21.06 83.9 20.21 83.9 18.88V12.25H80.84V19.42C80.84 22.05 82.37 23.65 84.63 23.65C86.33 23.65 87.53 22.77 88.05 21.47H88.17V23.5H91.11V12.25H88.05ZM99.49 15.59H102.37C102.21 13.45 100.45 12.1 97.61 12.1C94.71 12.1 92.84 13.45 92.86 15.61C92.84 17.26 93.96 18.38 96.1 18.8L97.96 19.17C99.02 19.4 99.49 19.75 99.49 20.33C99.49 21.06 98.75 21.51 97.63 21.51C96.51 21.51 95.79 21.06 95.64 20.16H92.55C92.8 22.36 94.58 23.73 97.63 23.73C100.61 23.73 102.6 22.24 102.62 20.02C102.6 18.4 101.55 17.43 99.37 16.97L97.36 16.56C96.3 16.33 95.89 15.94 95.91 15.44C95.89 14.76 96.66 14.28 97.65 14.28C98.67 14.28 99.37 14.8 99.49 15.59Z'

function Mark() {
  const id = useId()
  return (
    <>
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#4a8af5" /><stop offset="1" stopColor="#1f5bcc" /></linearGradient></defs>
      <rect width="32" height="32" rx="9" fill={`url(#${id})`} />
      <path d="M10 17.8V9l12 14V14.2" fill="none" stroke="#fff" strokeWidth="3.3" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="22" cy="9.2" r="2.35" fill="#fff" />
      <circle cx="10" cy="22.8" r="2.35" fill="#fff" />
    </>
  )
}

export function Logo({ className = 'size-8' }: { className?: string }) {
  return <svg viewBox="0 0 32 32" className={className} aria-hidden="true"><Mark /></svg>
}

export function Wordmark({ className = 'h-8 w-auto' }: { className?: string }) {
  return (
    <svg viewBox="0 0 104 32" className={className} role="img" aria-label="Nexus">
      <Mark />
      <path className="fill-ink" d={NEXUS_TEXT} />
    </svg>
  )
}

/** A service's logo on a tile (real mark when Simple Icons has it, otherwise the neutral initial; never a lookalike). */
export function BrandMark({ name, className = 'size-10 rounded-xl', plain = false }: { name: string; className?: string; plain?: boolean }) {
  const b = BRANDS[name]
  return (
    <span aria-hidden="true" className={`grid shrink-0 place-items-center ${b?.dark ? 'bg-ink' : plain ? 'bg-grey-50' : 'bg-white ring-1 ring-grey-200'} ${className}`}>
      {b
        ? <svg viewBox="0 0 24 24" className="size-[52%]" fill={b.hex}><path d={b.path} /></svg>
        : <span className="text-[0.95em] font-bold text-sub">{name[0]}</span>}
    </span>
  )
}

/** Google's four-colour G, as its sign-in branding guidelines require on a "Continue with Google" button. */
export function GoogleG({ className = 'size-5' }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  )
}
