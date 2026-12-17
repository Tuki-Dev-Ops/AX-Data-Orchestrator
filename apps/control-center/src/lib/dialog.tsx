import { useEffect, useRef, type ReactNode } from 'react'
import { Icon } from './icons'

// Native <dialog>: focus trap, Esc to close and inert background come from the platform.
export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="dialog-title"
      className="m-auto w-[min(520px,calc(100vw-32px))] rounded-[28px] bg-white p-0 text-ink shadow-[0_20px_60px_rgba(0,23,51,0.18)] backdrop:bg-[rgba(0,23,51,0.35)]">
      {open && (
        <div className="p-7">
          <div className="mb-6 flex items-start justify-between gap-4">
            <h2 id="dialog-title" className="text-[22px] font-bold leading-snug">{title}</h2>
            <button onClick={onClose} aria-label="닫기" className="-m-1.5 grid size-9 place-items-center rounded-full text-sub hover:bg-grey-100">
              <Icon name="x" className="size-5" />
            </button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  )
}
