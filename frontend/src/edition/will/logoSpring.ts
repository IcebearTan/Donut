/**
 * Lightweight 2D damped-spring engine for the interactive `will.` brand mark.
 * Each glyph runs five coupled Hooke's-law channels (tx, ty, sx, sy, rot) on a
 * single requestAnimationFrame loop that sleeps automatically once at rest.
 */

export type LogoPart = 'w' | 'stem' | 'dot' | 'l1' | 'l2' | 'term'

export const LOGO_PARTS: LogoPart[] = ['w', 'stem', 'dot', 'l1', 'l2', 'term']

/** Transform pivot in the 440×240 SVG viewBox (bottom-center for standing letters, center for dots). */
export const PART_PIVOT: Record<LogoPart, [number, number]> = {
  w: [102, 184],
  stem: [218, 202],
  dot: [218, 70],
  l1: [280, 202],
  l2: [343, 202],
  term: [405, 184],
}

/** Visual center for ripples and neighbor wave calculations. */
export const PART_CENTER: Record<LogoPart, [number, number]> = {
  w: [102, 152],
  stem: [218, 155],
  dot: [218, 70],
  l1: [280, 120],
  l2: [343, 120],
  term: [405, 184],
}

export const PART_NEIGHBORS: Record<LogoPart, LogoPart[]> = {
  w: ['stem'],
  stem: ['w', 'dot', 'l1'],
  dot: ['stem', 'l1'],
  l1: ['stem', 'l2'],
  l2: ['l1', 'term'],
  term: ['l2'],
}

export interface SpringPose {
  tx: number
  ty: number
  sx: number
  sy: number
  rot: number
}

interface Channel {
  v: number
  vel: number
  target: number
}

interface GlyphBody {
  tx: Channel
  ty: Channel
  sx: Channel
  sy: Channel
  rot: Channel
  k: number
  d: number
}

const SPRING_TUNING: Record<LogoPart, { k: number; d: number }> = {
  w: { k: 240, d: 13.5 },
  stem: { k: 270, d: 13 },
  dot: { k: 290, d: 11.5 },
  l1: { k: 230, d: 12.2 },
  l2: { k: 230, d: 12.2 },
  term: { k: 310, d: 11 },
}

const EPS = 0.0015

function makeChannel(initial: number): Channel {
  return { v: initial, vel: 0, target: initial }
}

function stepChannel(ch: Channel, k: number, d: number, dt: number): boolean {
  const force = (ch.target - ch.v) * k - ch.vel * d
  ch.vel += force * dt
  ch.v += ch.vel * dt
  const active = Math.abs(ch.vel) > EPS || Math.abs(ch.target - ch.v) > EPS
  if (!active) {
    ch.v = ch.target
    ch.vel = 0
  }
  return active
}

export function createLogoSprings() {
  const bodies: Record<LogoPart, GlyphBody> = {} as Record<LogoPart, GlyphBody>
  for (const part of LOGO_PARTS) {
    const { k, d } = SPRING_TUNING[part]
    bodies[part] = {
      tx: makeChannel(0),
      ty: makeChannel(0),
      sx: makeChannel(1),
      sy: makeChannel(1),
      rot: makeChannel(0),
      k,
      d,
    }
  }

  return {
    impulse(part: LogoPart, delta: Partial<SpringPose>) {
      const b = bodies[part]
      if (delta.tx) b.tx.vel += delta.tx
      if (delta.ty) b.ty.vel += delta.ty
      if (delta.sx) b.sx.vel += delta.sx
      if (delta.sy) b.sy.vel += delta.sy
      if (delta.rot) b.rot.vel += delta.rot
    },

    setTarget(part: LogoPart, next: Partial<SpringPose>) {
      const b = bodies[part]
      if (next.tx !== undefined) b.tx.target = next.tx
      if (next.ty !== undefined) b.ty.target = next.ty
      if (next.sx !== undefined) b.sx.target = next.sx
      if (next.sy !== undefined) b.sy.target = next.sy
      if (next.rot !== undefined) b.rot.target = next.rot
    },

    resetTarget(part: LogoPart) {
      const b = bodies[part]
      b.tx.target = 0
      b.ty.target = 0
      b.sx.target = 1
      b.sy.target = 1
      b.rot.target = 0
    },

    /** Direct squash/stretch drag displacement while pointer is held down. */
    setDrag(part: LogoPart, dx: number, dy: number) {
      const b = bodies[part]
      // Soft rubber resistance curve: responsive near center, gently saturating at edges
      const rx = Math.tanh(dx / 55) * 28
      const ry = Math.tanh(dy / 55) * 32
      const stretchY = Math.max(0.68, Math.min(1.42, 1 - ry / 92))
      // Preserve visual rubber volume: taller -> slimmer, squashed -> wider
      const stretchX = Math.max(0.74, Math.min(1.36, 1 / Math.sqrt(stretchY)))
      const isDot = part === 'dot' || part === 'term'
      b.tx.target = rx * (isDot ? 1.15 : 0.48)
      b.ty.target = ry * (isDot ? 1.15 : 0.34)
      b.sx.target = isDot ? 1 + Math.abs(rx) / 140 - Math.abs(ry) / 220 : stretchX
      b.sy.target = isDot ? 1 + Math.abs(ry) / 140 - Math.abs(rx) / 220 : stretchY
      b.rot.target = isDot ? rx * 0.45 : rx * 0.52
    },

    step(dt: number): boolean {
      const clamped = Math.min(dt, 0.032)
      let moving = false
      for (const part of LOGO_PARTS) {
        const b = bodies[part]
        const a1 = stepChannel(b.tx, b.k, b.d, clamped)
        const a2 = stepChannel(b.ty, b.k, b.d, clamped)
        const a3 = stepChannel(b.sx, b.k, b.d, clamped)
        const a4 = stepChannel(b.sy, b.k, b.d, clamped)
        const a5 = stepChannel(b.rot, b.k, b.d, clamped)
        if (a1 || a2 || a3 || a4 || a5) moving = true
      }
      return moving
    },

    transformOf(part: LogoPart): string {
      const b = bodies[part]
      const [px, py] = PART_PIVOT[part]
      const tx = b.tx.v.toFixed(2)
      const ty = b.ty.v.toFixed(2)
      const sx = b.sx.v.toFixed(4)
      const sy = b.sy.v.toFixed(4)
      const rot = b.rot.v.toFixed(2)
      return `translate(${px} ${py}) translate(${tx} ${ty}) rotate(${rot}) scale(${sx} ${sy}) translate(${-px} ${-py})`
    },
  }
}
