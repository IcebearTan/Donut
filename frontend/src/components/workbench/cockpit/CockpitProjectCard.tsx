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

  const todoSubParts = [
    p.counts.doing > 0 ? `${p.counts.doing} 进行中` : '',
    p.counts.waiting > 0 ? `${p.counts.waiting} 等待` : '',
    p.counts.parked > 0 ? `${p.counts.parked} 停放` : '',
  ].filter(Boolean)

  return (
    <article
      onClick={() => onOpenProject(p.id)}
      className="group cockpit-card cockpit-card-interactive rounded-3xl p-5 flex flex-col justify-between gap-4 animate-stagger-in cursor-pointer"
      style={{ animationDelay: `${Math.min(index * 35, 210)}ms` }}
    >
      {/* Top: Title + Single Soft Category Pill */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-base font-semibold tracking-tight truncate">{p.name}</h2>

          <div className="flex items-center gap-1.5 shrink-0">
            <span
              className="px-2.5 py-0.5 rounded-full text-xs font-medium"
              style={{ background: tone.bg, color: tone.text }}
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
            className="text-xs leading-relaxed line-clamp-1"
            style={{ color: 'var(--text-muted)' }}
          >
            {p.north_star}
          </p>
        )}
      </div>

      {/* Middle: Strict Left-Aligned 2-Column Property Grid (Zero extra pills) */}
      <div className="space-y-2 text-xs">
        {/* Row 1: DDL / Cadence */}
        <div className="grid grid-cols-[76px_1fr] items-center gap-2 min-h-[20px]">
          <span
            className="inline-flex items-center gap-1.5"
            style={{ color: 'var(--text-muted)' }}
          >
            <CalendarClock size={13} strokeWidth={1.75} className="shrink-0" />
            <span>{p.ddl ? '截止' : '节奏'}</span>
          </span>

          {p.ddl ? (
            <div className="flex items-baseline gap-2 min-w-0">
              <span
                className="font-semibold tabular-nums shrink-0"
                style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--text-primary)' }}
              >
                {formatDaysLeft(p.ddl.days_left)}
              </span>
              <span className="font-mono shrink-0" style={{ color: 'var(--text-muted)' }}>
                {p.ddl.date}
              </span>
              {p.ddl.label && (
                <span className="truncate" style={{ color: 'var(--text-secondary)' }}>
                  {p.ddl.label}
                </span>
              )}
            </div>
          ) : (
            <div className="flex items-baseline gap-2 min-w-0">
              <span className="font-medium shrink-0" style={{ color: 'var(--text-secondary)' }}>
                长期推进
              </span>
              {progress.activePhaseName !== '持续推进' && (
                <span className="truncate" style={{ color: 'var(--text-muted)' }}>
                  · {progress.activePhaseName}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Row 2: Active Todos */}
        <div className="grid grid-cols-[76px_1fr] items-center gap-2 min-h-[20px]">
          <span
            className="inline-flex items-center gap-1.5"
            style={{ color: 'var(--text-muted)' }}
          >
            <ListTodo size={13} strokeWidth={1.75} className="shrink-0" />
            <span>待办</span>
          </span>

          <div className="flex items-baseline gap-2 min-w-0">
            {p.counts.active > 0 ? (
              <>
                <span
                  className="font-semibold tabular-nums shrink-0"
                  style={{ color: 'var(--text-primary)' }}
                >
                  {p.counts.active} 项
                </span>
                {todoSubParts.length > 0 && (
                  <span className="truncate" style={{ color: 'var(--text-muted)' }}>
                    {todoSubParts.join(' · ')}
                  </span>
                )}
              </>
            ) : (
              <span style={{ color: 'var(--notion-emerald-text)' }}>已清空</span>
            )}
          </div>
        </div>

        {/* Row 3: Next Action */}
        <div className="grid grid-cols-[76px_1fr] items-center gap-2 min-h-[20px]">
          <span
            className="inline-flex items-center gap-1.5"
            style={{ color: 'var(--text-muted)' }}
          >
            <Compass size={13} strokeWidth={1.75} className="shrink-0" />
            <span>下一步</span>
          </span>

          <div className="flex items-baseline justify-between gap-2 min-w-0">
            <span
              className="truncate"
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
      <div className="pt-1 flex items-center justify-between gap-3">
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
