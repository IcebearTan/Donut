import { ArrowUpRight, Check } from 'lucide-react'
import type { CockpitState } from '../../../api/client'
import { useAnimatedNumber } from '../ledger/useAnimatedNumber'

interface Props {
  state: CockpitState
  replayKey: number
  focusProjectCount: number
  onOpenProject: (projectId: string) => void
}

export function CockpitKpiStrip({ state, replayKey, focusProjectCount, onOpenProject }: Props) {
  const { summary, today_resolved: todayResolved, domains, projects } = state
  const nearest = summary.nearest_ddl
  const doingTotal = projects.reduce((sum, p) => sum + p.counts.doing, 0)

  // Fallback hero focus if there is no hard DDL: project with most active tasks
  const topActiveProject = !nearest
    ? [...projects].sort((a, b) => b.counts.active - a.counts.active)[0] || null
    : null

  const animResolved = Math.round(useAnimatedNumber(summary.today_resolved_count, { replayKey }))
  const animFocusProjects = Math.round(useAnimatedNumber(focusProjectCount, { replayKey }))
  const animTodos = Math.round(useAnimatedNumber(summary.active_todos_count, { replayKey }))
  const animDays = Math.round(
    useAnimatedNumber(nearest ? Math.abs(nearest.days_left) : 0, {
      disabled: !nearest,
      replayKey,
    }),
  )

  const heroTargetId = nearest?.project_id || topActiveProject?.id || ''

  return (
    <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
      {/* Left 5 cols: Theme-Inverted Contrast Center (The Single Visual Anchor) */}
      <button
        type="button"
        disabled={!heroTargetId}
        onClick={() => heroTargetId && onOpenProject(heroTargetId)}
        className={`lg:col-span-5 cockpit-hero-card rounded-3xl p-6 sm:p-7 text-left flex flex-col justify-between gap-6 animate-stagger-in ${heroTargetId ? 'cursor-pointer' : 'cursor-default'}`}
        style={{ animationDelay: '0ms' }}
      >
        <div className="flex items-center justify-between gap-2">
          <span
            className="text-xs font-medium tracking-wide"
            style={{ color: 'var(--cockpit-hero-muted)' }}
          >
            {nearest ? '最近硬截止' : '当前核心聚焦'}
          </span>
          {heroTargetId && (
            <span
              className="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
              style={{ background: 'var(--cockpit-hero-subtle)' }}
            >
              <ArrowUpRight size={14} strokeWidth={2} />
            </span>
          )}
        </div>

        {nearest ? (
          <div className="space-y-4">
            <div className="flex items-baseline gap-2.5">
              <span className="text-5xl sm:text-[54px] font-semibold tracking-tight tabular-nums leading-none">
                {nearest.days_left < 0 ? `-${animDays}` : animDays}
              </span>
              <span
                className="text-sm font-medium"
                style={{ color: 'var(--cockpit-hero-muted)' }}
              >
                {nearest.days_left < 0 ? '天已逾期' : nearest.days_left === 0 ? '今天截止' : '天后截止'}
              </span>
            </div>

            <div className="space-y-1 min-w-0">
              <div className="text-base font-medium tracking-tight truncate">
                {nearest.project_name}
              </div>
              <div
                className="text-xs flex items-center gap-2 min-w-0"
                style={{ color: 'var(--cockpit-hero-muted)' }}
              >
                <span className="font-mono shrink-0">{nearest.date}</span>
                {nearest.label && <span className="truncate">· {nearest.label}</span>}
              </div>
            </div>
          </div>
        ) : topActiveProject ? (
          <div className="space-y-4">
            <div className="flex items-baseline gap-2">
              <span className="text-5xl sm:text-[54px] font-semibold tracking-tight tabular-nums leading-none">
                {topActiveProject.counts.active}
              </span>
              <span
                className="text-sm font-medium"
                style={{ color: 'var(--cockpit-hero-muted)' }}
              >
                项待推进
              </span>
            </div>
            <div className="space-y-1 min-w-0">
              <div className="text-base font-medium tracking-tight truncate">
                {topActiveProject.name}
              </div>
              <div className="text-xs truncate" style={{ color: 'var(--cockpit-hero-muted)' }}>
                当前无硬截止，按重点事项推进
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="text-3xl font-semibold tracking-tight">节奏平稳</div>
            <div className="text-xs" style={{ color: 'var(--cockpit-hero-muted)' }}>
              当前无临近截止或紧迫事项
            </div>
          </div>
        )}
      </button>

      {/* Right 7 cols: Calm Unified Metrics Surface + Inline Today Resolved */}
      <div
        className="lg:col-span-7 cockpit-card rounded-3xl p-6 sm:p-7 flex flex-col justify-between gap-7 animate-stagger-in"
        style={{ animationDelay: '45ms' }}
      >
        <div className="grid grid-cols-3 gap-4 sm:gap-6">
          <div className="space-y-2 min-w-0">
            <div className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              推进中项目
            </div>
            <div className="flex items-baseline gap-1">
              <span className="text-3xl sm:text-4xl font-semibold tracking-tight tabular-nums leading-none">
                {animFocusProjects}
              </span>
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                / {summary.active_projects_count}
              </span>
            </div>
            <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
              覆盖 {domains.length} 个分类
            </div>
          </div>

          <div className="space-y-2 min-w-0">
            <div className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              当前待办
            </div>
            <div className="flex items-baseline gap-1">
              <span className="text-3xl sm:text-4xl font-semibold tracking-tight tabular-nums leading-none">
                {animTodos}
              </span>
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                项
              </span>
            </div>
            <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
              {doingTotal > 0 ? `${doingTotal} 项进行中` : '暂无标为进行中'}
            </div>
          </div>

          <div className="space-y-2 min-w-0">
            <div className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              今日已解决
            </div>
            <div className="flex items-baseline gap-1">
              <span
                className="text-3xl sm:text-4xl font-semibold tracking-tight tabular-nums leading-none"
                style={{
                  color:
                    summary.today_resolved_count > 0
                      ? 'var(--notion-emerald-text)'
                      : 'var(--text-primary)',
                }}
              >
                {animResolved}
              </span>
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                项
              </span>
            </div>
            <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
              {summary.today_resolved_count > 0 ? '今日推进顺畅' : '今日暂未记入'}
            </div>
          </div>
        </div>

        {/* Inline Quiet Today-Resolved Footer */}
        <div className="pt-1">
          {todayResolved.length === 0 ? (
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
              今日推进记录将在勾选完成事项后自动归集于此
            </div>
          ) : (
            <div className="space-y-2">
              <div className="text-[11px] font-medium" style={{ color: 'var(--text-muted)' }}>
                今日推进记录
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1.5">
                {todayResolved.slice(0, 4).map((item) => (
                  <button
                    key={`${item.project_id}-${item.task_id}`}
                    type="button"
                    onClick={() => onOpenProject(item.project_id)}
                    className="flex items-center justify-between gap-2 text-xs min-w-0 text-left hover:opacity-75 transition cursor-pointer"
                  >
                    <span className="inline-flex items-center gap-1.5 min-w-0">
                      <Check
                        size={12}
                        strokeWidth={2.5}
                        className="shrink-0"
                        style={{ color: 'var(--notion-emerald-accent)' }}
                      />
                      <span className="truncate font-medium" style={{ color: 'var(--text-primary)' }}>
                        {item.title}
                      </span>
                    </span>
                    <span className="text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                      {item.project_name}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
