import { ArrowRight, CalendarClock, Compass, ListTodo } from 'lucide-react'
import type { CockpitProject } from '../../../api/client'
import { CockpitPhaseRail, formatDaysLeft, isDdlUrgent } from './cockpitMeta'
import { getDomainTone, getProjectProgress } from './cockpitPalette'

interface Props {
  project: CockpitProject
  index: number
  onOpenProject: (projectId: string) => void
}

export function CockpitProjectCard({ project: p, index, onOpenProject }: Props) {
  const tone = getDomainTone(p.domain)
  const urgent = isDdlUrgent(p.ddl?.days_left)
  const progress = getProjectProgress(p)

  const statusChips = [
    p.counts.doing > 0
      ? {
          label: `${p.counts.doing} 进行中`,
          bg: 'var(--notion-blue-bg)',
          text: 'var(--notion-blue-text)',
        }
      : null,
    p.counts.waiting > 0
      ? {
          label: `${p.counts.waiting} 等待`,
          bg: 'var(--notion-amber-bg)',
          text: 'var(--notion-amber-text)',
        }
      : null,
    p.counts.parked > 0
      ? {
          label: `${p.counts.parked} 停放`,
          bg: 'var(--notion-stone-bg)',
          text: 'var(--notion-stone-text)',
        }
      : null,
  ].filter(Boolean) as Array<{ label: string; bg: string; text: string }>

  return (
    <article
      onClick={() => onOpenProject(p.id)}
      className="group cockpit-card cockpit-card-interactive rounded-2xl p-5 flex flex-col justify-between gap-4 animate-stagger-in cursor-pointer"
      style={{ animationDelay: `${Math.min(index * 35, 210)}ms` }}
    >
      {/* Top: Title + Notion Color Category Pill */}
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <span
              className="w-2 h-2 rounded-full shrink-0"
              style={{ background: tone.accent }}
            />
            <h2 className="text-base font-semibold tracking-tight truncate">{p.name}</h2>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <span
              className="px-2 py-0.5 rounded-md text-xs font-medium"
              style={{
                background: tone.bg,
                color: tone.text,
              }}
            >
              {p.domain}
            </span>
            <ArrowRight
              size={14}
              className="opacity-0 group-hover:opacity-100 transition-opacity"
              style={{ color: 'var(--text-muted)' }}
            />
          </div>
        </div>

        {p.north_star && (
          <p
            className="text-xs leading-relaxed line-clamp-1 pl-4"
            style={{ color: 'var(--text-muted)' }}
          >
            {p.north_star}
          </p>
        )}
      </div>

      {/* Middle: Flat Notion-style Property Rows (Zero nested card boxes) */}
      <div
        className="space-y-2.5 pt-3 text-xs"
        style={{ borderTop: '1px solid var(--border-subtle)' }}
      >
        {/* Row 1: DDL or Continuous Cadence */}
        <div className="flex items-center justify-between gap-3 min-h-[22px]">
          <span
            className="inline-flex items-center gap-1.5 shrink-0"
            style={{ color: 'var(--text-muted)' }}
          >
            <CalendarClock size={13} strokeWidth={1.8} />
            <span>{p.ddl ? '截止节点' : '推进节奏'}</span>
          </span>

          {p.ddl ? (
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="font-semibold tabular-nums shrink-0"
                style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--text-primary)' }}
              >
                {formatDaysLeft(p.ddl.days_left)}
              </span>
              <span className="font-mono shrink-0" style={{ color: 'var(--text-muted)' }}>
                {p.ddl.date}
              </span>
              <span className="truncate hidden sm:inline" style={{ color: 'var(--text-muted)' }}>
                {p.ddl.label}
              </span>
            </div>
          ) : (
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="px-2 py-0.5 rounded-md text-[11px] font-medium shrink-0"
                style={{
                  background: 'var(--bg-elevated)',
                  color: 'var(--text-secondary)',
                }}
              >
                长期推进
              </span>
              {progress.activePhaseName !== '持续推进' && (
                <span className="truncate" style={{ color: 'var(--text-secondary)' }}>
                  {progress.activePhaseName}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Row 2: Active Todos */}
        <div className="flex items-center justify-between gap-3 min-h-[22px]">
          <span
            className="inline-flex items-center gap-1.5 shrink-0"
            style={{ color: 'var(--text-muted)' }}
          >
            <ListTodo size={13} strokeWidth={1.8} />
            <span>当前待办</span>
          </span>

          <div className="flex items-center gap-1.5 flex-wrap justify-end">
            <span className="font-semibold tabular-nums" style={{ color: 'var(--text-primary)' }}>
              {p.counts.active} 项
            </span>
            {statusChips.map((chip) => (
              <span
                key={chip.label}
                className="px-1.5 py-0.5 rounded text-[11px] font-medium leading-none"
                style={{ background: chip.bg, color: chip.text }}
              >
                {chip.label}
              </span>
            ))}
            {p.counts.active === 0 && (
              <span
                className="px-1.5 py-0.5 rounded text-[11px] font-medium leading-none"
                style={{
                  background: 'var(--notion-emerald-bg)',
                  color: 'var(--notion-emerald-text)',
                }}
              >
                已清空
              </span>
            )}
          </div>
        </div>

        {/* Row 3: Next Node / Focus */}
        <div className="flex items-center justify-between gap-3 min-h-[22px]">
          <span
            className="inline-flex items-center gap-1.5 shrink-0"
            style={{ color: 'var(--text-muted)' }}
          >
            <Compass size={13} strokeWidth={1.8} />
            <span>下一步</span>
          </span>

          <div className="flex items-center gap-2 min-w-0 justify-end">
            <span
              className="truncate font-medium"
              style={{
                color:
                  progress.focusKind === 'empty'
                    ? 'var(--text-muted)'
                    : 'var(--text-primary)',
              }}
            >
              {progress.focusLine}
            </span>
            {progress.focusDate && (
              <span
                className="font-mono text-[11px] shrink-0"
                style={{ color: 'var(--text-muted)' }}
              >
                {progress.focusDate}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Footer: Phase Rail + Resolved Count */}
      <div
        className="pt-3 flex items-center justify-between gap-3"
        style={{ borderTop: '1px solid var(--border-subtle)' }}
      >
        <div className="min-w-0">
          {p.phases.length > 0 ? (
            <CockpitPhaseRail phases={p.phases} accentColor={tone.accent} />
          ) : (
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              按事项流推进
            </span>
          )}
        </div>
        <span
          className="text-xs tabular-nums font-medium shrink-0"
          style={{ color: 'var(--notion-emerald-text)' }}
        >
          已解决 {p.counts.resolved_total}
        </span>
      </div>
    </article>
  )
}
