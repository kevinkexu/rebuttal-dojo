import type React from 'react'
import { useEffect, useState } from 'react'
import { LANGS, useI } from './i18n'
import { Icon } from './ui'

const TABS = [['general', 'general'], ['appearance', 'appearance'], ['chat', 'chat'], ['data', 'data'], ['shortcuts', 'shortcuts'], ['about', 'about']] as const
const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)
const MOD = isMac ? '⌘' : 'Ctrl'

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line py-4 last:border-b-0">
    <div className="min-w-0 flex-1 basis-56"><div className="text-[0.9375rem]">{label}</div>{!!hint && <div className="mt-0.5 text-[0.8125rem] leading-snug text-ink3">{hint}</div>}</div>
    <div className="shrink-0">{children}</div>
  </div>
}
function Seg<T extends string | number>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return <div className="seg" role="group">{options.map(([v, l]) => <button key={String(v)} aria-pressed={value === v} onClick={() => onChange(v)}>{l}</button>)}</div>
}
const Switch = ({ on, onChange, label }: { on: boolean; onChange: (b: boolean) => void; label: string }) => <button role="switch" aria-checked={on} aria-label={label} className="switch" onClick={() => onChange(!on)} />

export function SettingsModal({ onClose, onExport, onExportMd, onClearChats, onClearKey, nChats }: { onClose: () => void; onExport: () => void; onExportMd: () => void; onClearChats: () => void; onClearKey: () => void; nChats: number }) {
  const { t, s, set } = useI()
  const [tab, setTab] = useState<string>('general')
  const [sure, setSure] = useState(false)
  useEffect(() => { const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }; document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h) }, [onClose])
  const sc: [string, string][] = [[t('sc_send'), s.sendKey === 'enter' ? 'Enter' : MOD + '+Enter'], [t('sc_nl'), s.sendKey === 'enter' ? 'Shift+Enter' : 'Enter'], [t('sc_model'), MOD + '+K'], [t('sc_side'), MOD + '+B'], [t('sc_new'), MOD + '+Shift+O'], [t('sc_concern'), '1 – 9'], [t('sc_close'), 'Esc']]
  return (
    <div className="modal-back" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal glass-strong flex h-[min(38rem,90dvh)] w-[min(52rem,100%)] overflow-hidden max-md:flex-col" role="dialog" aria-modal="true" aria-label={t('stSettings')}>
        <div className="flex shrink-0 flex-col border-r border-line p-3 max-md:flex-row max-md:items-center max-md:overflow-x-auto max-md:border-r-0 max-md:border-b md:w-[13rem]">
          <div className="mb-2 flex items-center justify-between px-2 pt-1 max-md:mb-0 max-md:mr-2 max-md:pt-0"><span className="text-[1.0625rem] font-semibold max-md:hidden">{t('stSettings')}</span></div>
          {TABS.map(([id, k]) => <button key={id} className={`row-m whitespace-nowrap max-md:!w-auto ${tab === id ? 'on' : ''}`} onClick={() => setTab(id)}>{t(k)}</button>)}
        </div>
        <div className="scroll relative min-w-0 flex-1 overflow-y-auto px-6 pt-5 pb-6">
          <button className="hv absolute top-3 right-3 grid size-9 place-items-center text-ink2" aria-label={t('done2')} onClick={onClose}><Icon n="close" s={18} /></button>
          <h2 className="m-0 mb-2 text-[1.375rem] font-bold tracking-tight">{t(tab === 'general' ? 'general' : tab)}</h2>
          {tab === 'general' && <>
            <Row label={t('language')}><Seg value={s.lang} options={LANGS.map(l => [l.id, l.name] as [typeof s.lang, string])} onChange={lang => set({ lang })} /></Row>
            <Row label={t('sendKey')}><div className="seg" role="group"><button aria-pressed={s.sendKey === 'enter'} onClick={() => set({ sendKey: 'enter' })}>Enter</button><button aria-pressed={s.sendKey === 'mod'} onClick={() => set({ sendKey: 'mod' })}>{MOD}+Enter</button></div></Row>
          </>}
          {tab === 'appearance' && <>
            <Row label={t('theme')}><Seg value={s.theme} options={[['system', t('themeSystem')], ['light', t('themeLight')], ['dark', t('themeDark')]]} onChange={theme => set({ theme })} /></Row>
            <Row label={t('fontSize')}><Seg value={s.size} options={[['s', t('sizeS')], ['m', t('sizeM')], ['l', t('sizeL')]]} onChange={size => set({ size })} /></Row>
            <Row label={t('width')}><Seg value={s.width} options={[['narrow', t('wNarrow')], ['normal', t('wNormal')], ['wide', t('wWide')]]} onChange={width => set({ width })} /></Row>
          </>}
          {tab === 'chat' && <>
            <Row label={t('showScore')} hint={t('showScoreD')}><Switch on={s.showScore} label={t('showScore')} onChange={showScore => set({ showScore })} /></Row>
            <Row label={t('showPanel')} hint={t('showPanelD')}><Switch on={s.showPanel} label={t('showPanel')} onChange={showPanel => set({ showPanel })} /></Row>
            <Row label={t('precOpen')}><Seg value={s.precOpen} options={[[1, '1'], [2, '2'], [3, '3'], [5, '5']]} onChange={precOpen => set({ precOpen })} /></Row>
          </>}
          {tab === 'data' && <>
            <Row label={t('exportAll')} hint={t('exportD')}><div className="flex gap-2"><button className="chip" disabled={!nChats} onClick={onExport}>JSON</button><button className="chip" disabled={!nChats} onClick={onExportMd}>Markdown</button></div></Row>
            <Row label={t('clearKey')} hint={t('clearKeyD')}><button className="chip" onClick={onClearKey}>{t('clearKey')}</button></Row>
            <Row label={t('clearChats')} hint={t('clearChatsD')}>{sure
              ? <div className="flex gap-2"><button className="chip" onClick={() => setSure(false)}>{t('cancel')}</button><button className="chip !border-err !text-err" onClick={() => { onClearChats(); setSure(false) }}>{t('delYes')}</button></div>
              : <button className="chip !text-err" disabled={!nChats} onClick={() => setSure(true)}><Icon n="trash" s={14} />{t('clearChats')}</button>}</Row>
          </>}
          {tab === 'shortcuts' && <div className="mt-1">{sc.map(([a, b]) => <div key={a} className="flex items-center justify-between border-b border-line py-3 text-[0.9375rem] last:border-b-0"><span>{a}</span><span className="flex gap-1">{b.split('+').map(k => <kbd key={k}>{k}</kbd>)}</span></div>)}</div>}
          {tab === 'about' && <div className="mt-3 max-w-[34rem] text-[0.9375rem] leading-relaxed text-ink2"><p className="mt-0">{t('aboutText')}</p><p className="text-[0.8125rem] text-ink3">{t('version')} 0.3 · <a href="https://github.com/kevinkexu/rebuttal-dojo" target="_blank" rel="noopener noreferrer">GitHub</a> · <a href="https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo" target="_blank" rel="noopener noreferrer">Dataset</a></p></div>}
        </div>
      </div>
    </div>
  )
}
