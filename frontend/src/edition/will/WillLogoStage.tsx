import { useCallback, useEffect, useRef, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { LOGO_PARTS, PART_CENTER, PART_NEIGHBORS, createLogoSprings, type LogoPart } from './logoSpring'
import { WillLogoSvg, type LogoRipple } from './WillLogoSvg'

const RIPPLE_COLOR: Record<LogoPart, string> = {
  w: 'var(--accent)',
  stem: 'var(--accent-warm)',
  dot: 'var(--accent-berry)',
  l1: 'var(--accent-sky)',
  l2: 'var(--accent)',
  term: 'var(--accent-warm)',
}

interface WillLogoStageProps {
  /** Omit top brand bar and bottom privacy row (used when embedded in mobile intro). */
  hideChrome?: boolean
}

/** Interactive Q-elastic `will.` wordmark with real 2D spring physics (brush, poke, rubber-pull). */
export function WillLogoStage({ hideChrome = false }: WillLogoStageProps = {}) {
  const [tilt, setTilt] = useState({ rx: 0, ry: 0 })
  const [ripples, setRipples] = useState<LogoRipple[]>([])
  const [dragging, setDragging] = useState<LogoPart | null>(null)
  const [interacted, setInteracted] = useState(false)

  const svgRef = useRef<SVGSVGElement>(null)
  const groupRefs = useRef<Partial<Record<LogoPart, SVGGElement | null>>>({})
  const shadowRef = useRef<HTMLDivElement>(null)
  const springsRef = useRef(createLogoSprings())
  const rafRef = useRef<number | null>(null)
  const lastFrameRef = useRef(0)
  const timersRef = useRef<number[]>([])
  const rippleIdRef = useRef(0)
  const lastPointerRef = useRef<{ x: number; y: number; t: number }>({ x: 0, y: 0, t: 0 })
  const dragRef = useRef<{ part: LogoPart; startX: number; startY: number; moved: boolean } | null>(null)
  const reducedRef = useRef(false)

  const wake = useCallback(() => {
    if (reducedRef.current || rafRef.current !== null) return
    lastFrameRef.current = performance.now()
    const tick = (now: number) => {
      const dt = (now - lastFrameRef.current) / 1000
      lastFrameRef.current = now
      const springs = springsRef.current
      const alive = springs.step(dt)
      for (const part of LOGO_PARTS) {
        const el = groupRefs.current[part]
        if (el) el.setAttribute('transform', springs.transformOf(part))
      }
      if (alive || dragRef.current) {
        rafRef.current = requestAnimationFrame(tick)
      } else {
        rafRef.current = null
      }
    }
    rafRef.current = requestAnimationFrame(tick)
  }, [])

  useEffect(() => {
    reducedRef.current = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (!reducedRef.current) {
      // Friendly left-to-right Q-elastic entrance wave so mobile & desktop immediately feel alive.
      const order: LogoPart[] = ['w', 'stem', 'dot', 'l1', 'l2', 'term']
      order.forEach((part, idx) => {
        timersRef.current.push(
          window.setTimeout(() => {
            springsRef.current.impulse(
              part,
              part === 'dot' || part === 'term'
                ? { ty: -145, sx: -1.6, sy: 2.2, rot: 20 }
                : { ty: -46, sx: -1.4, sy: 2.1, rot: idx % 2 === 0 ? -12 : 12 },
            )
            wake()
          }, 160 + idx * 72),
        )
      })
    }
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current)
      timersRef.current.forEach((t) => window.clearTimeout(t))
    }
  }, [wake])

  const spawnRipple = useCallback((part: LogoPart) => {
    const [x, y] = PART_CENTER[part]
    const id = ++rippleIdRef.current
    setRipples((prev) => [...prev.slice(-4), { id, x, y, color: RIPPLE_COLOR[part] }])
    timersRef.current.push(window.setTimeout(() => setRipples((prev) => prev.filter((r) => r.id !== id)), 860))
  }, [])

  const pulseShadow = useCallback(() => {
    const el = shadowRef.current
    if (!el) return
    el.classList.remove('will-shadow-react')
    void el.offsetWidth
    el.classList.add('will-shadow-react')
  }, [])

  const nudgeNeighbors = useCallback(
    (part: LogoPart, scale = 1) => {
      const s = springsRef.current
      PART_NEIGHBORS[part].forEach((nb, idx) => {
        const dir = PART_CENTER[nb][0] >= PART_CENTER[part][0] ? 1 : -1
        timersRef.current.push(
          window.setTimeout(() => {
            s.impulse(nb, { sx: 1.5 * scale, sy: -1.7 * scale, rot: dir * 24 * scale, ty: -22 * scale })
            wake()
          }, 55 + idx * 35),
        )
      })
    },
    [wake],
  )

  const pokePart = useCallback(
    (part: LogoPart) => {
      setInteracted(true)
      const s = springsRef.current
      pulseShadow()
      if (part === 'dot') {
        s.setTarget('dot', { tx: 46, ty: -46, sx: 0.84, sy: 1.24, rot: 22 })
        s.impulse('dot', { ty: -140, tx: 80 })
        s.impulse('stem', { sx: 3.4, sy: -3.6 })
        wake()
        timersRef.current.push(
          window.setTimeout(() => {
            s.setTarget('dot', { tx: 108, ty: -22, sx: 1.22, sy: 0.78, rot: -16 })
            s.impulse('l1', { sx: 3.6, sy: -4.2, rot: -26 })
            wake()
          }, 150),
          window.setTimeout(() => {
            s.setTarget('dot', { tx: 162, ty: 38, sx: 0.88, sy: 1.18, rot: 14 })
            s.impulse('l2', { sx: 3.6, sy: -4.2, rot: 28 })
            wake()
          }, 300),
          window.setTimeout(() => {
            s.resetTarget('dot')
            s.impulse('dot', { tx: -120, ty: -130 })
            s.impulse('term', { sx: 4.5, sy: -4.5, ty: -180, tx: 55 })
            spawnRipple('term')
            wake()
          }, 430),
        )
        return
      }
      s.impulse(
        part,
        part === 'term'
          ? { sx: 4.6, sy: -4.8, ty: -210, rot: 45 }
          : { sx: 4.4, sy: -5.2, ty: 42, rot: part === 'w' ? -24 : 18 },
      )
      spawnRipple(part)
      nudgeNeighbors(part, 1)
      wake()
    },
    [nudgeNeighbors, pulseShadow, spawnRipple, wake],
  )

  function handleStageMove(e: React.PointerEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect()
    const nx = (e.clientX - rect.left) / rect.width - 0.5
    const ny = (e.clientY - rect.top) / rect.height - 0.5
    setTilt({ rx: Math.max(-5, Math.min(5, -ny * 9)), ry: Math.max(-5, Math.min(5, nx * 9)) })

    if (dragRef.current) {
      const { part, startX, startY } = dragRef.current
      const dxPx = e.clientX - startX
      const dyPx = e.clientY - startY
      if (Math.hypot(dxPx, dyPx) > 5) dragRef.current.moved = true
      const svgRect = svgRef.current?.getBoundingClientRect()
      const scale = svgRect && svgRect.width > 0 ? 440 / svgRect.width : 1
      springsRef.current.setDrag(part, dxPx * scale, dyPx * scale)
      wake()
      return
    }
    if (!reducedRef.current) {
      springsRef.current.setTarget('dot', { tx: nx * 9, ty: ny * 7 })
      springsRef.current.setTarget('term', { tx: nx * 7, ty: ny * 5 })
      wake()
    }
    lastPointerRef.current = { x: e.clientX, y: e.clientY, t: performance.now() }
  }

  function handleStageLeave() {
    setTilt({ rx: 0, ry: 0 })
    if (!dragRef.current) {
      springsRef.current.resetTarget('dot')
      springsRef.current.resetTarget('term')
      wake()
    }
  }

  function handlePartEnter(part: LogoPart, e: React.PointerEvent<SVGGElement>) {
    if (dragRef.current) return
    const dt = Math.max(12, performance.now() - lastPointerRef.current.t)
    const vx = Math.max(-1.6, Math.min(1.6, (e.clientX - lastPointerRef.current.x) / dt))
    const vy = Math.max(-1.6, Math.min(1.6, (e.clientY - lastPointerRef.current.y) / dt))
    const speed = Math.min(1.5, Math.hypot(vx, vy) + 0.55)
    springsRef.current.impulse(part, {
      sx: -1.35 * speed,
      sy: 1.95 * speed,
      ty: -38 * speed + vy * 24,
      rot: (vx || 0.35) * 34,
    })
    wake()
  }

  function handlePartDown(part: LogoPart, e: React.PointerEvent<SVGGElement>) {
    e.preventDefault()
    e.currentTarget.setPointerCapture?.(e.pointerId)
    setInteracted(true)
    setDragging(part)
    dragRef.current = { part, startX: e.clientX, startY: e.clientY, moved: false }
    springsRef.current.impulse(part, { sx: 2.2, sy: -2.4 })
    wake()
  }

  function handlePartUp(part: LogoPart) {
    const active = dragRef.current
    if (!active || active.part !== part) return
    dragRef.current = null
    setDragging(null)
    springsRef.current.resetTarget(part)
    if (active.moved) {
      pulseShadow()
      spawnRipple(part)
      nudgeNeighbors(part, 1.15)
      wake()
    } else {
      pokePart(part)
    }
  }

  return (
    <>
      {!hideChrome && (
        <div className="flex items-center gap-3">
          <img
            src="/brand/app-icon.svg"
            alt=""
            className="w-9 h-9 rounded-xl object-cover shrink-0"
            style={{ border: '1px solid var(--border-subtle)', boxShadow: 'var(--shadow-sm)' }}
          />
          <span className="text-[16px] font-semibold tracking-tight">Will</span>
        </div>
      )}

      <div className={hideChrome ? 'my-auto py-4 w-full' : 'my-auto py-8 w-full'}>
        <div
          className="will-stage mx-auto max-w-[340px] sm:max-w-[440px] lg:max-w-[520px] touch-none"
          onPointerMove={handleStageMove}
          onPointerLeave={handleStageLeave}
        >
          <div className="will-stage-tilt" style={{ transform: `rotateX(${tilt.rx}deg) rotateY(${tilt.ry}deg)` }}>
            <WillLogoSvg
              svgRef={svgRef}
              groupRefs={groupRefs}
              dragging={dragging}
              ripples={ripples}
              onPartEnter={handlePartEnter}
              onPartDown={handlePartDown}
              onPartUp={handlePartUp}
              onPartPoke={pokePart}
            />
            <div className="will-shadow-breathe mx-auto mt-3 w-[62%] h-4">
              <div ref={shadowRef} className="h-full rounded-[50%] bg-[var(--ink-primary)] blur-[6px]" />
            </div>
          </div>
        </div>

        <div className="mt-7 sm:mt-8 text-center">
          <p className="text-[15px] tracking-tight" style={{ color: 'var(--ink-secondary)' }}>
            思考、计划与专注，回到自己的节奏
          </p>
          <p
            className="mt-2 text-xs transition-opacity duration-700"
            style={{ color: 'var(--ink-muted)', opacity: interacted ? 0 : 0.72 }}
            aria-hidden={interacted}
          >
            轻拂、点按或拉动字母试试
          </p>
        </div>
      </div>

      {!hideChrome && (
        <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--ink-muted)' }}>
          <ShieldCheck size={14} className="shrink-0 opacity-80" />
          <span>独立隔离的个人空间</span>
        </div>
      )}
    </>
  )
}
