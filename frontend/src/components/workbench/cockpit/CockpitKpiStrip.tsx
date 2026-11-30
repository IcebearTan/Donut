import {
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  Flame,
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
        className="cockpit-card rounded-2xl p-5 flex flex-col justify-between gap-3 animate-stagger-in relative overflow-hidden"
        style={{
          animationDelay: '0ms',
          background:
            'linear-gradient(180deg, color-mix(in srgb, var(--notion-emerald-bg) 52%, var(--bg-surface)) 0%, var(--bg-surface) 64%)',
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <span
            className="text-[13px] font-medium tracking-tight"
            style={{ color: 'var(--text-secondary)' }}
          >
            今日已解决
          </span>
          <span
            className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
            style={{
              background: 'var(--notion-emerald-bg)',
              color: 'var(--notion-emerald-text)',
              border: '1px solid var(--notion-emerald-border)',
            }}
          >
            <CheckCircle2 size={16} strokeWidth={2.1} />
          </span>
        </div>

        <div>
          <div className="flex items-baseline gap-1.5">
            <span
              className="text-3xl sm:text-[34px] font-bold tracking-tight tabular-nums leading-none"
              style={{ color: 'var(--notion-emerald-text)' }}
            >
              {animResolved}
            </span>
            <span className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              项已完成
            </span>
          </div>
          <div className="mt-2 text-xs truncate" style={{ color: 'var(--text-muted)' }}>
            {summary.today_resolved_count > 0 ? '今日推进状态良好' : '今天还未勾选完成项'}
          </div>
        </div>
      </div>

      {/* 2. Active Projects */}
      <div
        className="cockpit-card rounded-2xl p-5 flex flex-col justify-between gap-3 animate-stagger-in relative overflow-hidden"
        style={{
          animationDelay: '40ms',
          background:
            'linear-gradient(180deg, color-mix(in srgb, var(--notion-blue-bg) 52%, var(--bg-surface)) 0%, var(--bg-surface) 64%)',
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <span
            className="text-[13px] font-medium tracking-tight"
            style={{ color: 'var(--text-secondary)' }}
          >
            活跃项目
          </span>
          <span
            className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
            style={{
              background: 'var(--notion-blue-bg)',
              color: 'var(--notion-blue-text)',
              border: '1px solid var(--notion-blue-border)',
            }}
          >
            <FolderKanban size={16} strokeWidth={2.1} />
          </span>
        </div>

        <div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-3xl sm:text-[34px] font-bold tracking-tight tabular-nums leading-none">
              {animProjects}
            </span>
            <span className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              个项目
            </span>
          </div>
          <div className="mt-2 text-xs truncate" style={{ color: 'var(--text-muted)' }}>
            覆盖 {domains.length} 个分类领域
          </div>
        </div>
      </div>

      {/* 3. Active Todos */}
      <div
        className="cockpit-card rounded-2xl p-5 flex flex-col justify-between gap-3 animate-stagger-in relative overflow-hidden"
        style={{
          animationDelay: '80ms',
          background:
            'linear-gradient(180deg, color-mix(in srgb, var(--notion-amber-bg) 55%, var(--bg-surface)) 0%, var(--bg-surface) 64%)',
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <span
            className="text-[13px] font-medium tracking-tight"
            style={{ color: 'var(--text-secondary)' }}
          >
            当前待办
          </span>
          <span
            className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
            style={{
              background: 'var(--notion-amber-bg)',
              color: 'var(--notion-amber-text)',
              border: '1px solid var(--notion-amber-border)',
            }}
          >
            <ListTodo size={16} strokeWidth={2.1} />
          </span>
        </div>

        <div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-3xl sm:text-[34px] font-bold tracking-tight tabular-nums leading-none">
              {animTodos}
            </span>
            <span className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              项待推进
            </span>
          </div>
          <div className="mt-2 text-xs truncate" style={{ color: 'var(--text-muted)' }}>
            {doingTotal > 0 ? `其中 ${doingTotal} 项正在进行中` : '暂无标为进行中的任务'}
          </div>
        </div>
      </div>

      {/* 4. Nearest DDL */}
      <button
        type="button"
        disabled={!nearest}
        onClick={() => nearest && onOpenProject(nearest.project_id)}
        className={`cockpit-card ${nearest ? 'cockpit-card-interactive cursor-pointer' : 'cursor-default'} rounded-2xl p-5 flex flex-col justify-between gap-3 text-left animate-stagger-in relative overflow-hidden`}
        style={{
          animationDelay: '120ms',
          background: nearest
            ? urgent
              ? 'linear-gradient(180deg, color-mix(in srgb, var(--notion-rose-bg) 62%, var(--bg-surface)) 0%, var(--bg-surface) 66%)'
              : 'linear-gradient(180deg, color-mix(in srgb, var(--notion-purple-bg) 52%, var(--bg-surface)) 0%, var(--bg-surface) 66%)'
            : 'linear-gradient(180deg, color-mix(in srgb, var(--notion-stone-bg) 52%, var(--bg-surface)) 0%, var(--bg-surface) 66%)',
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <span
            className="text-[13px] font-medium tracking-tight"
            style={{ color: 'var(--text-secondary)' }}
          >
            最近截止
          </span>
          <span
            className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
            style={
              nearest
                ? urgent
                  ? {
                      background: 'var(--notion-rose-bg)',
                      color: 'var(--notion-rose-text)',
                      border: '1px solid var(--notion-rose-border)',
                    }
                  : {
                      background: 'var(--notion-purple-bg)',
                      color: 'var(--notion-purple-text)',
                      border: '1px solid var(--notion-purple-border)',
                    }
                : {
                    background: 'var(--notion-stone-bg)',
                    color: 'var(--notion-stone-text)',
                    border: '1px solid var(--notion-stone-border)',
                  }
            }
          >
            {urgent ? <Flame size={16} strokeWidth={2.1} /> : <CalendarClock size={16} strokeWidth={2.1} />}
          </span>
        </div>

        {nearest ? (
          <div className="min-w-0">
            <div className="flex items-baseline gap-1.5">
              <span
                className="text-3xl sm:text-[34px] font-bold tracking-tight tabular-nums leading-none"
                style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--notion-purple-text)' }}
              >
                {nearest.days_left < 0 ? `-${animDays}` : animDays}
              </span>
              <span className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
                {nearest.days_left < 0 ? '天已逾期' : nearest.days_left === 0 ? '今天截止' : '天后截止'}
              </span>
            </div>
            <div className="mt-2 flex items-center justify-between gap-1.5 min-w-0">
              <span
                className="text-xs font-medium truncate"
                style={{ color: 'var(--text-secondary)' }}
              >
                {nearest.project_name}
              </span>
              <ArrowUpRight size={13} className="shrink-0" style={{ color: 'var(--text-muted)' }} />
            </div>
          </div>
        ) : (
          <div>
            <div
              className="text-xl font-semibold tracking-tight leading-snug"
              style={{ color: 'var(--text-primary)' }}
            >
              节奏平稳
            </div>
            <div className="mt-2 text-xs truncate" style={{ color: 'var(--text-muted)' }}>
              当前无临近硬截止项目
            </div>
          </div>
        )}
      </button>
    </section>
  )
}
