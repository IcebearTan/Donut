import { ArrowUpRight } from 'lucide-react'
import type { CockpitProject } from '../../../api/client'
import { CockpitPhaseRail, formatDaysLeft } from './cockpitMeta'
import { getDomainTone, getProjectProgress } from './cockpitPalette'

interface Props {
  project: CockpitProject
  index: number
  onOpenProject: (projectId: string) => void
}

export function CockpitProjectCard({ project: p, index, onOpenProject }: Props) {
  const tone = getDomainTone(p.domain)
  const progress = getProjectProgress(p)
  const isCriticalDdl = typeof p.ddl?.days_left === 'number' && p.ddl.days_left <= 7

  const primaryLine =
    progress.focusKind !== 'empty' ? progress.focusLine : p.north_star || '点击查看项目详情'

  const subStatus = [
    p.counts.doing > 0 ? `${p.counts.doing} 进行中` : '',
    p.counts.waiting > 0 ? `${p.counts.waiting} 等待` : '',
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <article
      onClick={() => onOpenProject(p.id)}
      className="group cockpit-card cockpit-card-interactive rounded-3xl p-6 sm:p-7 flex flex-col justify-between gap-6 animate-stagger-in cursor-pointer"
      style={{ animationDelay: `${Math.min(index * 40, 200)}ms` }}
    >
      {/* Layer 1: Mineral-Tinted Domain Eyebrow + Single Focal Metric */}
      <div className="flex items-start justify-between gap-4">
        <span
          className="inline-flex items-center gap-2 text-xs font-medium"
          style={{ color: tone.text }}
        >
          <span
            className="w-2 h-2 rounded-full shrink-0"
            style={{ background: tone.accent }}
          />
          <span>{p.domain}</span>
        </span>

        {p.ddl ? (
          <div className="text-right shrink-0">
            <div
              className="text-lg font-semibold tracking-tight tabular-nums leading-none"
              style={{ color: isCriticalDdl ? 'var(--cockpit-urgent)' : 'var(--text-primary)' }}
            >
              {formatDaysLeft(p.ddl.days_left)}
            </div>
            <div className="mt-1 text-[11px] font-mono" style={{ color: 'var(--text-muted)' }}>
              {p.ddl.date.slice(5)}
            </div>
          </div>
        ) : (
          <div className="text-right shrink-0">
            <div className="text-lg font-semibold tracking-tight tabular-nums leading-none">
              {p.counts.active}
              <span
                className="text-xs font-normal ml-1"
                style={{ color: 'var(--text-muted)' }}
              >
                待办
              </span>
            </div>
            {subStatus && (
              <div className="mt-1 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                {subStatus}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Layer 2: Generous Whitespace Hero Title + Next Action */}
      <div className="space-y-2.5 min-w-0">
        <h2 className="text-xl font-semibold tracking-tight leading-snug truncate">{p.name}</h2>

        <div className="flex items-baseline justify-between gap-3 min-w-0">
          <p
            className="text-[13px] leading-relaxed line-clamp-2"
            style={{ color: 'var(--text-secondary)' }}
          >
            {primaryLine}
          </p>
          {progress.focusDate && progress.focusKind === 'next_node' && (
            <span
              className="text-[11px] font-mono shrink-0"
              style={{ color: 'var(--text-muted)' }}
            >
              {progress.focusDate}
            </span>
          )}
        </div>
      </div>

      {/* Layer 3: Quiet Breathing Footer */}
      <div className="flex items-center justify-between gap-4 pt-1">
        <div className="min-w-0">
          {p.phases.length > 0 ? (
            <CockpitPhaseRail phases={p.phases} accentColor={tone.accent} />
          ) : p.ddl && p.counts.active > 0 ? (
            <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
              当前 {p.counts.active} 项待办{subStatus ? ` · ${subStatus}` : ''}
            </span>
          ) : (
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              {p.north_star ? '持续推进中' : '按事项流推进'}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
            已解决 {p.counts.resolved_total}
          </span>
          <ArrowUpRight
            size={14}
            className="opacity-0 group-hover:opacity-100 transition-opacity"
            style={{ color: 'var(--text-primary)' }}
          />
        </div>
      </div>
    </article>
  )
}
