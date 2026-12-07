import { useEffect, useState } from 'react'
import { useI } from './i18n'
import { Icon } from './ui'

// The visitor's own OpenRouter key on a public deployment. It stays in this browser: for the tab, or longer if asked.
const NAME = 'rd.orkey'
export const loadKey = () => { try { return localStorage.getItem(NAME) || sessionStorage.getItem(NAME) || '' } catch { return '' } }
export const saveKey = (key: string, remember: boolean) => {
  try { localStorage.removeItem(NAME); sessionStorage.removeItem(NAME); if (key) (remember ? localStorage : sessionStorage).setItem(NAME, key) } catch { /* private mode */ }
}

export function KeyModal({ value, onSave, onClose }: { value: string; onSave: (k: string) => void; onClose: () => void }) {
  const { t } = useI()
  const [key, setKey] = useState(value)
  const [remember, setRemember] = useState(() => { try { return !!localStorage.getItem(NAME) } catch { return false } })
  const [show, setShow] = useState(false)
  useEffect(() => { const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }; document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h) }, [onClose])
  const save = () => { const k = key.trim(); saveKey(k, remember); onSave(k); onClose() }
  return (
    <div className="modal-back" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal glass-strong relative w-[min(27rem,100%)] p-6" role="dialog" aria-modal="true" aria-label={t('keyTitle')}>
        <button className="hv absolute top-3 right-3 grid size-9 place-items-center text-ink2" aria-label={t('done2')} onClick={onClose}><Icon n="close" s={18} /></button>
        <h2 className="m-0 mb-2 pr-8 text-[1.1875rem] font-bold tracking-tight">{t('keyTitle')}</h2>
        <p className="mt-0 mb-4 text-[0.875rem] leading-relaxed text-ink2">{t('keyText')}</p>
        <div className="relative">
          <input autoFocus className="txt !pr-16" type={show ? 'text' : 'password'} value={key} onChange={e => setKey(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') save() }} placeholder="sk-or-v1-…" autoComplete="off" spellCheck={false} aria-label={t('apiKey')} />
          <button type="button" className="linkbtn absolute top-1/2 right-3 -translate-y-1/2 border-0 text-[0.75rem] !text-ink2" onClick={() => setShow(!show)}>{show ? t('hide') : t('show')}</button>
        </div>
        <label className="mt-4 flex cursor-pointer items-center justify-between gap-3 text-[0.8125rem] text-ink2"><span>{t('remember')}</span>
          <button type="button" role="switch" aria-checked={remember} className="switch" onClick={() => setRemember(!remember)} /></label>
        <button className="pri mt-5 h-11 w-full text-[0.9375rem] font-medium" onClick={save}>{t('keySave')}</button>
        <a className="mt-3 flex items-center justify-center gap-1.5 text-[0.8125rem] text-ink2" href="https://openrouter.ai/keys" target="_blank" rel="noopener noreferrer">{t('keyGet')}<Icon n="external" s={12} /></a>
      </div>
    </div>
  )
}
