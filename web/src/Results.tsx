import type React from 'react'
import { useEffect, useMemo, useState } from 'react'
import { useI } from './i18n'
import { Icon, Sk, nice, shorten, venueY } from './ui'

export type Turn = {
  id: string; review: string; draft: string; hasDraft: boolean; label: string; followUp: boolean
  concerns: any[]; spans: number[][]; precs: any[][]; panel: any; ac: any; rubric: any; diag?: any; gaps: any[] | null
  step: number; lat: number; total: number; done: boolean; err: string
}
export const newTurn = (p: Partial<Turn>): Turn => ({ id: '', review: '', draft: '', hasDraft: false, label: '', followUp: false, concerns: [], spans: [], precs: [], panel: null, ac: null, rubric: null, gaps: null, step: 0, lat: 0, total: 0, done: false, err: '', ...p })

const STEPS = ['s1', 's2', 's3', 's4']
const ST: Record<string, string> = { resolved: 'r', partial: 'a', unresolved: 'k' }

function status(u: any, t: (k: string) => string): [string, string] {
  const c = u.score_change
  if (c === 'raised') return ['raised', t('stRaised')]
  if (c === 'unchanged') return ['kept', t('stKept')]
  if (c === 'lowered') return ['lowered', t('stLowered')]
  return ['none', t('stUnknown')]
}

type Thread = { reviewer: string; day: string; rating: string; review: [string, string][]; scores: [string, string][]; discussion: { who: string; day: string; text: string }[]; url: string } | { error: string }
const TH = new Map<string, Promise<Thread>>()
const loadThread = (uid: string) => { if (!TH.has(uid)) TH.set(uid, fetch('/api/thread?uid=' + encodeURIComponent(uid)).then(r => r.json()).catch(() => ({ error: 'net' }))); return TH.get(uid)! }
function useThread(uid: string, on: boolean) {
  const [d, setD] = useState<Thread | null>(null)
  useEffect(() => { if (on && !d) loadThread(uid).then(setD) }, [on, uid])
  return d
}

function Disc({ open, children }: { open: boolean; children: React.ReactNode }) {
  const [ever, setEver] = useState(open)
  useEffect(() => { if (open) setEver(true) }, [open])
  return <div className="disc" data-open={open}><div>{ever && children}</div></div>
}

// thread text carries markdown marks; show it as plain prose
const plain = (s: string) => s.replace(/\*{2,3}|__|^#{1,6}\s*/gm, '').replace(/(^|\s)\*(\S[^*\n]*?)\*(?=\s|$|[.,;:?!])/g, '$1$2').replace(/\n{3,}/g, '\n\n')

const chev = (o: boolean, s = 12) => <Icon n="chevron-down" s={s} style={{ transform: o ? 'rotate(180deg)' : 'none', flex: 'none', transition: 'transform .2s' }} />

function Prec({ u, j, ci, flash }: any) {
  const { t } = useI()
  const [src, setSrc] = useState(false), [openR, setOpenR] = useState(false), [openD, setOpenD] = useState(false)
  const d = useThread(u.uid, openR || openD)
  const [st, label] = status(u, t)
  const strats: string[] = (u.strategies || []).slice(0, 3).map(nice)
  const ok = d && !('error' in d) ? d : null
  const fail = !!d && 'error' in d
  const loading = (openR || openD) && !d
  return (
    <article id={`p-${ci}-${j}`} className={`prec ${flash ? 'flash' : ''}`}>
      <div className="prec-top">
        <span className={`prec-st ${st}`}>{label}</span>
        <span className="prec-v">{venueY(u)}</span>
        <span className="flex-1" />
        <button className="prec-more" aria-expanded={src} onClick={() => setSrc(!src)}>{src ? t('hideSource') : t('viewSource')}{chev(src)}</button>
      </div>
      <p className="prec-q">{u.concern}</p>
      <p className="prec-a">{u.response}</p>
      <Disc open={src}>
        <div className="prec-src">
          {strats.length > 0 && <div className="mb-2 flex flex-wrap items-center gap-1.5">{strats.map((x: string) => <span key={x} className="pill">{x}</span>)}</div>}
          <div className="flex flex-wrap items-center gap-2">
            <button className="chip" aria-expanded={openR} onClick={() => setOpenR(!openR)}>{openR ? t('hideReview') : t('viewReview')}{chev(openR)}</button>
            <button className="chip" aria-expanded={openD} onClick={() => setOpenD(!openD)}>{openD ? t('hideThread') : t('viewThread')}{chev(openD)}</button>
            <a className="chip no-underline" href={`https://openreview.net/forum?id=${encodeURIComponent(u.paper)}`} target="_blank" rel="noopener">{t('openreview')}<Icon n="external" s={12} /></a>
          </div>
          <Disc open={openR}>
            <div className="prec-full scroll">
              {loading && <Sk n={3} />}
              {fail && <p className="m-0">{t('loadFail')}</p>}
              {ok && <>
                <div className="prec-sc">{[...(ok.rating ? [[t('finalRating'), ok.rating]] : []), ...ok.scores.filter(x => !/^(recommendation|rating|overall.*|score|code of .*|flag for ethics.*|details of ethics.*)$/i.test(x[0]))].map(([k, v]) => <span key={k}>{k}: <b>{v}</b></span>)}</div>
                {ok.review.map(([k, v]) => <div key={k} className="mt-3"><div className="prec-fk">{k}</div><div className="prec-ft">{plain(v)}</div></div>)}
              </>}
            </div>
          </Disc>
          <Disc open={openD}>
            <div className="prec-full scroll">
              {loading && <Sk n={3} />}
              {fail && <p className="m-0">{t('loadFail')}</p>}
              {ok && (ok.discussion.length ? ok.discussion.map((m, i) => <div key={i} className={`prec-msg ${m.who}`}><div className="prec-fk">{t('who_' + m.who)} · {m.day}</div><div className="prec-ft">{plain(m.text)}</div></div>) : <p className="m-0">{t('noThread')}</p>)}
            </div>
          </Disc>
        </div>
      </Disc>
    </article>
  )
}

// One card for the draft against the review: a row per concern with its mark, and under an open concern what is still missing.
function Check({ d, gaps, names, done, active, onPick, onRef }: { d: any; gaps: any[] | null; names: string[]; done: boolean; active: number; onPick: (i: number) => void; onRef: (ci: number, pi: number) => void }) {
  const { t: tt } = useI()
  const [open, setOpen] = useState<number | null>(null)
  if (!d) return <div className="glass pane rise"><h2 className="h">{tt('diag')}</h2><div className="mt-3">{done ? <p className="m-0 text-[0.875rem]">{tt('dFailed')}</p> : <Sk n={3} />}</div></div>
  const n = d.checks.length, r = d.checks.filter((c: any) => c.status === 'resolved').length
  const substance = d.pairwise.courtesy >= 0.75, prev = d.pairwise.previous
  const vs = prev == null ? null : prev >= 0.75 ? 'better' : prev <= 0.25 ? 'worse' : 'even'
  // saved chats from before gaps carried their concern index fall back to the first case they cite
  const of = (g: any) => g.concern >= 0 ? g.concern : g.refs[0]?.[0] ?? -1
  const loose = (gaps || []).filter(g => !d.checks.some((c: any) => c.concern === of(g)))
  const gapLine = (g: any, k: number) => (
    <div key={k} className="gap">
      <p>{g.gap}</p>
      {g.refs.length > 0 && <div className="flex flex-wrap gap-1.5">{g.refs.map(([ci, pi]: number[]) => <button key={ci + '-' + pi} onClick={() => onRef(ci, pi)} className="pill">{tt('refN', { n: pi + 1 })}</button>)}</div>}
    </div>)
  return (
    <div className="glass pane rise">
      <div className="head-row">
        <h2 className="h">{tt('diag')}</h2>
        <div className="flex flex-wrap items-center gap-1.5">
          {vs && <span className={`pill ${vs === 'better' ? 'r' : vs === 'worse' ? 'k' : ''}`}>{tt('vs_' + vs)}</span>}
          <span className={`pill ${substance ? 'r' : 'k'}`}>{tt(substance ? 'dHasSubst' : 'dNoSubst')}</span>
          {d.prior && <span className="pill a" title={tt('band_' + d.prior.band)}>{tt('dRate', { p: Math.round(d.prior.rate * 100) })}</span>}
        </div>
      </div>
      <div className="diag-score">
        <b className="num">{tt('dCoverMain', { r, n })}</b>
        <div className="diag-bar">{d.checks.map((c: any) => <i key={c.concern} className={c.status} />)}</div>
      </div>
      <ul className="diag-list">
        {d.checks.map((c: any) => {
          const mine = (gaps || []).filter(g => of(g) === c.concern), isOpen = open === c.concern
          return (
            <li key={c.concern} data-on={active === c.concern}>
              <button aria-expanded={isOpen} onClick={() => { setOpen(isOpen ? null : c.concern); onPick(c.concern) }}>
                <span className={'pill ' + ST[c.status]}>{tt('st_' + c.status)}</span>
                <span className="min-w-0 flex-1 truncate">{names[c.concern] && <b className="mr-2 font-semibold">{names[c.concern]}</b>}{isOpen ? null : d.concerns[c.concern]}</span>
                {chev(isOpen, 13)}
              </button>
              <Disc open={isOpen}><div className="diag-detail">
                <p>{d.concerns[c.concern]}</p>
                {c.status !== 'resolved' && c.flags.length > 0 && <div className="mb-2 flex flex-wrap gap-1.5">{c.flags.map((f: string) => <span key={f} className="pill k">{tt('f_' + f)}</span>)}</div>}
                {c.quote ? <blockquote title={tt('dQuote')}>{c.quote}</blockquote> : c.status === 'unresolved' ? <p>{tt('dNoQuote')}</p> : null}
              </div></Disc>
              {mine.map(gapLine)}
              {!gaps && !done && c.status !== 'resolved' && <div className="gap"><Sk n={1} /></div>}
            </li>)
        })}
      </ul>
      {loose.map(gapLine)}
    </div>
  )
}

export function TurnView({ t, onRetry, onEdit, onFixKey, split, editor, versions }: { t: Turn; onRetry: () => void; onEdit?: () => void; onFixKey?: () => void; split?: boolean; editor?: React.ReactNode; versions?: React.ReactNode }) {
  const { t: tt, s: S } = useI()
  const [active, setActive] = useState(0)
  const [more, setMore] = useState(false)
  const [flash, setFlash] = useState('')
  const [draftOpen, setDraftOpen] = useState(false)
  const [openQ, setOpenQ] = useState<Record<string, boolean>>({})
  const [panelOpen, setPanelOpen] = useState(false)
  useEffect(() => { if (t.concerns.length && active >= t.concerns.length) setActive(0) }, [t.concerns.length])
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement; if (el.matches('textarea,input,select') || e.metaKey || e.ctrlKey) return
      if (/^[1-9]$/.test(e.key) && +e.key <= t.concerns.length && (split || !t.followUp)) setActive(+e.key - 1)
    }
    document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h)
  }, [t.concerns.length, t.followUp, split])

  const nodes = useMemo(() => {
    const txt = t.review, out: any[] = []; let last = 0
    t.spans.forEach(([a, b, i], k) => { out.push(txt.slice(last, a)); out.push(<mark key={'m' + k} className={'rv' + (i === active ? ' on' : '')} onClick={() => setActive(i)}>{txt.slice(a, b)}</mark>); last = b })
    out.push(txt.slice(last)); return out
  }, [t.review, t.spans, active])

  const vals = t.panel ? Object.values(t.panel).filter((x: any) => x.prob != null).map((x: any) => x.prob as number) : []
  const hold = vals.filter(p => p < 0.5).length
  const ps = t.precs[active], c = t.concerns[active]
  const seen: Record<string, number> = {}; const tot: Record<string, number> = {}; t.concerns.forEach((cc: any) => { tot[cc.label] = (tot[cc.label] || 0) + 1 })
  const names: string[] = t.concerns.map((cc: any) => tot[cc.label] > 1 ? cc.label + ' ' + String.fromCharCode(65 + (seen[cc.label] = (seen[cc.label] ?? -1) + 1)) : cc.label)
  const raisedN = (i: number) => (t.precs[i] || []).filter((p: any) => p.score_change === 'raised').length

  const jump = (ci: number, pi: number) => {
    setActive(ci); if (pi >= S.precOpen) setMore(true)
    setTimeout(() => { const el = document.getElementById(`p-${ci}-${pi}`); if (el) { const box = el.closest('.split-scroll')
      // scroll the results panel only: scrollIntoView would also shift the page and cut off what sits on top
      if (box) box.scrollBy({ top: el.getBoundingClientRect().top - box.getBoundingClientRect().top - Math.max(12, (box.clientHeight - el.offsetHeight) / 2), behavior: 'smooth' })
      else el.scrollIntoView({ block: 'center', behavior: 'smooth' })
      setFlash(`p-${ci}-${pi}`); setTimeout(() => setFlash(''), 1300) } }, pi >= S.precOpen ? 300 : 60)
  }
  const reviewText = <div className="whitespace-pre-wrap text-[0.9375rem] leading-[1.75]">{t.spans.length ? nodes : t.review}</div>

  const results = <>
    {!t.done && !t.err && <div className="flex" role="status"><span className="chip !cursor-default"><span className="spin text-acc" />{tt(STEPS[Math.min(t.step, STEPS.length - 1)])}</span></div>}

    {t.hasDraft && S.showScore && <Check d={t.diag} gaps={t.gaps} names={names} done={t.done} active={active} onPick={i => { setActive(i); setMore(false) }} onRef={jump} />}

    <div className="glass pane rise !pb-3">
      <h2 className="h">{tt('precedents')}</h2>
      {t.concerns.length > 1 && <div className="mt-3 mb-3.5 flex flex-wrap gap-2" role="tablist">
        {t.concerns.map((cc: any, i: number) => <button key={i} role="tab" aria-selected={i === active} title={cc.query} className={`chip ${i === active ? 'on' : ''}`} onClick={() => { setActive(i); setMore(false) }}>{names[i]}{t.precs[i] && raisedN(i) > 0 && <span className="up num">↑{raisedN(i)}</span>}</button>)}
      </div>}
      {c && ps ? <div className={t.concerns.length > 1 ? '' : 'mt-3'}>
        {ps.slice(0, more ? ps.length : S.precOpen).map((u: any, j: number) => <Prec key={u.uid} u={u} j={j} ci={active} flash={flash === `p-${active}-${j}`} />)}
        {ps.length > S.precOpen && <div className="border-t border-line pt-2"><button className="btn !px-0 !text-acc hover:!bg-transparent" onClick={() => setMore(!more)}>{more ? tt('showFewer') : tt('showMore', { n: ps.length - S.precOpen })}{chev(more)}</button></div>}
      </div> : t.err ? null : <div className="mt-2 pb-2"><Sk n={4} /></div>}
    </div>

    {S.showPanel && <div className="glass rise">
      <button className="panel-head" aria-expanded={panelOpen} onClick={() => setPanelOpen(!panelOpen)}>
        <span className="h">{tt('panel')}</span>
        <span className="flex-1" />
        {vals.length ? <span className={`pill ${hold ? 'k' : 'r'}`}>{tt(t.hasDraft ? 'stillHold' : 'hold', { h: hold, m: vals.length })}</span> : !t.done && !t.err && <span className="spin text-ink3" />}
        {chev(panelOpen, 14)}
      </button>
      <Disc open={panelOpen}><div className="px-[1.4rem] pb-4">
        {t.ac?.verdict && <div className="mb-3"><div className="meta-h text-[0.8125rem] font-semibold">{tt('metaReview')}</div><p className="mt-1 mb-0 text-[0.9375rem] leading-relaxed">{t.ac.verdict}</p></div>}
        {t.panel ? Object.entries(t.panel).map(([k, v]: any) => {
          const full = v.reaction || '', short = shorten(full, 190), can = short !== full.trim(), op = !!openQ[k]
          return <div key={k} className="border-t border-line py-3">
            <div className="flex items-center gap-2"><span className="text-[0.8125rem] font-semibold">{tt(k) === k ? k : tt(k)}</span><span className={`pill ${v.prob == null ? '' : v.prob < 0.5 ? 'k' : 'r'}`}>{v.prob == null ? tt('na') : v.prob < 0.5 ? tt('holds') : tt('softens')}</span></div>
            <p className="mt-1.5 mb-0 text-[0.875rem] leading-relaxed">{op ? full : short}{can && <button className="linkbtn ml-2 text-[0.75rem]" onClick={() => setOpenQ({ ...openQ, [k]: !op })}>{op ? tt('less') : tt('more')}</button>}</p>
          </div>
        }) : <Sk n={2} />}
      </div></Disc>
    </div>}

    {t.err && <div className="glass flex items-center gap-3 px-5 py-3.5 text-[0.875rem] text-err"><Icon n="warning" s={16} /><span className="flex-1">{t.err}{/40[13]/.test(t.err) && <span className="mt-1 block text-[0.8125rem] text-ink2">{tt('keyHint')}</span>}</span>{/40[13]/.test(t.err) && onFixKey && <button className="chip shrink-0" onClick={onFixKey}>{tt('addKey')}</button>}<button className="linkbtn" onClick={onRetry}>{tt('retry')}</button></div>}
  </>

  // wide screens: the review and the draft stay on the left while the results scroll on the right
  if (split) return (
    <div className="split">
      <div className="split-l">
        <div className="glass pane rise split-review">
          <div className="pb-2.5"><h2 className="h">{tt('reviewLabel')}</h2></div>
          <div className="scroll min-h-0 overflow-y-auto">{reviewText}</div>
        </div>
        {editor}
      </div>
      <div className="split-mid" aria-hidden="true"><span><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6" /></svg></span></div>
      <div className="split-r">
        {versions && <div className="split-tabs">{versions}</div>}
        <div className="split-scroll scroll"><div className="space-y-4">{results}</div></div>
      </div>
    </div>
  )

  return (
    <div className="space-y-4">
      {/* the user's turn */}
      <div className="flex justify-end">
        <div className="glass rise w-full max-w-[90%] px-5 py-4">
          {t.followUp
            ? <><div className="lbl mb-2">{tt('revisedDraft')}</div><div className="scroll max-h-56 overflow-y-auto whitespace-pre-wrap text-[0.9375rem] leading-[1.7]">{t.draft}</div>{onEdit && <button className="linkbtn mt-2 text-[0.8125rem]" onClick={onEdit}>{tt('editRerun')}</button>}</>
            : <>
              {reviewText}
              {t.hasDraft && <div className="mt-3 border-t border-line pt-2.5">
                <button className="prec-more" aria-expanded={draftOpen} onClick={() => setDraftOpen(!draftOpen)}>{tt('draftReply')}{chev(draftOpen)}</button>
                {draftOpen && <div className="scroll rise mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap text-[0.875rem] leading-[1.7]">{t.draft}</div>}
                {draftOpen && onEdit && <button className="linkbtn mt-2 text-[0.8125rem]" onClick={onEdit}>{tt('editRerun')}</button>}
              </div>}
            </>}
        </div>
      </div>

      {/* the assistant's turn */}
      {results}
    </div>
  )
}
