import { ArrowRight, CalendarClock, CheckCircle2, Compass, Layers } from 'lucide-react'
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
  const DomainIcon = tone.Icon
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
      className="group cockpit-card cockpit-card-interactive rounded-2xl overflow-hidden flex flex-col justify-between animate-stagger-in cursor-pointer"
      style={{ animationDelay: `${Math.min(index * 40, 240)}ms` }}
    >
      {/* Notion-style Soft Tinted Header Strip */}
      <div
        className="px-5 pt-4 pb-3.5 space-y-2"
        style={{
          background: `linear-gradient(180deg, color-mix(in srgb, ${tone.bg} 78%, var(--bg-surface)) 0%, var(--bg-surface) 100%)`,
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <span
              className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background: tone.bg,
                color: tone.text,
                border: `1px solid ${tone.border}`,
              }}
            >
              <DomainIcon size={16} strokeWidth={2} />
            </span>
            <div className="min-w-0">
              <h2 className="text-[15px] font-semibold tracking-tight truncate leading-snug">
                {p.name}
              </h2>
              <div className="mt-1 flex items-center gap-1.5 flex-wrap">
                <span
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium"
                  style={{
                    background: tone.bg,
                    color: tone.text,
                    border: `1px solid ${tone.border}`,
                  }}
                >
                  <span
                    className="w-1.5 h-1.5 rounded-full"
                    style={{ background: tone.accent }}
                  />
                  {p.domain}
                </span>
                {!p.ddl && (
                  <span
                    className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium"
                    style={{
                      background: 'var(--bg-elevated)',
                      color: 'var(--text-secondary)',
                    }}
                  >
                    长期推进
                  </span>
                )}
              </div>
            </div>
          </div>

          <span
            className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0 opacity-50 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all"
            style={{ color: tone.text }}
          >
            <ArrowRight size={15} />
          </span>
        </div>

        {p.north_star && (
          <p
            className="text-xs leading-relaxed line-clamp-2 pl-10"
            style={{ color: 'var(--text-secondary)' }}
          >
            {p.north_star}
          </p>
        )}
      </div>

      {/* Main Content Area */}
      <div className="p-5 pt-4 flex-1 flex flex-col justify-between gap-3.5">
        {/* Metrics Row: DDL Countdown OR Continuous Progress */}
        <div className="grid grid-cols-12 gap-2.5">
          {p.ddl ? (
            <div
              className="col-span-7 rounded-xl p-3.5 flex flex-col justify-between gap-1.5"
              style={
                urgent
                  ? {
                      background: 'var(--notion-rose-bg)',
                      border: '1px solid var(--notion-rose-border)',
                    }
                  : {
                      background: 'color-mix(in srgb, var(--bg-elevated) 75%, var(--bg-surface))',
                      border: '1px solid var(--border-subtle)',
                    }
              }
            >
              <div
                className="flex items-center gap-1.5 text-[11px] font-medium truncate"
                style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--text-muted)' }}
              >
                <CalendarClock size={12} className="shrink-0" />
                <span className="truncate">{p.ddl.label}</span>
              </div>
              <div
                className="text-[26px] font-bold tracking-tight tabular-nums leading-none py-0.5"
                style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--text-primary)' }}
              >
                {formatDaysLeft(p.ddl.days_left)}
              </div>
              <div
                className="text-[11px] font-mono"
                style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--text-muted)' }}
              >
                截止 {p.ddl.date}
              </div>
            </div>
          ) : (
            <div
              className="col-span-7 rounded-xl p-3.5 flex flex-col justify-between gap-2"
              style={{
                background: 'color-mix(in srgb, var(--bg-elevated) 72%, var(--bg-surface))',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <div className="flex items-center justify-between gap-2 text-[11px]">
                <span
                  className="inline-flex items-center gap-1 font-medium truncate"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <Layers size={12} style={{ color: tone.accent }} className="shrink-0" />
                  <span className="truncate">{progress.activePhaseName}</span>
                </span>
                <span
                  className="font-semibold tabular-nums shrink-0"
                  style={{ color: tone.text }}
                >
                  {progress.total > 0 ? `${progress.percent}%` : '稳步推进'}
                </span>
              </div>

              <div
                className="h-2 rounded-full overflow-hidden"
                style={{ background: 'var(--bg-hover)' }}
              >
                <div
                  className="h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${progress.total > 0 ? Math.max(progress.percent, 6) : 28}%`,
                    background: tone.accent,
                    opacity: progress.total > 0 ? 1 : 0.45,
                  }}
                />
              </div>

              <div className="flex items-center justify-between text-[11px] tabular-nums">
                <span style={{ color: 'var(--text-muted)' }}>
                  已完成 {progress.done} / {progress.total || 0} 项
                </span>
                {p.snapshot.blockers.length > 0 && (
                  <span
                    className="font-medium"
                    style={{ color: 'var(--notion-amber-text)' }}
                  >
                    {p.snapshot.blockers.length} 卡点
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Right: Active Tasks Block */}
          <div
            className="col-span-5 rounded-xl p-3.5 flex flex-col justify-between gap-1.5"
            style={{
              background: 'color-mix(in srgb, var(--bg-elevated) 72%, var(--bg-surface))',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <div className="text-[11px] font-medium" style={{ color: 'var(--text-muted)' }}>
              当前待办
            </div>
            <div className="flex items-baseline gap-1">
              <span className="text-[26px] font-bold tracking-tight tabular-nums leading-none">
                {p.counts.active}
              </span>
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                项
              </span>
            </div>
            <div className="flex items-center gap-1 flex-wrap min-h-[18px]">
              {statusChips.length > 0 ? (
                statusChips.slice(0, 2).map((chip) => (
                  <span
                    key={chip.label}
                    className="px-1.5 py-0.5 rounded text-[10px] font-medium leading-none"
                    style={{ background: chip.bg, color: chip.text }}
                  >
                    {chip.label}
                  </span>
                ))
              ) : (
                <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                  {p.counts.active > 0 ? '待启动' : '已清空'}
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Next Action / Focus Strip */}
        <div
          className="rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-2.5"
          style={{
            background: 'var(--cockpit-canvas)',
            border: '1px solid var(--border-subtle)',
          }}
        >
          <div className="flex items-center gap-2 min-w-0">
            <Compass size={13} className="shrink-0" style={{ color: tone.accent }} />
            <span
              className="text-xs font-medium truncate"
              style={{
                color:
                  progress.focusKind === 'empty'
                    ? 'var(--text-muted)'
                    : 'var(--text-primary)',
              }}
            >
              {progress.focusLine}
            </span>
          </div>
          {progress.focusDate && (
            <span
              className="px-2 py-0.5 rounded-md text-[11px] font-mono font-medium shrink-0"
              style={{
                background: 'var(--bg-surface)',
                color: 'var(--text-secondary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              {progress.focusDate}
            </span>
          )}
        </div>

        {/* Footer: Phase Rail + Resolved Pill */}
        <div
          className="pt-3 flex items-center justify-between gap-3"
          style={{ borderTop: '1px solid var(--border-subtle)' }}
        >
          <div className="min-w-0">
            {p.phases.length > 0 ? (
              <CockpitPhaseRail phases={p.phases} accentColor={tone.accent} />
            ) : (
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                按任务流持续推进
              </span>
            )}
          </div>
          <span
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] tabular-nums font-medium shrink-0"
            style={{
              background: 'var(--notion-emerald-bg)',
              color: 'var(--notion-emerald-text)',
            }}
          >
            <CheckCircle2 size={11} />
            已解决 {p.counts.resolved_total}
          </span>
        </div>
      </div>
    </article>
  )
}
