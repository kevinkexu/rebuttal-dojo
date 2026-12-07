import type { CSSProperties } from 'react'

export const Icon = ({ n, s = 18, className = '', style }: { n: string; s?: number; className?: string; style?: CSSProperties }) => (
  <span aria-hidden className={'ic ' + className} style={{ width: s / 16 + 'rem', height: s / 16 + 'rem', ['--m' as any]: `url(/icons/${n}.png)`, ...style }} />
)

export const Pencil = ({ s = 16 }: { s?: number }) => <svg aria-hidden width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Z" /><path d="m13.5 6.5 4 4" /></svg>
export const pad = (n: number) => String(n).padStart(2, '0')
export const nice = (s: string) => { s = String(s).replace(/_/g, ' '); return s.charAt(0).toUpperCase() + s.slice(1) }
export const venueY = (u: any) => (({ iclr: 'ICLR', icml: 'ICML', neurips: 'NeurIPS' } as any)[u.conf] || String(u.conf).toUpperCase()) + ' ' + u.year
export const LS = {
  get: (k: string) => { try { return JSON.parse(localStorage.getItem(k) || 'null') } catch { return null } },
  set: (k: string, v: any) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* quota */ } },
}
export const post = async (url: string, body: any) => (await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json()
export function shorten(s: string, n: number) {
  s = (s || '').trim(); if (s.length <= n) return s
  const c = s.slice(0, n), k = Math.max(c.lastIndexOf('. '), c.lastIndexOf('; '))
  return k > n * 0.45 ? c.slice(0, k + 1) : c.replace(/\s+\S*$/, '') + '…'
}
export const Sk = ({ n }: { n: number }) => <>{Array.from({ length: n }, (_, i) => <span key={i} className="sk" style={{ width: [92, 78, 86, 64][i % 4] + '%' }} />)}</>
export const uid = () => Math.random().toString(36).slice(2, 10)
export const Logo = ({ s = 24, className = '' }: { s?: number; className?: string }) => {
  const size = { width: s / 16 + 'rem', height: s / 16 + 'rem' }
  return <>
    <img src="/logo.png" alt="" width={s} height={s} className={className + ' dark:hidden'} style={size} draggable={false} />
    <img src="/logo-dark.png" alt="" width={s} height={s} className={className + ' hidden dark:block'} style={size} draggable={false} />
  </>
}
