import type React from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Lens } from './Lens'
import { Ctx, loadSettings, tr, type Settings } from './i18n'
import { ModelPicker, type Sel } from './ModelPicker'
import { TurnView, newTurn, type Turn } from './Results'
import { SettingsModal } from './Settings'
import { RowMenu } from './RowMenu'
import { KeyModal, loadKey, saveKey } from './KeyModal'
import { Icon, LS, Logo, post, uid } from './ui'

type Chat = { id: string; title: string; ts: number; turns: Turn[]; named?: boolean }

// placeholder until the model names the chat: the first words of the review
const firstWords = (review: string) => { const s = review.replace(/\s+/g, ' ').trim(); return s.length > 36 ? s.slice(0, 34).trim() + '…' : s || 'New chat' }
const askTitle = async (model: any, review: string, lang: string): Promise<string> => { try { return (await post('/api/title', { model, review, lang })).title || '' } catch { return '' } }
const day = (d: number) => new Date(d).setHours(0, 0, 0, 0)
const groupOf = (ts: number) => { const n = Math.round((day(Date.now()) - day(ts)) / 864e5); return n <= 0 ? 'today' : n === 1 ? 'yesterday' : n < 7 ? 'prev7' : 'older' }
const WIDTH = { narrow: '44rem', normal: '49rem', wide: '60rem' }

function AutoTA({ value, maxH, tref, ...p }: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { maxH: number; tref?: React.RefObject<HTMLTextAreaElement | null> }) {
  const r = useRef<HTMLTextAreaElement | null>(null)
  useEffect(() => { const e = r.current; if (!e) return; e.style.height = 'auto'; e.style.height = Math.min(e.scrollHeight + 2, maxH * (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16)) + 'px' }, [value, maxH])
  return <textarea ref={e => { r.current = e; if (tref) tref.current = e }} value={value} {...p} />
}
const download = (name: string, text: string, type: string) => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000) }

export default function App() {
  const [S, setS] = useState<Settings>(loadSettings)
  const set = useCallback((p: Partial<Settings>) => setS(s => { const n = { ...s, ...p }; LS.set('rd.settings', n); return n }), [])
  const t = useCallback((k: string, p?: Record<string, string | number>) => tr(S.lang, k, p), [S.lang])
  const ctx = useMemo(() => ({ t, s: S, set }), [t, S, set])

  const [cfg, setCfg] = useState<any>(null)
  const [status, setStatus] = useState<any>(null)
  const [sel, setSel] = useState<Sel>({ id: '', spec: null, label: '…' })
  const [pickOpen, setPickOpen] = useState(false)
  const [pickConnect, setPickConnect] = useState(false)
  const [ownKey, setOwnKey] = useState(loadKey)
  const [keyOpen, setKeyOpen] = useState(false)
  const [chats, setChats] = useState<Chat[]>(() => (LS.get('rd.chats') || []).filter((c: Chat) => c?.turns?.length))
  const [cur, setCur] = useState<string | null>(null)
  const box = LS.get('rd.box') || {}
  const [input, setInput] = useState<string>(box.input || '')
  const [draft, setDraft] = useState<string>(box.draft || '')
  const [draftOpen, setDraftOpen] = useState(!!box.draft)
  const [busy, setBusy] = useState(false)
  const [side, setSide] = useState(() => typeof window === 'undefined' || window.innerWidth >= 768)
  const [renaming, setRenaming] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [toast, setToast] = useState('')
  const [drag, setDrag] = useState(false)
  const [far, setFar] = useState(false)
  const [dock, setDock] = useState(150)
  const [pick, setPick] = useState<string | null>(null)   // which draft version the split view shows; null means the latest
  const [wide, setWide] = useState(false)
  const mainRo = useRef<ResizeObserver | null>(null)
  const mainRef = useCallback((e: HTMLElement | null) => { mainRo.current?.disconnect(); if (!e) return; mainRo.current = new ResizeObserver(() => setWide(e.offsetWidth >= 960)); mainRo.current.observe(e) }, [])
  const dockRo = useRef<ResizeObserver | null>(null)
  const dockRef = useCallback((e: HTMLDivElement | null) => { dockRo.current?.disconnect(); if (!e) return; dockRo.current = new ResizeObserver(() => setDock(e.offsetHeight)); dockRo.current.observe(e) }, [])
  const abort = useRef<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const taRef = useRef<HTMLTextAreaElement>(null)

  // theme, size, language
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => { document.documentElement.dataset.theme = S.theme === 'system' ? (mq.matches ? 'dark' : 'light') : S.theme }
    apply(); mq.addEventListener('change', apply); return () => mq.removeEventListener('change', apply)
  }, [S.theme])
  useEffect(() => { document.documentElement.dataset.size = S.size; document.documentElement.lang = S.lang === 'zh' ? 'zh-CN' : S.lang }, [S.size, S.lang])
  useEffect(() => { const k = setTimeout(() => LS.set('rd.chats', chats.slice(0, 40).map(c => ({ ...c, turns: c.turns.map(x => ({ ...x, err: x.done ? '' : x.err })) }))), 400); return () => clearTimeout(k) }, [chats])
  useEffect(() => { if (cur) return; const k = setTimeout(() => LS.set('rd.box', { input, draft }), 400); return () => clearTimeout(k) }, [input, draft, cur])
  useEffect(() => { if (!toast) return; const k = setTimeout(() => setToast(''), 2200); return () => clearTimeout(k) }, [toast])

  useEffect(() => { (async () => {
    setCfg(await (await fetch('/api/config')).json())
    const s = await (await fetch('/api/status')).json(); setStatus(s)
    const saved = LS.get('rd.sel'); const first = s.presets.find((p: any) => p.up) || s.presets[0]
    if (saved?.id?.startsWith('p:') && s.presets.some((p: any) => 'p:' + p.name === saved.id)) setSel({ id: saved.id, spec: saved.spec, label: saved.label })
    else if (saved?.id?.startsWith('s:') && s.server?.models?.includes(saved.label)) setSel({ id: saved.id, spec: saved.spec, label: saved.label })
    else if (saved?.id?.startsWith('e:')) { const e = LS.get('rd.ep') || {}; if (e.base_url) setSel({ id: saved.id, label: saved.label, spec: { conn: { base_url: e.base_url, api_key: e.remember ? localStorage.getItem('rd.key') || '' : '', model: saved.label, extra: '' } } }) }
    else if (first) setSel({ id: 'p:' + first.name, spec: { preset: first.name }, label: first.name })
    else if (s.server?.models?.length) setSel({ id: 's:' + s.server.models[0], spec: { server_model: s.server.models[0] }, label: s.server.models[0] })
    else setSel({ id: '', spec: null, label: t('chooseModel') })
  })() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const name = (id: string, title: string) => { if (title) setChats(cs => cs.map(c => c.id === id && !c.named ? { ...c, title, named: true } : c)) }
  const backfilled = useRef(false)
  useEffect(() => {
    if (backfilled.current || !sel.spec || !status || status.need_key) return   // titles of old chats are not billed to a visitor
    backfilled.current = true
    ;(async () => { for (const c of chats.filter(c => !c.named).slice(0, 20)) name(c.id, await askTitle(sel.spec, c.turns[0].review, S.lang)) })()
  }, [sel.spec, status]) // eslint-disable-line react-hooks/exhaustive-deps

  // on a public deployment a preset runs on the visitor's own key, which goes with each request
  const keyed = !!status?.need_key && !!sel.spec?.preset
  const spec = useMemo(() => keyed ? { ...sel.spec, api_key: ownKey } : sel.spec, [keyed, sel.spec, ownKey])
  const fixKey = () => { if (keyed) setKeyOpen(true); else { setPickConnect(true); setPickOpen(true) } }

  const chat = chats.find(c => c.id === cur) || null
  const turns = chat?.turns || []
  const followUp = turns.length > 0
  const shown = turns.find(x => x.id === pick) || turns[turns.length - 1] || null
  // in the split view the editor holds the draft of the version on screen
  useEffect(() => { if (shown) setInput(i => wide ? shown.draft : i === shown.draft ? '' : i) }, [wide, cur, shown?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const patchTurn = (cid: string, tid: string, p: Partial<Turn>) => setChats(cs => cs.map(c => c.id !== cid ? c : { ...c, turns: c.turns.map(x => x.id !== tid ? x : { ...x, ...p }) }))

  const run = useCallback(async (retry?: { cid: string; turn: Turn }) => {
    if (busy) return
    if (!sel.spec) { setPickOpen(true); return }
    if (keyed && !ownKey) { setKeyOpen(true); return }
    let cid: string, review: string, dr: string, fu: boolean
    if (retry) { cid = retry.cid; review = retry.turn.review; dr = retry.turn.draft; fu = retry.turn.followUp }
    else if (followUp) { cid = chat!.id; review = turns[0].review; dr = input.trim(); fu = true }
    else { review = input.trim(); dr = draft.trim(); fu = false; cid = uid() }
    if (!review || (fu && !dr)) return
    const turn = retry ? { ...retry.turn, err: '', done: false, step: 0 } : newTurn({ id: uid(), review, draft: dr, hasDraft: !!dr, label: sel.label, followUp: fu })
    if (retry) patchTurn(cid, turn.id, { err: '', done: false, step: 0 })
    else setChats(cs => cs.some(c => c.id === cid) ? cs.map(c => c.id === cid ? { ...c, ts: Date.now(), turns: [...c.turns, turn] } : c) : [{ id: cid, title: firstWords(review), ts: Date.now(), turns: [turn] }, ...cs])
    if (!retry && !fu) { backfilled.current = true; askTitle(spec, review, S.lang).then(ti => name(cid, ti)) }
    setCur(cid); setPick(null); setInput(wide ? dr : ''); setDraft(''); setDraftOpen(false); setBusy(true); LS.set('rd.box', {})
    setTimeout(() => document.getElementById('turn-' + turn.id)?.scrollIntoView({ block: 'start', behavior: 'smooth' }), 80)
    const up = (p: Partial<Turn>) => patchTurn(cid, turn.id, p)
    const ac = new AbortController(); abort.current = ac; let fin = false
    const list = chats.find(c => c.id === cid)?.turns || [], at = list.findIndex(x => x.id === turn.id)
    const previous = [...(at >= 0 ? list.slice(0, at) : list)].reverse().find(x => x.draft)?.draft   // the draft this one revises
    try {
      const resp = await fetch('/api/run', { method: 'POST', signal: ac.signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model: spec, review, draft: dr, previous }) })
      if (!resp.ok) throw new Error((await resp.json().catch(() => ({}))).error || 'HTTP ' + resp.status)
      const rd = resp.body!.getReader(), dec = new TextDecoder(); let buf = ''
      for (;;) {
        const { done, value } = await rd.read(); if (done) break
        buf += dec.decode(value, { stream: true }); let i
        while ((i = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line) continue
          const ev = JSON.parse(line)
          if (ev.type === 'concerns') { up({ concerns: ev.concerns, spans: ev.spans, step: 1 }) }
          else if (ev.type === 'precedents') up({ precs: ev.items, lat: ev.latency_ms, step: 2 })
          else if (ev.type === 'panel') up({ panel: ev.panel, step: 3 })
          else if (ev.type === 'ac') up({ ac: ev })
          else if (ev.type === 'rubric') up({ rubric: ev })
          else if (ev.type === 'diagnostic') up({ diag: ev })
          else if (ev.type === 'gaps') up({ gaps: ev.gaps })
          else if (ev.type === 'done') { fin = true; up({ step: 4, done: true, total: ev.timings.total }) }
          else if (ev.type === 'error') throw new Error(ev.message)
        }
      }
      if (!fin) throw new Error('The run ended early.')
    } catch (e: any) { up({ err: e.name === 'AbortError' ? t('stopped') : t('failed', { e: e.message || String(e) }) }) }
    setBusy(false); abort.current = null
  }, [busy, sel, spec, keyed, ownKey, followUp, chat, chats, turns, input, draft, t])

  const newChat = useCallback(() => { if (busy) abort.current?.abort(); setCur(null); const b = LS.get('rd.box') || {}; setInput(b.input || ''); setDraft(b.draft || ''); setDraftOpen(!!b.draft); if (window.innerWidth < 768) setSide(false); setTimeout(() => taRef.current?.focus(), 50) }, [busy])
  const del = (id: string) => { if (id === cur) newChat(); setChats(cs => cs.filter(c => c.id !== id)) }

  const chatMd = (c: Chat) => `# ${c.title}\n\n` + c.turns.map(x => {
    const L = [x.followUp ? `## ${t('revisedDraft')}\n\n${x.draft}` : `## ${t('reviewLabel')}\n\n${x.review}` + (x.draft ? `\n\n## ${t('draftReply')}\n\n${x.draft}` : '')]
    if (x.rubric) L.push(`**${t('score')}:** ${Math.round(x.rubric.prob * 100)}%`)
    if (x.diag) L.push(`**${t('diag')}**\n\n` + x.diag.checks.map((c: any) => `- ${x.diag.concerns[c.concern]}: ${t('st_' + c.status)}`).join('\n'))
    if (x.gaps?.length) L.push(x.gaps.map((g: any, i: number) => `${i + 1}. ${g.gap}`).join('\n'))
    if (x.ac?.verdict) L.push(`**${t('panel')}:** ${x.ac.verdict}`)
    return L.join('\n\n')
  }).join('\n\n---\n\n')
  const slug = (s: string) => s.replace(/[^\w一-鿿-]+/g, '_').slice(0, 40)

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const m = e.metaKey || e.ctrlKey, k = e.key.toLowerCase()
      if (m && k === 'k') { e.preventDefault(); setPickOpen(o => !o) }
      else if (m && k === 'b') { e.preventDefault(); setSide(x => !x) }
      else if (m && e.shiftKey && k === 'o') { e.preventDefault(); newChat() }
      else if (m && k === ',') { e.preventDefault(); setSettingsOpen(o => !o) }
    }
    document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h)
  }, [newChat])

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== 'Enter' || e.nativeEvent.isComposing) return
    const mod = e.metaKey || e.ctrlKey
    if (S.sendKey === 'enter' ? !e.shiftKey : mod) { e.preventDefault(); run() }
  }
  const readFile = async (f: File) => { if (!/\.(txt|md|text)$/i.test(f.name) && !f.type.startsWith('text/')) return; const txt = await f.text(); setInput(txt.slice(0, 20000)); taRef.current?.focus() }
  const canSend = !!input.trim() && !busy
  const q = query.trim().toLowerCase()
  const groups = useMemo(() => {
    const g: Record<string, Chat[]> = {}; [...chats].sort((a, b) => b.ts - a.ts).filter(c => !q || c.title.toLowerCase().includes(q) || c.turns[0]?.review.toLowerCase().includes(q)).forEach(c => (g[groupOf(c.ts)] = g[groupOf(c.ts)] || []).push(c))
    return ['today', 'yesterday', 'prev7', 'older'].filter(k => g[k]).map(k => [k, g[k]] as const)
  }, [chats, q])

  const sendBtn = busy
    ? <button className="pri size-10" aria-label={t('stop')} onClick={() => abort.current?.abort()}><Icon n="stop" s={16} /></button>
    : <button className="pri size-10" aria-label={t('send')} disabled={!canSend} onClick={() => run()}><Icon n="send" s={18} /></button>
  const modelBtn = <>
    {keyed && <button className="chip" onClick={() => setKeyOpen(true)}><span className={`size-1.5 shrink-0 rounded-full ${ownKey ? 'bg-rz' : 'ring-[1.5px] ring-ink3 ring-inset'}`} />{t('apiKey')}</button>}
    <ModelPicker status={status} sel={sel} setSel={setSel} open={pickOpen} setOpen={o => { setPickOpen(o); if (!o) setPickConnect(false) }} openConnect={pickConnect} />
  </>
  // wide empty state: the review and the draft side by side, the same places they keep after sending
  const pair = (
    <Lens className="composer rise w-full !rounded-[1.75rem] p-3" bezel={28} blur={16}>
      <div className="pair">
        <label><span className="lbl">{t('reviewLabel')}</span><textarea ref={taRef} autoFocus className="fld scroll" value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} placeholder={t('phReview')} spellCheck={false} /></label>
        <label><span className="lbl">{t('draftReply')}</span><textarea className="fld scroll" value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} /></label>
      </div>
      <div className="mt-2 flex items-center justify-end gap-2">{modelBtn}{sendBtn}</div>
    </Lens>
  )
  const editor = shown && (
    <Lens className="composer split-editor !rounded-[1.5rem] p-3" bezel={22} blur={16}>
      <div className="h px-2 pt-1 pb-1.5">{t('draftReply')}</div>
      <textarea ref={taRef} className="fld scroll min-h-0 flex-1" value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} aria-label={t('draftReply')} />
      <div className="mt-1.5 flex items-center justify-end gap-2">{modelBtn}{sendBtn}</div>
    </Lens>
  )
  const composer = (
    <Lens className="composer rise w-full !rounded-[1.75rem] p-3" bezel={28} blur={16}>
      <AutoTA tref={taRef} maxH={19} autoFocus className="fld" rows={followUp ? 1 : 3} value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey}
        placeholder={followUp ? t('phFollow') : t('phReview')} spellCheck={false} aria-label={followUp ? t('revisedDraft') : t('reviewLabel')} />
      {!followUp && draftOpen && <div className="rise mt-2 border-t border-line pt-2">
        <div className="lbl mb-1 px-2">{t('draftReply')}</div>
        <AutoTA maxH={13} className="fld" rows={2} value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={onKey} placeholder={t('draftPh')} spellCheck={false} />
      </div>}
      <div className="mt-1.5 flex flex-wrap items-center gap-2">
        {!followUp && <button className={`chip ${draftOpen ? 'on' : ''}`} onClick={() => setDraftOpen(!draftOpen)} aria-pressed={draftOpen}><Icon n="plus" s={15} />{t('draftReply')}</button>}
        <span className="flex-1" />
        {modelBtn}
        {sendBtn}
      </div>
    </Lens>
  )

  return (
    <Ctx.Provider value={ctx}>
      <div className="flex h-full" style={{ ['--cw' as any]: WIDTH[S.width] }}
        onDragOver={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setDrag(true) } }} onDragLeave={e => { if (e.currentTarget === e.target) setDrag(false) }}
        onDrop={e => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f) readFile(f) }}>
        <div className="aurora" aria-hidden><i /><i /><i /><i /><i /><i /><i /></div>
        <div className="scrim" data-open={side} onClick={() => setSide(false)} />
        <aside className="side" data-open={side} inert={!side}>
          <div className="in glass">
            <div className="flex items-center gap-2.5 px-3.5 pt-3.5 pb-2">
              <Logo s={32} />
              <span className="flex-1 text-[1.0625rem] font-bold tracking-tight">Rebuttal Dojo</span>
              <button className="hv grid size-9 place-items-center" aria-label={t('closeSide')} onClick={() => setSide(false)}><Icon n="sidebar" s={18} /></button>
            </div>
            <div className="px-2.5 pt-1"><button className="chip w-full !justify-center !py-2.5 !text-[0.875rem] !font-semibold" onClick={newChat}><Icon n="plus" s={16} />{t('newChat')}</button></div>
            {chats.length > 4 && <div className="relative mx-2.5 mt-2.5"><Icon n="search" s={15} className="pointer-events-none absolute top-1/2 left-3 z-10 -translate-y-1/2 text-ink3" /><input className="txt !rounded-full !py-1.5 !pl-9 !text-[0.8125rem]" placeholder={t('searchChats')} value={query} onChange={e => setQuery(e.target.value)} /></div>}
            <nav className="scroll mt-1 min-h-0 flex-1 overflow-y-auto px-2.5 pb-2" aria-label="Chat history">
              {groups.map(([g, list]) => <div key={g}>
                <div className="lbl px-3 pt-4 pb-1.5">{t(g)}</div>
                {list.map(c => (
                  <div key={c.id} className={`row-m group ${c.id === cur ? 'on' : ''}`} title={c.title} onClick={() => { if (busy) abort.current?.abort(); setCur(c.id); setPick(null); setInput(''); if (window.innerWidth < 768) setSide(false) }} onDoubleClick={() => setRenaming(c.id)}>
                    {renaming === c.id
                      ? <input autoFocus className="txt !py-0.5 !text-[0.8125rem]" defaultValue={c.title} onClick={e => e.stopPropagation()} onBlur={e => { setChats(cs => cs.map(x => x.id === c.id ? { ...x, title: e.target.value.trim() || x.title, named: true } : x)); setRenaming(null) }} onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') setRenaming(null) }} />
                      : <><span className="min-w-0 flex-1 truncate">{c.title}</span>
                          <RowMenu t={t} onRename={() => setRenaming(c.id)} onDelete={() => del(c.id)} /></>}
                  </div>))}
              </div>)}
              {chats.length > 0 && q && !groups.length && <p className="px-3 pt-4 text-[0.8125rem]">{t('noChats')}</p>}
            </nav>
            <div className="border-t border-line p-2.5"><button className="row-m" onClick={() => setSettingsOpen(true)}><Icon n="settings" s={18} />{t('settings')}</button></div>
          </div>
        </aside>

        <main ref={mainRef} className="relative z-[1] flex min-w-0 flex-1 flex-col">
          <div className="pointer-events-none absolute top-2.5 right-3 left-3 z-20 flex h-11 items-center gap-2">
            {!side && <Lens className="pointer-events-auto flex items-center gap-0.5 !rounded-full p-1" blur={5} bezel={16}>
              <button className="hv grid size-9 place-items-center" aria-label={t('openSide')} onClick={() => setSide(true)}><Icon n="sidebar" s={18} /></button>
              <button className="hv grid size-9 place-items-center" aria-label={t('newChat')} onClick={newChat}><Icon n="new-chat" s={18} /></button>
            </Lens>}
            {chat && !side && <Lens className="pointer-events-auto max-w-[60%] !rounded-full px-4 py-2 text-[0.875rem] font-semibold" blur={5} bezel={16}><div className="truncate">{chat.title}</div></Lens>}
            <span className="flex-1" />
            {chat && <button className="glass pointer-events-auto grid size-10 place-items-center !rounded-full" aria-label={t('exportChat')} title={t('exportChat')} onClick={() => { download(slug(chat.title) + '.md', chatMd(chat), 'text/markdown'); setToast('✓ ' + t('exportChat')) }}><Icon n="download" s={17} /></button>}
          </div>

          {!followUp ? (
            <div className="scroll flex flex-1 flex-col items-center justify-center overflow-y-auto px-4 pb-10">
              <div className="w-full" style={{ maxWidth: wide ? 'min(70rem, 100%)' : 'min(var(--cw), 100%)' }}>
                <h1 className="mt-0 mb-7 text-center text-[clamp(1.75rem,3vw,2.25rem)] leading-tight font-semibold tracking-tight text-balance">{t('greeting')}</h1>
                {wide ? pair : composer}
                {cfg?.examples?.length > 0 && <div className="mt-5 flex flex-wrap justify-center gap-2">{cfg.examples.map((e: any) => (
                  <button key={e.name} className="chip" onClick={() => { setInput(e.review); setDraft(e.draft || ''); setDraftOpen(!!e.draft); setTimeout(() => taRef.current?.focus(), 30) }}>{t('ex:' + e.name) === 'ex:' + e.name ? e.name : t('ex:' + e.name)}</button>))}</div>}
              </div>
            </div>
          ) : wide && shown ? (
            <div className="split-wrap">
              <div key={shown.id} className="contents"><TurnView split t={shown} editor={editor} onRetry={() => run({ cid: chat!.id, turn: shown })} onFixKey={fixKey}
                versions={turns.length > 1 ? <div className="flex flex-wrap gap-2" role="tablist">{turns.map((x, i) => <button key={x.id} role="tab" aria-selected={x.id === shown.id} className={`chip ${x.id === shown.id ? 'on' : ''}`} onClick={() => setPick(x.id)}>{t('draftN', { n: i + 1 })}</button>)}</div> : null} /></div>
            </div>
          ) : (
            <>
              <div ref={scroller} onScroll={e => { const el = e.currentTarget; setFar(el.scrollHeight - el.scrollTop - el.clientHeight > 500) }} className="scroll flex-1 overflow-y-auto px-4 pt-[4.5rem]" style={{ paddingBottom: dock + 16 }}>
                <div className="mx-auto space-y-10" style={{ maxWidth: 'var(--cw)' }}>
                  {turns.map(x => <div key={x.id} id={'turn-' + x.id} style={{ scrollMarginTop: 72 }}><TurnView t={x} onRetry={() => run({ cid: chat!.id, turn: x })} onFixKey={fixKey} onEdit={() => { setInput(x.draft); setTimeout(() => taRef.current?.focus(), 30) }} /></div>)}
                </div>
              </div>
              <div ref={dockRef} className="dock pointer-events-none absolute right-0 bottom-0 left-0 z-10 px-4 pb-2.5 [&>*]:pointer-events-auto">
                {far && <button className="chip pointer-events-auto !bg-(--g-strong) !absolute -top-11 left-1/2 -translate-x-1/2" onClick={() => scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })}><Icon n="chevron-down" s={14} />{t('scrollDown')}</button>}
                <div className="mx-auto" style={{ maxWidth: 'var(--cw)' }}>{composer}</div>
              </div>
            </>
          )}
          {drag && <div className="fade-in pointer-events-none absolute inset-3 z-30 grid place-items-center rounded-[1.5rem] border-2 border-dashed border-acc bg-accsoft text-[1rem] text-acc">.txt / .md</div>}
        </main>

        {settingsOpen && <SettingsModal nChats={chats.length} onClose={() => setSettingsOpen(false)}
          onExport={() => download('rebuttal-dojo-chats.json', JSON.stringify(chats, null, 1), 'application/json')}
          onExportMd={() => download('rebuttal-dojo-chats.md', chats.map(chatMd).join('\n\n\n'), 'text/markdown')}
          onClearChats={() => { newChat(); setChats([]); LS.set('rd.chats', []) }}
          onClearKey={() => { saveKey('', false); setOwnKey(''); localStorage.removeItem('rd.key'); const e = LS.get('rd.ep'); if (e) LS.set('rd.ep', { ...e, remember: false }); setToast('✓') }} />}
        {keyOpen && <KeyModal value={ownKey} onSave={setOwnKey} onClose={() => setKeyOpen(false)} />}
        {toast && <div className="toast glass-strong px-4 py-2 text-[0.875rem] font-medium" role="status">{toast}</div>}
      </div>
    </Ctx.Provider>
  )
}
