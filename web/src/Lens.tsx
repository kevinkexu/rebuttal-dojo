// A pane of liquid glass: what lies behind bends along its rim, as through a thick lens.
// Chromium can run an SVG filter on the backdrop; elsewhere the CSS frost of .glass stays.
import type React from 'react'
import { useEffect, useId, useRef, useState } from 'react'

const CHROMIUM = typeof window !== 'undefined' && !!(window as any).chrome
const maps = new Map<string, string>()

// displacement map of a rounded rectangle: R and G say where each rim pixel takes its colour from
function rimMap(w: number, h: number, r: number, bezel: number) {
  const key = [w, h, r, bezel].join()
  const hit = maps.get(key); if (hit) return hit
  const c = document.createElement('canvas'); c.width = w; c.height = h
  const g = c.getContext('2d')!, img = g.createImageData(w, h), a = img.data
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const px = x + 0.5 - w / 2, py = y + 0.5 - h / 2, qx = Math.abs(px) - (w / 2 - r), qy = Math.abs(py) - (h / 2 - r)
    let nx = 0, ny = 0, depth: number            // outward normal and distance inside the edge
    if (qx > 0 && qy > 0) { const l = Math.hypot(qx, qy); depth = r - l; nx = qx / l; ny = qy / l }
    else if (qx > qy) { depth = r - qx; nx = 1 } else { depth = r - qy; ny = 1 }
    const s = depth >= bezel ? 0 : Math.pow(1 - Math.max(0, depth) / bezel, 2)
    const i = (y * w + x) * 4
    a[i] = 128 - Math.sign(px) * nx * s * 127; a[i + 1] = 128 - Math.sign(py) * ny * s * 127; a[i + 2] = 128; a[i + 3] = 255
  }
  g.putImageData(img, 0, 0)
  const url = c.toDataURL()
  if (maps.size > 40) maps.clear()
  maps.set(key, url); return url
}

export function Lens({ className = '', children, blur = 7, bezel = 22, ...p }: React.HTMLAttributes<HTMLDivElement> & { blur?: number; bezel?: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const id = 'lens' + useId().replace(/[^a-zA-Z0-9]/g, '')
  const [m, setM] = useState<{ w: number; h: number; url: string } | null>(null)
  useEffect(() => {
    const e = ref.current; if (!e || !CHROMIUM) return
    const draw = () => {
      const w = Math.round(e.offsetWidth), h = Math.round(e.offsetHeight); if (!w || !h) return
      const r = Math.min(parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0, w / 2, h / 2)
      setM({ w, h, url: rimMap(w, h, r, Math.min(bezel, h / 2)) })
    }
    const ro = new ResizeObserver(draw); ro.observe(e); draw()
    return () => ro.disconnect()
  }, [bezel])
  const bf = m ? `url(#${id}) blur(${blur}px) saturate(180%)` : undefined
  return (
    <div ref={ref} className={'glass ' + className} style={bf ? { backdropFilter: bf, WebkitBackdropFilter: bf } : undefined} {...p}>
      {m && <svg aria-hidden width="0" height="0" style={{ position: 'absolute' }}>
        <filter id={id} x="0" y="0" width={m.w} height={m.h} filterUnits="userSpaceOnUse" colorInterpolationFilters="sRGB">
          <feImage href={m.url} x="0" y="0" width={m.w} height={m.h} result="map" />
          <feDisplacementMap in="SourceGraphic" in2="map" scale={Math.min(56, m.h * 0.8)} xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </svg>}
      {children}
    </div>
  )
}
