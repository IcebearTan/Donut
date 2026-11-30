import type { CSSProperties } from 'react'
import { Check } from 'lucide-react'
import type { CockpitPhase, CockpitProject } from '../../../api/client'

export const COCKPIT_CARD_STYLE: CSSProperties = {
  background: 'var(--bg-surface)',
  border: '1px solid var(--border-subtle)',
  boxShadow: 'var(--shadow-card)',
}

export const COCKPIT_WELL_STYLE: CSSProperties = {
  background: 'var(--bg-elevated)',
  border: '1px solid var(--border-subtle)',
}

export function isDdlUrgent(daysLeft: number | null | undefined): boolean {
  return typeof daysLeft === 'number' && daysLeft <= 20
}

export function formatDaysLeft(daysLeft: number | null | undefined): string {
  if (typeof daysLeft !== 'number') return ''
  if (daysLeft < 0) return `逾期 ${Math.abs(daysLeft)} 天`
  if (daysLeft === 0) return '今天截止'
  return `剩 ${daysLeft} 天`
}

export function formatShortDate(iso: string): string {
  return iso.length >= 10 ? iso.slice(5, 10) : iso
}

export function sortCockpitProjects(
  projects: CockpitProject[],
  mode: 'urgency' | 'default',
): CockpitProject[] {
  const copy = [...projects]
  if (mode === 'urgency') {
    copy.sort((a, b) => {
      const da = typeof a.ddl?.days_left === 'number' ? a.ddl.days_left : 9999
      const db = typeof b.ddl?.days_left === 'number' ? b.ddl.days_left : 9999
      if (da !== db) return da - db
      return b.counts.active - a.counts.active
    })
  }
  return copy
}

export function CockpitPhaseRail({
  phases,
  accentColor,
}: {
  phases: CockpitPhase[]
  accentColor?: string
}) {
  if (phases.length === 0) return null
  return (
    <div className="flex items-center gap-1.5 flex-wrap text-xs">
      {phases.map((ph, idx) => (
        <span key={`${ph.name}-${idx}`} className="inline-flex items-center gap-1.5">
          <span
            className="inline-flex items-center gap-1"
            style={{
              color: ph.state === 'active' ? 'var(--text-primary)' : 'var(--text-muted)',
              fontWeight: ph.state === 'active' ? 600 : 400,
            }}
          >
            {ph.state === 'done' ? (
              <Check size={12} strokeWidth={2.5} style={{ color: 'var(--notion-emerald-accent)' }} />
            ) : ph.state === 'active' ? (
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ background: accentColor || 'var(--text-primary)' }}
              />
            ) : (
              <span
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{ border: '1.5px solid var(--border-strong)' }}
              />
            )}
            <span>{ph.name}</span>
          </span>
          {idx < phases.length - 1 && (
            <span aria-hidden="true" style={{ color: 'var(--border-strong)' }}>
              →
            </span>
          )}
        </span>
      ))}
    </div>
  )
}
