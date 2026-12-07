import type React from 'react'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { PopoverTrigger } from '@ui-sdk/react/popover'
import { GlassPopover, GlassPopoverContent } from './components/liquid-glass/glass-popover'
import { useI } from './i18n'
import { Icon, LS, post } from './ui'

export type Sel = { id: string; spec: any; label: string }
type Item = { id: string; name: string; sub: string; group: string; up: boolean; spec: any }

const QUICK: [string, string][] = [['OpenAI', 'https://api.openai.com/v1'], ['OpenRouter', 'https://openrouter.ai/api/v1'], ['vLLM', 'http://localhost:8000/v1'], ['SGLang', 'http://localhost:30000/v1'], ['Ollama', 'http://localhost:11434/v1']]
const provider = (m: string) => (m.includes('/') ? m.split('/')[0] : 'Models')
const MAX_SHOWN = 60

export function ModelPicker({ status, sel, setSel, open, setOpen, openConnect }: { status: any; sel: Sel; setSel: (s: Sel) => void; open: boolean; setOpen: (o: boolean) => void; openConnect?: boolean }) {
  const { t } = useI()
  const [q, setQ] = useState('')
  const [cur, setCur] = useState(0)
  const [view, setView] = useState<'list' | 'connect'>('list')
  const [fav, setFav] = useState<string[]>(() => LS.get('rd.fav') || [])
  const [recent, setRecent] = useState<string[]>(() => LS.get('rd.recent') || [])
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({})
  const [ep, setEp] = useState<any>(() => { const e = LS.get('rd.ep') || {}; return { base_url: e.base_url || '', models: e.models || [], remember: !!e.remember, api_key: e.remember ? localStorage.getItem('rd.key') || '' : '' } })
  const [msg, setMsg] = useState<{ m: string; c: string }>({ m: '', c: '' })
  const [busy, setBusy] = useState(false)
  const [showKey, setShowKey] = useState(false)
  const inp = useRef<HTMLInputElement>(null)
  const [listMax, setListMax] = useState('20rem')
  useLayoutEffect(() => {
    if (!open) return
    const tr = document.querySelector('[data-model-trigger]') as HTMLElement | null; if (!tr) return
    const r = tr.getBoundingClientRect(), rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16
    const room = Math.max(r.top, window.innerHeight - r.bottom) - 24 - rem * 9
    setListMax(Math.max(rem * 9, Math.min(rem * 24, room)) + 'px')
  }, [open, view])

  useEffect(() => { if (open) { setQ(''); setCur(0); setView(openConnect ? 'connect' : 'list'); setTimeout(() => inp.current?.focus(), 60) } }, [open])

  const items: Item[] = useMemo(() => {
    const out: Item[] = []
    status?.presets?.forEach((p: any) => out.push({ id: 'p:' + p.name, name: p.name, sub: p.up ? '' : p.note || t('notRunning'), group: p.group, up: p.up, spec: { preset: p.name } }))
    status?.server?.models?.forEach((m: string) => out.push({ id: 's:' + m, name: m, sub: '', group: 'Server endpoint', up: true, spec: { server_model: m } }))
    ep.models.forEach((m: string) => out.push({ id: 'e:' + m, name: m, sub: '', group: ep.base_url.replace(/^https?:\/\//, '').replace(/\/v1.*$/, ''), up: true, spec: { conn: { base_url: ep.base_url, api_key: ep.api_key || '', model: m, extra: '' } } }))
    return out
  }, [status, ep, t])
  const byId = useMemo(() => Object.fromEntries(items.map(i => [i.id, i])), [items])

  const ql = q.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const match = (i: Item) => ql.every(x => (i.name + ' ' + i.group).toLowerCase().includes(x))

  type Row = { kind: 'item'; item: Item } | { kind: 'head'; title: string; count?: number; toggle?: string; open?: boolean } | { kind: 'custom'; name: string } | { kind: 'more'; n: number }
  const rows: Row[] = useMemo(() => {
    const r: Row[] = []
    if (ql.length) {
      const hit = items.filter(match)
      hit.slice(0, MAX_SHOWN).forEach(item => r.push({ kind: 'item', item }))
      if (hit.length > MAX_SHOWN) r.push({ kind: 'more', n: hit.length - MAX_SHOWN })
      if (ep.base_url && q.trim() && !items.some(i => i.name.toLowerCase() === q.trim().toLowerCase())) r.push({ kind: 'custom', name: q.trim() })
      return r
    }
    const rec = recent.map(id => byId[id]).filter(Boolean).slice(0, 4)
    const fv = fav.map(id => byId[id]).filter(Boolean)
    if (rec.length) { r.push({ kind: 'head', title: t('recent') }); rec.forEach(item => r.push({ kind: 'item', item })) }
    if (fv.length) { r.push({ kind: 'head', title: t('starred') }); fv.forEach(item => r.push({ kind: 'item', item })) }
    const groups: Record<string, Item[]> = {}
    items.forEach(i => { if (i.id.startsWith('e:')) return; (groups[i.group] = groups[i.group] || []).push(i) })
    Object.entries(groups).forEach(([g, list]) => { r.push({ kind: 'head', title: g }); list.forEach(item => r.push({ kind: 'item', item })) })
    const eps = items.filter(i => i.id.startsWith('e:'))
    if (eps.length) {
      const pg: Record<string, Item[]> = {}
      eps.forEach(i => (pg[provider(i.name)] = pg[provider(i.name)] || []).push(i))
      const many = Object.keys(pg).length > 1
      r.push({ kind: 'head', title: eps[0].group })
      Object.entries(pg).forEach(([p, list]) => {
        if (!many) { list.slice(0, MAX_SHOWN).forEach(item => r.push({ kind: 'item', item })); if (list.length > MAX_SHOWN) r.push({ kind: 'more', n: list.length - MAX_SHOWN }); return }
        const o = !!openGroups[p]
        r.push({ kind: 'head', title: p, count: list.length, toggle: p, open: o })
        if (o) list.slice(0, MAX_SHOWN).forEach(item => r.push({ kind: 'item', item }))
      })
    }
    return r
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, q, recent, fav, ep.base_url, openGroups, byId, t])
  const nav = rows.map((x, i) => ({ x, i })).filter(({ x }) => x.kind === 'item' || x.kind === 'custom')
  useEffect(() => { setCur(0) }, [q, view])

  const choose = (item: Item) => {
    if (!item.up) return
    setSel({ id: item.id, spec: item.spec, label: item.name })
    const rc = [item.id, ...recent.filter(x => x !== item.id)].slice(0, 6); setRecent(rc); LS.set('rd.recent', rc)
    LS.set('rd.sel', { id: item.id, label: item.name, spec: item.spec.conn ? null : item.spec })
    setOpen(false)
  }
  const chooseCustom = (name: string) => choose({ id: 'e:' + name, name, sub: '', group: ep.base_url, up: true, spec: { conn: { base_url: ep.base_url, api_key: ep.api_key || '', model: name, extra: '' } } })
  const toggleFav = (id: string) => { const f = fav.includes(id) ? fav.filter(x => x !== id) : [id, ...fav]; setFav(f); LS.set('rd.fav', f) }

  const onKey = (e: React.KeyboardEvent) => {
    if (view !== 'list') return
    if (e.key === 'ArrowDown') { e.preventDefault(); setCur(c => Math.min(nav.length - 1, c + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setCur(c => Math.max(0, c - 1)) }
    else if (e.key === 'Enter') { e.preventDefault(); const x = nav[cur]; if (!x) return; if (x.x.kind === 'item') choose(x.x.item); else if (x.x.kind === 'custom') chooseCustom(x.x.name) }
  }
  useEffect(() => {
    const el = document.querySelector('[data-cur="1"]') as HTMLElement | null, box = el?.parentElement; if (!el || !box) return
    if (el.offsetTop < box.scrollTop) box.scrollTop = el.offsetTop - 8
    else if (el.offsetTop + el.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = el.offsetTop + el.offsetHeight - box.clientHeight + 8
  }, [cur, rows])

  const saveEp = (e2: any) => { setEp(e2); if (sel.id.startsWith('e:') && sel.spec?.conn) setSel({ ...sel, spec: { conn: { ...sel.spec.conn, base_url: e2.base_url, api_key: e2.api_key || '' } } }); LS.set('rd.ep', { base_url: e2.base_url, models: e2.models, remember: e2.remember }); if (e2.remember) localStorage.setItem('rd.key', e2.api_key || ''); else localStorage.removeItem('rd.key') }
  const back = () => { setView('list'); setMsg({ m: '', c: '' }); setQ(''); setTimeout(() => inp.current?.focus(), 50) }
  const connect = async () => {
    const base = ep.base_url.trim(); if (!base) return setMsg({ m: t('needUrl'), c: 'bad' })
    setBusy(true); setMsg({ m: '', c: '' })
    try {
      const d = await post('/api/models', { base_url: base, api_key: ep.api_key })
      if (!d.models?.length) { saveEp({ ...ep, base_url: base, models: [] }); setMsg({ m: d.error || t('noList'), c: 'bad' }) }
      else { saveEp({ ...ep, base_url: base, models: d.models }); const needsKey = /openai.com|openrouter.ai/.test(base) && !ep.api_key; setMsg({ m: needsKey ? t('keyWarn') : t('found', { n: d.models.length }), c: needsKey ? 'bad' : 'ok' }); if (!needsKey) setTimeout(back, 650) }
    } catch (e: any) { setMsg({ m: t('unreachable', { e: e.message || String(e) }), c: 'bad' }) }
    setBusy(false)
  }
  const useManual = () => { const base = ep.base_url.trim(); if (!base) return setMsg({ m: t('needUrl'), c: 'bad' }); saveEp({ ...ep, base_url: base }); back() }

  let navIdx = -1
  return (
    <GlassPopover open={open} onOpenChange={setOpen}>
      <PopoverTrigger className="chip" aria-label={t('model')} data-model-trigger="">
        <span className="max-w-[min(14rem,38vw)] truncate">{sel.label}</span><Icon n="chevron-down" s={14} style={{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform .2s' }} />
      </PopoverTrigger>
      <GlassPopoverContent className="w-[min(25rem,calc(100vw-1.5rem))] glass-strong p-0" over="edge" side="top" align="end" sideOffset={10}>
        {view === 'list' ? <div onKeyDown={onKey} className="text-ink">
          <div className="flex items-center gap-2.5 border-b border-line px-4 py-3">
            <Icon n="search" s={16} className="text-ink3" />
            <input ref={inp} value={q} onChange={e => setQ(e.target.value)} placeholder={items.length > 12 ? t('searchN', { n: items.length }) : t('searchModels')} className="min-w-0 flex-1 bg-transparent text-[0.9375rem] text-ink outline-none placeholder:text-ink3" spellCheck={false} />
            <kbd>Esc</kbd>
          </div>
          <div className="scroll relative overflow-y-auto p-2" style={{ maxHeight: listMax }}>
            {rows.map((x, k) => {
              if (x.kind === 'head') return x.toggle
                ? <button key={'h' + k} className="row-m !py-1.5 text-ink2" onClick={() => setOpenGroups({ ...openGroups, [x.toggle!]: !x.open })}><Icon n="chevron-down" s={12} style={{ transform: x.open ? 'none' : 'rotate(-90deg)', transition: 'transform .15s' }} /><span className="flex-1 truncate">{x.title}</span><span className="num text-[0.75rem] text-ink3">{x.count}</span></button>
                : <div key={'h' + k} className="lbl px-3 pt-3 pb-1">{x.title}</div>
              if (x.kind === 'more') return <div key={'m' + k} className="px-3 py-2 text-[0.75rem] text-ink3">{t('moreN', { n: x.n })}</div>
              navIdx++; const isCur = navIdx === cur
              if (x.kind === 'custom') return <button key="custom" data-cur={isCur ? 1 : 0} className={`row-m ${isCur ? 'cur' : ''}`} onClick={() => chooseCustom(x.name)}><Icon n="plug" s={15} className="text-ink3" /><span className="flex-1 truncate">{t('useAsId', { m: x.name })}</span></button>
              const it = x.item, on = sel.id === it.id, starred = fav.includes(it.id), mine = navIdx
              return (
                <div key={it.id + k} data-cur={isCur ? 1 : 0} className={`row-m group ${isCur ? 'cur' : ''} ${it.up ? '' : 'off'}`} onClick={() => choose(it)} onMouseMove={() => { if (mine !== cur) setCur(mine) }} role="option" aria-selected={on}>
                  <span className={`size-1.5 shrink-0 rounded-full ${it.up ? 'bg-rz' : 'ring-[1.5px] ring-ink3 ring-inset'}`} />
                  <span className="min-w-0 flex-1 truncate">{it.name}</span>
                  {it.sub && <span className="text-[0.7188rem] text-ink3">{it.sub}</span>}
                  {it.up && <button className={`shrink-0 rounded p-0.5 ${starred ? 'text-acc' : 'text-ink3 opacity-0 group-hover:opacity-100'}`} aria-label={starred ? t('unstar') : t('star')} onClick={e => { e.stopPropagation(); toggleFav(it.id) }}><Icon n="star" s={14} /></button>}
                  <span className={`w-4 shrink-0 text-acc ${on ? '' : 'invisible'}`}><Icon n="check" s={15} /></span>
                </div>)
            })}
            {!rows.some(r => r.kind === 'item' || r.kind === 'custom') && <div className="px-3 py-6 text-center text-[0.8125rem] text-ink3">{t('noModel')}</div>}
          </div>
          {status?.allow_custom && <div className="border-t border-line p-2"><button className="row-m text-ink2" onClick={() => { setView('connect'); setMsg({ m: '', c: '' }) }}><Icon n="plug" s={16} /><span className="flex-1">{ep.base_url ? t('changeEp') : t('connect')}</span><span className="mono max-w-[9rem] truncate text-[0.6875rem] text-ink3">{ep.base_url.replace(/^https?:\/\//, '')}</span></button></div>}
        </div> : <div className="fade-in scroll overflow-y-auto p-5 text-ink" style={{ maxHeight: `calc(${listMax} + 7rem)` }}>
          <div className="mb-1 flex items-center gap-2"><button className="hv grid size-8 place-items-center text-ink2" aria-label={t('back')} onClick={back}><Icon n="chevron-down" s={16} style={{ transform: 'rotate(90deg)' }} /></button><span className="text-[1rem] font-semibold">{t('epTitle')}</span></div>
          <p className="mt-0 mb-4 pl-10 text-[0.8125rem] leading-relaxed text-ink2">{t('epDesc')}</p>
          <div className="mb-4 flex flex-wrap gap-1.5">{QUICK.filter(([, u]) => !status?.hosts?.length || status.hosts.includes(new URL(u).host)).map(([n, u]) => <button key={n} className={`chip !py-1 !text-[0.75rem] ${ep.base_url === u ? 'on' : ''}`} onClick={() => setEp({ ...ep, base_url: u })}>{n}</button>)}</div>
          <label className="lbl mb-1.5 block" htmlFor="ep-url">{t('baseUrl')}</label>
          <input id="ep-url" className="txt" value={ep.base_url} onChange={e => setEp({ ...ep, base_url: e.target.value })} placeholder={status?.hosts?.length ? 'https://openrouter.ai/api/v1' : 'http://localhost:8000/v1'} spellCheck={false} onKeyDown={e => { if (e.key === 'Enter') connect() }} />
          <label className="lbl mt-4 mb-1.5 block" htmlFor="ep-key">{t('apiKey')}</label>
          <div className="relative"><input id="ep-key" className="txt !pr-16" type={showKey ? 'text' : 'password'} value={ep.api_key} onChange={e => setEp({ ...ep, api_key: e.target.value })} placeholder={t('apiKeyPh')} autoComplete="off" spellCheck={false} onKeyDown={e => { if (e.key === 'Enter') connect() }} />
            <button type="button" className="linkbtn absolute top-1/2 right-3 -translate-y-1/2 border-0 text-[0.75rem] !text-ink2" onClick={() => setShowKey(!showKey)}>{showKey ? t('hide') : t('show')}</button></div>
          <label className="mt-4 flex cursor-pointer items-center justify-between gap-3 text-[0.8125rem] text-ink2"><span>{t('remember')}</span>
            <button type="button" role="switch" aria-checked={ep.remember} className="switch" onClick={() => setEp({ ...ep, remember: !ep.remember })} /></label>
          <div className="sticky bottom-0 -mx-5 -mb-5 mt-4 px-5 pt-3 pb-4"><button className="pri h-11 w-full gap-2 text-[0.9375rem] font-medium" onClick={connect} disabled={busy}>{busy ? <><span className="spin" />{t('fetching')}</> : t('fetchModels')}</button>
          <div className="mt-3 flex min-h-[1.5rem] items-start justify-between gap-3 text-[0.8125rem]">
            <span className={`flex items-center gap-1.5 ${msg.c === 'bad' ? 'text-err' : 'text-rz'}`}>{msg.m && <Icon n={msg.c === 'bad' ? 'warning' : 'check'} s={14} />}{msg.m}</span>
            <button className="linkbtn shrink-0 border-0 text-[0.75rem] !text-ink2 underline" onClick={useManual}>{t('typeId')}</button>
          </div></div>
        </div>}
      </GlassPopoverContent>
    </GlassPopover>
  )
}
