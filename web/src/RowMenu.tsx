import type React from 'react'
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Pencil } from './ui'

const Trash = () => <svg aria-hidden width={15} height={15} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M9.5 7V5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v2M6.5 7l.8 11.2A2 2 0 0 0 9.3 20h5.4a2 2 0 0 0 2-1.8L17.5 7" /></svg>

// one "more" button per chat; the menu lives on the body because the sidebar clips and blurs its children
export function RowMenu({ t, onRename, onDelete }: { t: (k: string) => string; onRename: () => void; onDelete: () => void }) {
  const [at, setAt] = useState<{ left: number; top: number } | null>(null)
  const [sure, setSure] = useState(false)
  const btn = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!at) return
    const close = () => setAt(null)
    const out = (e: Event) => { const n = e.target as Node; if (!menu.current?.contains(n) && !btn.current?.contains(n)) close() }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); close(); btn.current?.focus() } }
    document.addEventListener('pointerdown', out, true); document.addEventListener('keydown', key, true)
    document.addEventListener('scroll', close, true); window.addEventListener('resize', close)
    return () => {
      document.removeEventListener('pointerdown', out, true); document.removeEventListener('keydown', key, true)
      document.removeEventListener('scroll', close, true); window.removeEventListener('resize', close)
    }
  }, [at])
  const toggle = (e: React.MouseEvent) => {
    e.stopPropagation()
    if (at) return setAt(null)
    const r = btn.current!.getBoundingClientRect()
    setSure(false); setAt({ left: r.left - 6, top: r.bottom + 96 > window.innerHeight ? r.top - 92 : r.bottom + 6 })
  }
  const stop = (e: React.SyntheticEvent) => e.stopPropagation()   // events from a portal still reach the row in React
  return <>
    <button ref={btn} className="more" data-open={!!at} aria-label={t('chatMenu')} aria-haspopup="menu" aria-expanded={!!at} onClick={toggle} onDoubleClick={stop}>
      <svg aria-hidden width={16} height={16} viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.9" /><circle cx="12" cy="12" r="1.9" /><circle cx="19" cy="12" r="1.9" /></svg>
    </button>
    {at && createPortal(
      <div ref={menu} role="menu" className="rmenu" style={at} onClick={stop} onDoubleClick={stop}>
        <button role="menuitem" onClick={() => { setAt(null); onRename() }}><Pencil s={15} />{t('rename')}</button>
        <button role="menuitem" className={sure ? 'sure' : 'danger'} onClick={() => { if (!sure) return setSure(true); setAt(null); onDelete() }}><Trash />{sure ? t('delSure') : t('delYes')}</button>
      </div>, document.body)}
  </>
}
