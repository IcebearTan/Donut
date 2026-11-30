import {
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  FolderKanban,
  ListTodo,
} from 'lucide-react'
import type { CockpitState } from '../../../api/client'
import { useAnimatedNumber } from '../ledger/useAnimatedNumber'
import { isDdlUrgent } from './cockpitMeta'

interface Props {
  state: CockpitState
  replayKey: number
  onOpenProject: (projectId: string) => void
}

export function CockpitKpiStrip({ state, replayKey, onOpenProject }: Props) {
  const { summary, domains, projects } = state
  const nearest = summary.nearest_ddl
  const urgent = isDdlUrgent(nearest?.days_left)
  const doingTotal = projects.reduce((sum, p) => sum + p.counts.doing, 0)

  const animResolved = Math.round(useAnimatedNumber(summary.today_resolved_count, { replayKey }))
  const animProjects = Math.round(useAnimatedNumber(summary.active_projects_count, { replayKey }))
  const animTodos = Math.round(useAnimatedNumber(summary.active_todos_count, { replayKey }))
  const animDays = Math.round(
    useAnimatedNumber(nearest ? Math.abs(nearest.days_left) : 0, {
      disabled: !nearest,
      replayKey,
    }),
  )

  return (
    <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
      {/* 1. Today Resolved */}
      <div
        className="cockpit-card rounded-2xl px-5 py-4 flex flex-col justify-between gap-2.5 animate-stagger-in"
        style={{ animationDelay: '0ms' }}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-[13px] font-medium" style={{ color: 'var(--text-secondary)' }}>
            今日已解决
          </span>
          <CheckCircle2
            size={15}
            strokeWidth={1.8}
            style={{ color: 'var(--notion-emerald-accent)' }}
          />
        </div>
        <div className="flex items-baseline gap-1.5">
          <span
            className="text-[32px] font-bold tracking-tight tabular-nums leading-none"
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
        <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
          {summary.today_resolved_count > 0 ? '今日已完成事项' : '今日暂无勾选完成'}
        </div>
      </div>

      {/* 2. Active Projects */}
      <div
        className="cockpit-card rounded-2xl px-5 py-4 flex flex-col justify-between gap-2.5 animate-stagger-in"
        style={{ animationDelay: '35ms' }}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-[13px] font-medium" style={{ color: 'var(--text-secondary)' }}>
            活跃项目
          </span>
          <FolderKanban
            size={15}
            strokeWidth={1.8}
            style={{ color: 'var(--notion-blue-accent)' }}
          />
        </div>
        <div className="flex items-baseline gap-1.5">
          <span className="text-[32px] font-bold tracking-tight tabular-nums leading-none">
            {animProjects}
          </span>
          <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
            个
          </span>
        </div>
        <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
          分布于 {domains.length} 个分类
        </div>
      </div>

      {/* 3. Active Todos */}
      <div
        className="cockpit-card rounded-2xl px-5 py-4 flex flex-col justify-between gap-2.5 animate-stagger-in"
        style={{ animationDelay: '70ms' }}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-[13px] font-medium" style={{ color: 'var(--text-secondary)' }}>
            当前待办
          </span>
          <ListTodo
            size={15}
            strokeWidth={1.8}
            style={{ color: 'var(--notion-amber-accent)' }}
          />
        </div>
        <div className="flex items-baseline gap-1.5">
          <span className="text-[32px] font-bold tracking-tight tabular-nums leading-none">
            {animTodos}
          </span>
          <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
            项
          </span>
        </div>
        <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
          {doingTotal > 0 ? `${doingTotal} 项进行中` : '暂无进行中任务'}
        </div>
      </div>

      {/* 4. Nearest DDL */}
      <button
        type="button"
        disabled={!nearest}
        onClick={() => nearest && onOpenProject(nearest.project_id)}
        className={`cockpit-card ${nearest ? 'cockpit-card-interactive cursor-pointer' : 'cursor-default'} rounded-2xl px-5 py-4 flex flex-col justify-between gap-2.5 text-left animate-stagger-in`}
        style={{ animationDelay: '105ms' }}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-[13px] font-medium" style={{ color: 'var(--text-secondary)' }}>
            最近截止
          </span>
          <CalendarClock
            size={15}
            strokeWidth={1.8}
            style={{
              color: urgent ? 'var(--notion-rose-accent)' : 'var(--text-muted)',
            }}
          />
        </div>

        {nearest ? (
          <>
            <div className="flex items-baseline gap-1.5">
              <span
                className="text-[32px] font-bold tracking-tight tabular-nums leading-none"
                style={{
                  color: urgent ? 'var(--notion-rose-text)' : 'var(--text-primary)',
                }}
              >
                {nearest.days_left < 0 ? `-${animDays}` : animDays}
              </span>
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                {nearest.days_left < 0 ? '天已逾期' : nearest.days_left === 0 ? '今天' : '天后'}
              </span>
            </div>
            <div className="flex items-center justify-between gap-1.5 min-w-0">
              <span className="text-xs truncate" style={{ color: 'var(--text-secondary)' }}>
                {nearest.project_name}
              </span>
              <ArrowUpRight size={13} className="shrink-0" style={{ color: 'var(--text-muted)' }} />
            </div>
          </>
        ) : (
          <>
            <div
              className="text-2xl font-semibold tracking-tight leading-none"
              style={{ color: 'var(--text-primary)' }}
            >
              无硬截止
            </div>
            <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
              当前节奏平稳
            </div>
          </>
        )}
      </button>
    </section>
  )
}
