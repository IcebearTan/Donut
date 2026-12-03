import type { MutableRefObject, PointerEvent, ReactNode, RefObject } from 'react'
import type { LogoPart } from './logoSpring'

export interface LogoRipple {
  id: number
  x: number
  y: number
  color: string
}

const IDLE_DELAY: Record<LogoPart, string> = {
  w: '0s',
  stem: '0.25s',
  dot: '0.1s',
  l1: '0.45s',
  l2: '0.68s',
  term: '0.9s',
}

interface WillLogoSvgProps {
  svgRef: RefObject<SVGSVGElement | null>
  groupRefs: MutableRefObject<Partial<Record<LogoPart, SVGGElement | null>>>
  dragging: LogoPart | null
  ripples: LogoRipple[]
  onPartEnter: (part: LogoPart, e: PointerEvent<SVGGElement>) => void
  onPartDown: (part: LogoPart, e: PointerEvent<SVGGElement>) => void
  onPartUp: (part: LogoPart) => void
  onPartPoke: (part: LogoPart) => void
}

/** Authentic `will.` geometric SVG glyphs + reactive ripple layer. */
export function WillLogoSvg({
  svgRef, groupRefs, dragging, ripples, onPartEnter, onPartDown, onPartUp, onPartPoke,
}: WillLogoSvgProps) {
  function part(id: LogoPart, label: string, children: ReactNode) {
    return (
      <g
        ref={(el) => {
          groupRefs.current[id] = el
        }}
        className={dragging === id ? 'cursor-grabbing' : 'cursor-grab'}
        role="button"
        tabIndex={0}
        aria-label={label}
        onPointerEnter={(e) => onPartEnter(id, e)}
        onPointerDown={(e) => onPartDown(id, e)}
        onPointerUp={() => onPartUp(id)}
        onPointerCancel={() => onPartUp(id)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            onPartPoke(id)
          }
        }}
      >
        <g className="will-idle" style={{ animationDelay: IDLE_DELAY[id] }}>
          {children}
        </g>
      </g>
    )
  }

  return (
    <svg
      ref={svgRef}
      viewBox="0 0 440 240"
      className="w-full h-auto select-none overflow-visible"
      aria-label="will. 互动字标"
    >
      {part(
        'w',
        '字母 w',
        <g>
          <rect x={16} y={98} width={172} height={106} fill="transparent" />
          <g fill="none" stroke="var(--accent)" strokeWidth={36} strokeLinecap="round" strokeLinejoin="round">
            <path d="M36 119 L68 184" />
            <path d="M68 184 L102 132" />
            <path d="M102 132 L136 184" />
            <path d="M136 184 L168 119" />
          </g>
        </g>,
      )}
      {part('stem', '字母 i', <rect x={200} y={108} width={36} height={94} rx={18} fill="var(--accent-warm)" />)}
      {part('l1', '第一个字母 l', <rect x={262} y={39} width={36} height={163} rx={18} fill="var(--accent-sky)" />)}
      {part('l2', '第二个字母 l', <rect x={325} y={39} width={36} height={163} rx={18} fill="var(--accent)" />)}
      {part('term', '句点', <circle cx={405} cy={184} r={18} fill="var(--accent-warm)" />)}
      {/* Rendered last so the berry dot hops cleanly in front of l1 & l2 */}
      {part('dot', 'i 的圆点', <circle cx={218} cy={70} r={18} fill="var(--accent-berry)" />)}
      {ripples.map((r) => (
        <circle
          key={r.id}
          className="will-ripple"
          cx={r.x}
          cy={r.y}
          r={18}
          fill="none"
          stroke={r.color}
          strokeWidth={2.5}
          pointerEvents="none"
        />
      ))}
    </svg>
  )
}
